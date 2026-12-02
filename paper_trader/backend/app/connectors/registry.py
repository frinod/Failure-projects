"""
app/connectors/registry.py
==========================
Connector registry + a cached data service with primary -> fallback chaining.

The DataService is the single entry point the rest of the app uses. It holds
an ordered list of connectors and a TTL cache. Requests try the primary source
first; on any error (including Angel's rate-limit cooldown) they transparently
fall back to the next source.

Default chain
-------------
  1. Angel One  (near-real-time) -- only if credentials are present
  2. Yahoo      (delayed, free)  -- always available as fallback
"""
from __future__ import annotations

import logging
import time
from typing import Dict, List, Optional, Tuple

from app.connectors.base import BaseConnector, CandleSeries, Quote
from app.connectors.yahoo import YahooFinanceConnector
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class DataService:
    """Cached, connector-backed access to market data with fallback."""

    def __init__(self, connectors: Optional[List[BaseConnector]] = None) -> None:
        self._settings = get_settings()
        self._chain: List[BaseConnector] = []
        self._by_name: Dict[str, BaseConnector] = {}
        self._quote_cache: Dict[str, Tuple[float, Quote]] = {}
        self._candle_cache: Dict[str, Tuple[float, CandleSeries]] = {}

        if connectors is not None:
            for c in connectors:
                self.register(c)
        else:
            self._build_default_chain()

    def _build_default_chain(self) -> None:
        """Angel (primary, if creds present) then Yahoo (fallback)."""
        try:
            from app.connectors.angel import AngelOneConnector
            angel = AngelOneConnector()
            if angel.available():
                self.register(angel)
                logger.info("[data] Angel One registered as primary source")
        except Exception as exc:  # noqa: BLE001
            logger.debug("[data] Angel connector unavailable: %s", exc)
        self.register(YahooFinanceConnector())

    def register(self, connector: BaseConnector) -> None:
        if connector.name not in self._by_name:
            self._chain.append(connector)
            self._by_name[connector.name] = connector

    def _ordered(self, source: Optional[str]) -> List[BaseConnector]:
        """If a specific source is requested, use only it; else the full chain."""
        if source and source in self._by_name:
            return [self._by_name[source]]
        return list(self._chain)

    async def get_quote(self, symbol: str, source: Optional[str] = None) -> Quote:
        now = time.time()
        last: Optional[Quote] = None
        for conn in self._ordered(source):
            key = f"{conn.name}:{symbol.upper()}"
            cached = self._quote_cache.get(key)
            if cached and now - cached[0] < self._settings.quote_cache_ttl_s:
                return cached[1]
            quote = await conn.get_quote(symbol)
            last = quote
            if quote.ok:
                self._quote_cache[key] = (now, quote)
                return quote
            logger.debug("[data] %s quote failed for %s (%s); trying fallback",
                         conn.name, symbol, quote.error)
        return last or Quote(symbol=symbol, price=0.0, error="all_sources_failed")

    async def get_candles(self, symbol: str, interval: str = "5m",
                          lookback: Optional[str] = None,
                          source: Optional[str] = None) -> CandleSeries:
        now = time.time()
        last: Optional[CandleSeries] = None
        for conn in self._ordered(source):
            key = f"{conn.name}:{symbol.upper()}:{interval}:{lookback}"
            cached = self._candle_cache.get(key)
            if cached and now - cached[0] < self._settings.candle_cache_ttl_s:
                return cached[1]
            series = await conn.get_candles(symbol, interval=interval, lookback=lookback)
            last = series
            if series.ok:
                self._candle_cache[key] = (now, series)
                return series
            logger.debug("[data] %s candles failed for %s (%s); trying fallback",
                         conn.name, symbol, series.error)
        return last or CandleSeries(symbol=symbol, interval=interval,
                                    error="all_sources_failed")

    def connectors(self) -> List[str]:
        return [c.name for c in self._chain]


_service: Optional[DataService] = None


def get_data_service() -> DataService:
    global _service
    if _service is None:
        _service = DataService()
    return _service
