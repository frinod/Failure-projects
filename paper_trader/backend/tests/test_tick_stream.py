"""
Tests for the tick store and WebSocket tick-handling logic.
Network/market-hours NOT required: we test the store and the tick-parse path
with synthetic messages.
"""
import time

import pytest

from app.connectors.tick_store import InMemoryTickStore, Tick


def test_inmemory_store_set_get():
    store = InMemoryTickStore()
    store.set(Tick(symbol="RELIANCE", ltp=1320.5, timestamp=time.time()))
    t = store.get("reliance")  # case-insensitive
    assert t is not None and t.ltp == 1320.5


def test_tick_age():
    t = Tick(symbol="X", ltp=1.0, timestamp=time.time() - 5)
    assert 4.5 < t.age_seconds < 6


def test_store_all_and_clear():
    store = InMemoryTickStore()
    store.set(Tick("A", 1.0, time.time()))
    store.set(Tick("B", 2.0, time.time()))
    assert set(store.all().keys()) == {"A", "B"}
    store.clear()
    assert store.all() == {}


def test_stream_handle_tick_writes_store(monkeypatch):
    from app.connectors import angel_ws
    # Build a stream without starting the socket.
    stream = angel_ws.AngelTickStream(session=None, symbols=[])
    stream._token_to_symbol = {"2885": "RELIANCE"}
    # Angel sends LTP scaled by 100 (paise).
    stream._handle_tick({"token": "2885", "last_traded_price": 132050})
    t = stream._store.get("RELIANCE")
    assert t is not None
    assert t.ltp == 1320.5  # 132050 / 100


def test_stream_ignores_zero_ltp():
    from app.connectors import angel_ws
    stream = angel_ws.AngelTickStream(session=None, symbols=[])
    stream._token_to_symbol = {"999": "FOO"}
    before = stream._store.get("FOO")
    stream._handle_tick({"token": "999", "last_traded_price": 0})
    assert stream._store.get("FOO") == before  # unchanged


def test_tick_store_fallback_is_memory(monkeypatch):
    # With no PT_REDIS_URL, the store must be in-memory (never raises).
    monkeypatch.delenv("PT_REDIS_URL", raising=False)
    import app.connectors.tick_store as ts
    ts._store = None  # reset singleton
    store = ts.get_tick_store()
    assert store.backend == "memory"
