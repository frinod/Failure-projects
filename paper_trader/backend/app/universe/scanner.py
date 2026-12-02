"""
app/universe/scanner.py
=======================
Whole-universe scanner + multi-criteria filter engine.

Two modes:
  quick_scan(filter): instant. Scores every stock from cached/enriched fields
    (price, change%, liquidity, cap tier) via _quick_score, then filters with
    ScanFilter.matches. No network. Good for interactive whole-universe
    filtering.
  scan(filter, deep_top_n): quick-filters first, then runs REAL technical
    analysis (candle fetch + TA engine) on the top N candidates concurrently
    via the worker pool. Slower; bounded by deep_top_n to respect rate limits.

Honesty: a full deep TA scan of ~3,600 symbols is a background job, not a
synchronous request. deep_top_n bounds how many get live candles.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.universe.loader import get_registry
from app.universe.models import (
    CapTier, LiquidityTier, StockInfo, TradabilityStatus,
)


# ── Quick (cache-only) scoring ──────────────────────────────────────────────

_LIQ_WEIGHT = {
    LiquidityTier.HIGH: 1.0, LiquidityTier.MEDIUM: 0.6,
    LiquidityTier.LOW: 0.3, LiquidityTier.ILLIQUID: 0.1,
    LiquidityTier.UNKNOWN: 0.2,
}


def _quick_score(stock: StockInfo) -> StockInfo:
    """
    Deterministic cache-only score from the day's change% + liquidity + cap.
    Sets scan_signal / scan_tags / scan_score / opportunity_score in place and
    returns the stock. No network. Auditable.
    """
    chg = stock.day_change_pct
    tags: List[str] = []

    if chg >= 5.0:
        stock.scan_signal = "BUY"
        tags.append("strong_momentum_up")
    elif chg >= 2.0:
        stock.scan_signal = "BUY"
        tags.append("momentum_up")
    elif chg <= -5.0:
        stock.scan_signal = "SELL"
        tags.append("strong_momentum_down")
    elif chg <= -2.0:
        stock.scan_signal = "SELL"
        tags.append("momentum_down")
    else:
        stock.scan_signal = "HOLD"

    if stock.cap_tier == CapTier.PENNY:
        tags.append("penny_stock")
    if stock.liquidity == LiquidityTier.HIGH and abs(chg) >= 2.0:
        tags.append("liquid_mover")

    stock.scan_tags = tags
    stock.scan_score = round(max(-1.0, min(1.0, chg / 10.0)), 4)
    # Opportunity score in [0, 1]: magnitude of move * liquidity weight.
    liq_w = _LIQ_WEIGHT.get(stock.liquidity, 0.2)
    stock.opportunity_score = round(min(abs(chg) / 10.0, 1.0) * liq_w, 4)
    return stock


# ── Filter ──────────────────────────────────────────────────────────────────

@dataclass
class ScanFilter:
    exchange: Optional[str] = None
    cap_tiers: List[str] = field(default_factory=list)
    min_price: float = 0.0
    max_price: float = 0.0            # 0 == no cap
    min_avg_volume: float = 0.0
    min_turnover_cr: float = 0.0
    min_rsi: float = 0.0
    max_rsi: float = 100.0
    signal: Optional[str] = None       # BUY / SELL / HOLD
    tags: List[str] = field(default_factory=list)
    tradeable_only: bool = False
    sector: Optional[str] = None
    min_volatility: float = 0.0
    max_volatility: float = 0.0
    min_change_pct: float = -100.0
    max_change_pct: float = 100.0
    limit: int = 100

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ScanFilter":
        f = cls()
        for k, v in d.items():
            if hasattr(f, k) and v is not None:
                setattr(f, k, v)
        return f

    def matches(self, s: StockInfo) -> bool:
        if self.exchange and self.exchange.upper() != "ALL":
            if s.exchange.value not in (self.exchange.upper(), "BOTH"):
                return False
        if self.cap_tiers and s.cap_tier.value not in self.cap_tiers:
            return False
        if self.tradeable_only and s.tradability != TradabilityStatus.TRADEABLE:
            return False
        if self.sector and self.sector.lower() not in s.sector.lower():
            return False
        if self.signal and s.scan_signal != self.signal:
            return False
        if self.tags and not any(t in s.scan_tags for t in self.tags):
            return False
        if self.min_price and s.last_price < self.min_price:
            return False
        if self.max_price and s.last_price > self.max_price:
            return False
        if self.min_avg_volume and s.avg_volume < self.min_avg_volume:
            return False
        if self.min_turnover_cr and s.avg_daily_turnover_cr < self.min_turnover_cr:
            return False
        if s.day_change_pct < self.min_change_pct or s.day_change_pct > self.max_change_pct:
            return False
        if self.min_volatility and s.volatility_pct < self.min_volatility:
            return False
        if self.max_volatility and s.volatility_pct > self.max_volatility:
            return False
        return True


@dataclass
class ScanResult:
    matched: int
    scanned: int
    deep: bool
    stocks: List[Dict[str, Any]]
    elapsed_ms: float
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"matched": self.matched, "scanned": self.scanned,
                "deep": self.deep, "elapsed_ms": round(self.elapsed_ms, 1),
                "stocks": self.stocks, "note": self.note}


class Scanner:
    async def quick_scan(self, f: ScanFilter) -> ScanResult:
        t0 = time.time()
        reg = get_registry()
        await reg.ensure_loaded()
        stocks = reg.all()
        for s in stocks:
            _quick_score(s)
        matched = [s for s in stocks if f.matches(s)]
        matched.sort(key=lambda s: (s.opportunity_score, s.market_cap_cr), reverse=True)
        page = matched[: f.limit or 100]
        return ScanResult(
            matched=len(matched), scanned=len(stocks), deep=False,
            stocks=[s.to_dict() for s in page],
            elapsed_ms=(time.time() - t0) * 1000,
            note="Quick scan over cached/enriched fields (no live candle fetch).")

    async def scan(self, f: ScanFilter, deep_top_n: int = 50) -> ScanResult:
        """Quick-filter, then run real TA on the top candidates concurrently."""
        import asyncio

        t0 = time.time()
        reg = get_registry()
        await reg.ensure_loaded()
        stocks = reg.all()
        for s in stocks:
            _quick_score(s)
        candidates = [s for s in stocks if f.matches(s)]
        candidates.sort(key=lambda s: s.market_cap_cr, reverse=True)
        deep = candidates[: min(deep_top_n, 100)]

        from app.agents.worker_pool import get_worker_pool
        pool = get_worker_pool()
        names = [s.symbol for s in deep]
        pairs = await asyncio.to_thread(pool.map_scan, _deep_ta_sync, names)
        ta_by_sym = {sym: res for sym, res in pairs if res}

        for s in deep:
            r = ta_by_sym.get(s.symbol)
            if r:
                s.scan_signal = r["signal"]
                s.scan_score = r["score"]
                s.scan_tags = list(set(s.scan_tags + r["tags"]))
                s.opportunity_score = r["composite"]
                reg.update(s)

        result_stocks = [s for s in deep if f.matches(s)] if (f.signal or f.tags) else deep
        result_stocks.sort(key=lambda s: s.opportunity_score, reverse=True)
        page = result_stocks[: f.limit or 100]
        return ScanResult(
            matched=len(result_stocks), scanned=len(candidates), deep=True,
            stocks=[s.to_dict() for s in page],
            elapsed_ms=(time.time() - t0) * 1000,
            note=f"Deep TA scan on top {len(deep)} of {len(candidates)} filtered "
                 "(bounded to respect data rate limits).")


def _deep_ta_sync(symbol: str) -> Optional[Dict[str, Any]]:
    """Blocking per-symbol TA (runs in a worker thread)."""
    import asyncio

    async def _run():
        from app.analysis.technical.engine import TechnicalAnalysisEngine
        from app.connectors.registry import get_data_service
        series = await get_data_service().get_candles(symbol, interval="15m", lookback="5d")
        if not series.ok or len(series.candles) < 30:
            return None
        ta = TechnicalAnalysisEngine().analyse(series)
        if not ta.ok:
            return None
        tags: List[str] = []
        last = series.closes[-1]
        if ta.nearest_resistance and last >= ta.nearest_resistance * 0.995:
            tags.append("breakout")
        if ta.nearest_support and last <= ta.nearest_support * 1.005:
            tags.append("breakdown")
        if ta.rsi is not None and (ta.rsi > 70 or ta.rsi < 30):
            tags.append("rsi_extreme")
        if len(series.closes) >= 6:
            mom = (series.closes[-1] - series.closes[-6]) / series.closes[-6] * 100
            if abs(mom) >= 3:
                tags.append("high_momentum")
        return {"signal": ta.signal, "score": ta.score, "tags": tags,
                "composite": round(min(abs(ta.score) + 0.2 * len(tags), 1.0), 4)}

    try:
        return asyncio.run(_run())
    except Exception:
        return None


_scanner: Optional[Scanner] = None


def get_scanner() -> Scanner:
    global _scanner
    if _scanner is None:
        _scanner = Scanner()
    return _scanner
