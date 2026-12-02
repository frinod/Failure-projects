"""
app/connectors/base.py
======================
Pluggable market-data connector interface.

Every data source (Yahoo, NSE public, a broker feed later) implements
BaseConnector. The rest of the system depends only on this interface, so
swapping or adding a source never touches analysis, agents, or the API.

Honesty note
------------
  Quote.delay_seconds records how stale the price is. Free sources are not
  zero-delay; this field makes the latency explicit rather than pretending
  otherwise.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Quote:
    """A single point-in-time price snapshot."""
    symbol: str
    price: float
    previous_close: float = 0.0
    open: float = 0.0
    day_high: float = 0.0
    day_low: float = 0.0
    volume: float = 0.0
    currency: str = "INR"
    source: str = ""
    delay_seconds: float = 0.0          # honest staleness indicator
    timestamp: float = 0.0              # epoch seconds
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None and self.price > 0

    @property
    def change(self) -> float:
        return round(self.price - self.previous_close, 4) if self.previous_close else 0.0

    @property
    def change_pct(self) -> float:
        if not self.previous_close:
            return 0.0
        return round((self.price - self.previous_close) / self.previous_close * 100, 4)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol, "price": self.price,
            "previous_close": self.previous_close, "open": self.open,
            "day_high": self.day_high, "day_low": self.day_low,
            "volume": self.volume, "currency": self.currency,
            "source": self.source, "delay_seconds": self.delay_seconds,
            "timestamp": self.timestamp, "change": self.change,
            "change_pct": self.change_pct, "error": self.error,
        }


@dataclass
class Candle:
    """One OHLCV bar."""
    timestamp: float        # epoch seconds (bar open)
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {"t": self.timestamp, "o": self.open, "h": self.high,
                "l": self.low, "c": self.close, "v": self.volume}


@dataclass
class CandleSeries:
    """A sequence of candles for one symbol/interval."""
    symbol: str
    interval: str
    candles: List[Candle] = field(default_factory=list)
    source: str = ""
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None and len(self.candles) > 0

    @property
    def closes(self) -> List[float]:
        return [c.close for c in self.candles]

    @property
    def highs(self) -> List[float]:
        return [c.high for c in self.candles]

    @property
    def lows(self) -> List[float]:
        return [c.low for c in self.candles]

    @property
    def volumes(self) -> List[float]:
        return [c.volume for c in self.candles]

    def to_dict(self) -> Dict[str, Any]:
        return {"symbol": self.symbol, "interval": self.interval,
                "source": self.source, "error": self.error,
                "candles": [c.to_dict() for c in self.candles]}


class BaseConnector(ABC):
    """
    Interface every market-data source implements.

    All methods must never raise: on failure they return a Quote/CandleSeries
    with the `error` field set. Callers check `.ok`.
    """

    name: str = "base"

    @abstractmethod
    async def get_quote(self, symbol: str) -> Quote:
        """Return the latest available quote for `symbol`."""

    @abstractmethod
    async def get_candles(
        self,
        symbol: str,
        interval: str = "5m",
        lookback: str = "5d",
    ) -> CandleSeries:
        """Return historical OHLCV candles."""

    def normalise_symbol(self, symbol: str) -> str:
        """Default: pass through. Subclasses add exchange suffixes."""
        return symbol
