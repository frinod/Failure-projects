"""
tests/conftest.py
=================
Shared fixtures. Tests are network-free: synthetic CandleSeries and a fake
connector are injected so the suite is deterministic and fast.
"""
from __future__ import annotations

import math
import time

import pytest

from app.connectors.base import BaseConnector, Candle, CandleSeries, Quote


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    """
    Point the SQLite persistence at a fresh temp DB for EVERY test, so tests
    never read/write the real data/paper_trader.db and stay isolated.
    """
    import app.core.db as db
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    yield
    monkeypatch.setattr(db, "_conn", None)


def make_series(closes, symbol="TEST", interval="5m"):
    """Build a CandleSeries from a list of closes (OHLC derived simply)."""
    candles = []
    t0 = time.time() - len(closes) * 300
    prev = closes[0]
    for i, c in enumerate(closes):
        high = max(prev, c) * 1.002
        low = min(prev, c) * 0.998
        candles.append(Candle(timestamp=t0 + i * 300, open=prev,
                              high=high, low=low, close=c, volume=1000 + i))
        prev = c
    return CandleSeries(symbol=symbol, interval=interval, candles=candles, source="synthetic")


def trending_closes(n=120, start=100.0, step=0.5):
    """A clean uptrend."""
    return [round(start + i * step, 4) for i in range(n)]


def downtrend_closes(n=120, start=160.0, step=0.5):
    return [round(start - i * step, 4) for i in range(n)]


class FakeConnector(BaseConnector):
    """Deterministic connector for paper-engine tests -- no network."""

    name = "fake"

    def __init__(self, price=100.0):
        self._price = price

    async def get_quote(self, symbol: str) -> Quote:
        return Quote(symbol=symbol, price=self._price, previous_close=self._price,
                     source=self.name, timestamp=time.time())

    async def get_candles(self, symbol: str, interval="5m", lookback="5d") -> CandleSeries:
        return make_series(trending_closes(), symbol=symbol, interval=interval)


@pytest.fixture
def uptrend_series():
    return make_series(trending_closes())


@pytest.fixture
def downtrend_series():
    return make_series(downtrend_closes())
