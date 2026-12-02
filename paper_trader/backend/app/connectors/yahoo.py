"""
app/connectors/yahoo.py
=======================
YahooFinanceConnector -- free, near-real-time market data via yfinance.

Honesty note
------------
  Yahoo data is NOT zero-delay. For NSE/BSE it is typically delayed ~15
  minutes (intraday) and the "live" quote is the last traded price Yahoo has,
  which can lag. We record an approximate delay in Quote.delay_seconds and
  never claim real-time. Swap in a broker connector for true low latency.

yfinance is synchronous and blocking, so every call is run in a worker thread
via asyncio.to_thread to keep this connector's async contract truthful.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

from app.connectors.base import BaseConnector, Candle, CandleSeries, Quote
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Yahoo intraday data for Indian exchanges is delayed; this is an honest,
# conservative estimate used only to populate Quote.delay_seconds.
_APPROX_DELAY_S = 900.0  # ~15 minutes

# interval -> a sensible default lookback that Yahoo accepts
_INTERVAL_MAX_LOOKBACK = {
    "1m": "7d", "2m": "60d", "5m": "60d", "15m": "60d",
    "30m": "60d", "60m": "730d", "1h": "730d", "1d": "max",
}


class YahooFinanceConnector(BaseConnector):
    """Free market data from Yahoo Finance via yfinance."""

    name = "yahoo"

    def __init__(self) -> None:
        self._settings = get_settings()

    # ── Symbol handling ───────────────────────────────────────────────

    def normalise_symbol(self, symbol: str) -> str:
        """Append the default exchange suffix if no suffix is present."""
        s = symbol.strip().upper()
        # Index tickers (e.g. ^NSEI, ^BSESN) and already-suffixed symbols
        # pass through unchanged.
        if s.startswith("^") or "." in s:
            return s
        return f"{s}{self._settings.default_suffix}"

    # ── Quote ─────────────────────────────────────────────────────────

    async def get_quote(self, symbol: str) -> Quote:
        full = self.normalise_symbol(symbol)
        try:
            return await asyncio.to_thread(self._fetch_quote, full)
        except Exception as exc:  # noqa: BLE001 - connector must not raise
            logger.debug("yahoo get_quote failed for %s: %s", full, exc)
            return Quote(symbol=full, price=0.0, source=self.name, error=str(exc))

    def _fetch_quote(self, full: str) -> Quote:
        import yfinance as yf

        ticker = yf.Ticker(full)
        price = prev = open_ = high = low = vol = 0.0
        try:
            fi = ticker.fast_info
            price = float(fi.get("lastPrice") or 0.0)
            prev = float(fi.get("previousClose") or 0.0)
            open_ = float(fi.get("open") or 0.0)
            high = float(fi.get("dayHigh") or 0.0)
            low = float(fi.get("dayLow") or 0.0)
            vol = float(fi.get("lastVolume") or 0.0)
        except Exception as exc:
            logger.debug("fast_info failed for %s: %s", full, exc)

        # Fallback: last close from a recent daily history.
        if price <= 0:
            hist = ticker.history(period="5d", interval="1d")
            if hist is not None and not hist.empty:
                price = float(hist["Close"].iloc[-1])
                if len(hist) >= 2:
                    prev = float(hist["Close"].iloc[-2])

        if price <= 0:
            return Quote(symbol=full, price=0.0, source=self.name,
                         error="no_price_data")

        return Quote(
            symbol=full, price=round(price, 4), previous_close=round(prev, 4),
            open=round(open_, 4), day_high=round(high, 4), day_low=round(low, 4),
            volume=vol, currency="INR" if full.endswith((".NS", ".BO")) else "USD",
            source=self.name, delay_seconds=_APPROX_DELAY_S, timestamp=time.time(),
        )

    # ── Candles ───────────────────────────────────────────────────────

    async def get_candles(
        self,
        symbol: str,
        interval: str = "5m",
        lookback: Optional[str] = None,
    ) -> CandleSeries:
        full = self.normalise_symbol(symbol)
        lb = lookback or _INTERVAL_MAX_LOOKBACK.get(interval, "5d")
        try:
            return await asyncio.to_thread(self._fetch_candles, full, interval, lb)
        except Exception as exc:  # noqa: BLE001
            logger.debug("yahoo get_candles failed for %s: %s", full, exc)
            return CandleSeries(symbol=full, interval=interval,
                                source=self.name, error=str(exc))

    def _fetch_candles(self, full: str, interval: str, lookback: str) -> CandleSeries:
        import math

        import yfinance as yf

        ticker = yf.Ticker(full)
        hist = ticker.history(period=lookback, interval=interval)
        if hist is None or hist.empty:
            return CandleSeries(symbol=full, interval=interval,
                                source=self.name, error="no_candle_data")

        candles = []
        for ts, row in hist.iterrows():
            try:
                epoch = ts.timestamp()
            except Exception:
                epoch = 0.0
            try:
                o = float(row["Open"]); h = float(row["High"])
                l = float(row["Low"]); c = float(row["Close"])
            except (TypeError, ValueError):
                continue
            # Yahoo often returns a forming/partial final bar with NaN values;
            # drop any bar that is not fully valid so consumers get clean data.
            if any(math.isnan(x) for x in (o, h, l, c)) or c <= 0:
                continue
            candles.append(Candle(
                timestamp=epoch,
                open=round(o, 4), high=round(h, 4),
                low=round(l, 4), close=round(c, 4),
                volume=float(row.get("Volume", 0) or 0),
            ))
        if not candles:
            return CandleSeries(symbol=full, interval=interval,
                                source=self.name, error="no_valid_candles")
        return CandleSeries(symbol=full, interval=interval,
                            candles=candles, source=self.name)
