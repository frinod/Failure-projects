"""
Tests for the Angel One connector and the DataService fallback chain.
All network/SDK calls are mocked -- no live Angel or Yahoo calls here.
"""
import pytest

from app.connectors.base import BaseConnector, CandleSeries, Quote
from app.connectors.registry import DataService


# ── Fake connectors ─────────────────────────────────────────────────────────

class FakePrimary(BaseConnector):
    name = "primary"
    def __init__(self, fail=False):
        self.fail = fail
        self.quote_calls = 0
    async def get_quote(self, symbol):
        self.quote_calls += 1
        if self.fail:
            return Quote(symbol=symbol, price=0.0, source=self.name, error="primary_down")
        return Quote(symbol=symbol, price=100.0, previous_close=99.0, source=self.name)
    async def get_candles(self, symbol, interval="5m", lookback="5d"):
        if self.fail:
            return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                                error="primary_down")
        return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                            candles=[])  # ok=False because empty; see note below


class FakeFallback(BaseConnector):
    name = "fallback"
    def __init__(self):
        self.quote_calls = 0
    async def get_quote(self, symbol):
        self.quote_calls += 1
        return Quote(symbol=symbol, price=200.0, previous_close=199.0, source=self.name)
    async def get_candles(self, symbol, interval="5m", lookback="5d"):
        from app.connectors.base import Candle
        return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                            candles=[Candle(0, 1, 1, 1, 1, 1)])


async def test_primary_used_when_healthy():
    ds = DataService(connectors=[FakePrimary(fail=False), FakeFallback()])
    q = await ds.get_quote("TEST")
    assert q.source == "primary"
    assert q.price == 100.0


async def test_fallback_on_primary_failure():
    primary = FakePrimary(fail=True)
    fallback = FakeFallback()
    ds = DataService(connectors=[primary, fallback])
    q = await ds.get_quote("TEST")
    assert q.source == "fallback"
    assert q.price == 200.0
    assert primary.quote_calls == 1  # primary was tried first
    assert fallback.quote_calls == 1


async def test_explicit_source_bypasses_chain():
    ds = DataService(connectors=[FakePrimary(fail=True), FakeFallback()])
    q = await ds.get_quote("TEST", source="fallback")
    assert q.source == "fallback"


async def test_candle_fallback():
    ds = DataService(connectors=[FakePrimary(fail=True), FakeFallback()])
    cs = await ds.get_candles("TEST")
    assert cs.source == "fallback"
    assert cs.ok


def test_connectors_listed_in_order():
    ds = DataService(connectors=[FakePrimary(), FakeFallback()])
    assert ds.connectors() == ["primary", "fallback"]


# ── Angel connector unit tests (mocked session, no network) ─────────────────

class _FakeSmart:
    def ltpData(self, exchange, tsym, token):
        return {"status": True, "data": {"ltp": 1320.5, "close": 1313.4,
                                         "open": 1300.0, "high": 1325.0, "low": 1298.0}}


class _FakeSession:
    smart = _FakeSmart()
    feed_token = "x"
    def credentials_present(self):
        return True
    async def ensure_logged_in(self):
        return True
    def status(self):
        return {"logged_in": True, "credentials": True}


async def test_angel_quote_parses_ltp(monkeypatch):
    from app.connectors import angel
    monkeypatch.setattr(angel.instruments, "resolve",
                        lambda s: ("2885", "NSE", "RELIANCE-EQ"))
    conn = angel.AngelOneConnector(session=_FakeSession())
    q = await conn.get_quote("RELIANCE")
    assert q.ok
    assert q.price == 1320.5
    assert q.previous_close == 1313.4
    assert q.delay_seconds == 0.0      # near-real-time, not delayed
    assert q.source == "angel"


async def test_angel_unavailable_without_credentials():
    from app.connectors.angel import AngelOneConnector

    class _NoCreds(_FakeSession):
        def credentials_present(self):
            return False
        async def ensure_logged_in(self):
            return False
    conn = AngelOneConnector(session=_NoCreds())
    assert conn.available() is False
    q = await conn.get_quote("RELIANCE")
    assert not q.ok
    assert q.error == "angel_session_unavailable"
