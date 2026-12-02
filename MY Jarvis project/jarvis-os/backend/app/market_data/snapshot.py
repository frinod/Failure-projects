"""
Phase 3 — Market Snapshot Service
====================================
Builds a complete MarketSnapshot for one symbol in a single pass.

All analysis functions (forecast, MTF, regime, orchestrator TA) read
from the snapshot instead of each calling fetch_candles independently.
This eliminates structural duplicate fetches without creating any new
data-acquisition path — everything still routes through the existing
fetch_candles() → ProviderManager → Angel One / Yahoo chain.

Datasets built per snapshot:
  15m / 5d   — orchestrator _fetch_stock_context TA path
  5m  / 10d  — forecast model
  60m / 5d   — MTF 1h timeframe
  60m / 30d  — MTF 4h timeframe
  1d  / 180d — MTF 1d + market regime (^NSEI fetched separately)

Live quote is fetched independently and is NEVER blocked by candle
availability — a stock can have a quote even with zero candle history.

Error classification:
  INSTRUMENT_NOT_FOUND    — symbol not in instrument master (stop early)
  PROVIDER_UNAVAILABLE    — circuit breaker / not logged in
  NO_DATA_FROM_PROVIDER   — provider returned empty candles
  INSUFFICIENT_HISTORY    — candles exist but below minimum
  DATA_QUALITY_REJECTED   — quality score too low
  ALL_PROVIDERS_EXHAUSTED — every provider tried and failed
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, List, Optional, Any

from app.market_data.availability import (
    DatasetStatus, DatasetResult, MarketSnapshot, _unavailable,
)

log = logging.getLogger(__name__)


class MarketSnapshotService:
    """
    Builds a MarketSnapshot for one symbol.

    Usage:
        svc = MarketSnapshotService()
        snap = await svc.get_snapshot("RELIANCE")
        # or
        snap = await svc.get_snapshot("YESBANK.BO")
    """

    async def get_snapshot(self, symbol: str) -> MarketSnapshot:
        """
        Build a complete snapshot for symbol.

        Step 1: Instrument resolution — fail fast if unknown.
        Step 2: Live quote — independent, never blocks analysis.
        Step 3: All 5 candle datasets concurrently.
        Step 4: Classify each dataset result into DatasetStatus.
        """
        from app.market_data import instruments

        # ── Step 1: Instrument resolution ────────────────────────────
        resolved = instruments.resolve(symbol)
        if not resolved:
            log.info(f"[Snapshot] Instrument not found: {symbol}")
            empty = _unavailable(DatasetStatus.INSTRUMENT_NOT_FOUND)
            return MarketSnapshot(
                symbol=symbol,
                generated_at=time.time(),
                instrument_found=False,
                instrument_exchange=None,
                quote=None,
                quote_source="none",
                quote_fresh=False,
                candles_15m_5d=empty,
                candles_5m_10d=empty,
                candles_60m_5d=empty,
                candles_60m_30d=empty,
                candles_1d_180d=empty,
            )

        _, exchange = resolved
        log.debug(f"[Snapshot] {symbol} resolved → {exchange}")

        # ── Step 2: Live quote (independent) ─────────────────────────
        quote, quote_source, quote_fresh = await self._fetch_quote(symbol)

        # ── Step 3: Candle datasets concurrently ──────────────────────
        # Each call goes through fetch_candles() → ProviderManager →
        # Angel One → Yahoo fallback. Single-flight deduplication in
        # service.py handles any remaining concurrent duplicates.
        (
            r_15m_5d,
            r_5m_10d,
            r_60m_5d,
            r_60m_30d,
            r_1d_180d,
        ) = await asyncio.gather(
            self._fetch_dataset(symbol, "15m", 5),
            self._fetch_dataset(symbol, "5m",  10),
            self._fetch_dataset(symbol, "60m", 5),
            self._fetch_dataset(symbol, "60m", 30),
            self._fetch_dataset(symbol, "1d",  180),
            return_exceptions=True,
        )

        return MarketSnapshot(
            symbol=symbol,
            generated_at=time.time(),
            instrument_found=True,
            instrument_exchange=exchange,
            quote=quote,
            quote_source=quote_source,
            quote_fresh=quote_fresh,
            candles_15m_5d=self._to_result(r_15m_5d),
            candles_5m_10d=self._to_result(r_5m_10d),
            candles_60m_5d=self._to_result(r_60m_5d),
            candles_60m_30d=self._to_result(r_60m_30d),
            candles_1d_180d=self._to_result(r_1d_180d),
        )

    # ── Internal helpers ──────────────────────────────────────────────

    async def _fetch_quote(self, symbol: str):
        """Fetch live quote. Returns (quote_dict, source, is_fresh)."""
        try:
            from app.market_data.service import fetch_quote
            from app.market_data.validator import check_candle_freshness
            q = await fetch_quote(symbol)
            if q:
                source = q.get("source", "unknown")
                # Quote is fresh if it was obtained within the last 60s
                ts = q.get("timestamp", 0)
                age_s = time.time() - ts / 1000 if ts else float("inf")
                return q, source, age_s < 60
        except Exception as e:
            log.debug(f"[Snapshot] Quote fetch failed for {symbol}: {e}")
        return None, "none", False

    async def _fetch_dataset(
        self, symbol: str, interval: str, days: int
    ) -> Dict[str, Any]:
        """
        Fetch one (symbol, interval, days) dataset via the standard
        fetch_candles() path. Returns the raw service result dict.
        """
        from app.market_data.service import fetch_candles
        return await fetch_candles(symbol, interval=interval, days=days)

    def _to_result(self, raw) -> DatasetResult:
        """
        Convert a fetch_candles() result dict (or exception) into a
        structured DatasetResult with a DatasetStatus classification.
        """
        # Propagate exceptions from asyncio.gather
        if isinstance(raw, Exception):
            log.warning(f"[Snapshot] Dataset fetch raised: {raw}")
            return _unavailable(DatasetStatus.ALL_PROVIDERS_EXHAUSTED)

        if not isinstance(raw, dict):
            return _unavailable(DatasetStatus.ALL_PROVIDERS_EXHAUSTED)

        error = raw.get("error")
        candles = raw.get("candles", [])
        source = raw.get("source", "none")
        quality = raw.get("quality", 100)
        warnings = raw.get("warnings", [])
        fallback_used = False
        fallback_reason = None

        # Detect fallback: source is not the primary provider
        if source and source not in ("none", "angel_one"):
            fallback_used = True
            fallback_reason = f"Primary provider unavailable or returned no data; served by {source}"

        # ── Classify error ────────────────────────────────────────────
        if error:
            status = self._classify_error(error, source)
            return DatasetResult(
                candles=[],
                status=status,
                source=source,
                candle_count=0,
                quality_score=0,
                warnings=warnings,
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
            )

        if not candles:
            return DatasetResult(
                candles=[],
                status=DatasetStatus.NO_DATA_FROM_PROVIDER,
                source=source,
                candle_count=0,
                quality_score=0,
                warnings=warnings,
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
            )

        if quality < 60:
            return DatasetResult(
                candles=candles,
                status=DatasetStatus.DATA_QUALITY_REJECTED,
                source=source,
                candle_count=len(candles),
                quality_score=quality,
                warnings=warnings,
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
            )

        return DatasetResult(
            candles=candles,
            status=DatasetStatus.OK,
            source=source,
            candle_count=len(candles),
            quality_score=quality,
            warnings=warnings,
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
        )

    @staticmethod
    def _classify_error(error: str, source: str) -> DatasetStatus:
        """Map a fetch_candles error string to a DatasetStatus code."""
        e = error.lower()
        if "not found in instrument master" in e or "instrument_not_found" in e:
            return DatasetStatus.INSTRUMENT_NOT_FOUND
        if "circuit breaker" in e or "cooldown" in e or "unavailable" in e or "provider_unavailable" in e:
            return DatasetStatus.PROVIDER_UNAVAILABLE
        if "insufficient" in e or "insufficient_data" in e or "insufficient_clean_data" in e:
            return DatasetStatus.INSUFFICIENT_HISTORY
        if "quality" in e or "data_quality" in e:
            return DatasetStatus.DATA_QUALITY_REJECTED
        if "all providers" in e or "all_providers" in e:
            return DatasetStatus.ALL_PROVIDERS_EXHAUSTED
        # Generic fetch failure — treat as no data from provider
        return DatasetStatus.NO_DATA_FROM_PROVIDER
