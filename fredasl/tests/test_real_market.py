"""Real market clock, read-only Angel One feed, and the Real Account lock. No test contacts the broker."""
import re
from datetime import datetime

import pytest

from fredasl import angel as A, market_clock as MC
from fredasl.service import REAL_LOCKED, Service
from fredasl.universe import load_universe

SECRET = "PASSW0RD-MUST-NOT-LEAK"


def at(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=MC.IST)


@pytest.mark.parametrize("now,state", [(at(2026, 11, 9, 9, 14), "PRE-OPEN"), (at(2026, 11, 9, 9, 15), "OPEN"), (at(2026, 11, 9, 15, 29), "OPEN"), (at(2026, 11, 9, 15, 30), "CLOSED"),
                                       (at(2026, 11, 9, 8, 59), "CLOSED"), (at(2026, 11, 10, 11, 0), "CLOSED"), (at(2026, 11, 14, 11, 0), "CLOSED")])
def test_real_market_state(now, state):
    assert MC.status(now)["state"] == state


def test_holiday_is_named_and_next_open_skips_it():
    s = MC.status(at(2026, 11, 9, 16, 0))
    assert s["next_open"].startswith("Wed 11 Nov 2026 09:15")
    assert "Balipratipada" in MC.status(at(2026, 11, 10, 10, 0))["detail"]


class FakeApi:
    def __init__(self, login=True):
        self.login, self.calls = login, []

    def generateSession(self, client, password, totp):
        return {"status": self.login, "message": "bad login", "data": {}}

    def getMarketData(self, mode, tokens):
        self.calls.append(tokens["NSE"])
        return {"status": True, "data": {"fetched": [{"symbolToken": t, "ltp": 100.5, "close": 100.0, "percentChange": 0.5, "exchTradeTime": "09-Nov-2026 15:29:59"} for t in tokens["NSE"]]}}

    def placeOrder(self, *a, **k):
        raise AssertionError("a real order was attempted")


def make(tmp_path, api, names=None, **kw):
    env = tmp_path / "broker.env"
    env.write_text(f"ANGEL_API_KEY=key\nANGEL_CLIENT_ID=id\nANGEL_PASSWORD={SECRET}\nANGEL_TOTP_SECRET=ABCDEFGHIJKLMNOP\nOTHER=x\n")
    names = names or {"RELIANCE": "Reliance", "NOTLISTED": "Gone"}
    return A.AngelData(names, str(env), connector=lambda key: api, tokens=lambda: {"RELIANCE": "2885"}, totp=lambda s: "123456", pause=0, **kw)


def test_connect_reads_real_quotes_and_reports_unknown_symbols(tmp_path):
    d = make(tmp_path, FakeApi())
    s = d.connect()
    d.disconnect()
    assert s["connected"] and s["error"] is None and s["unmapped"] == ["NOTLISTED"]
    assert s["quotes"][0]["symbol"] == "RELIANCE" and s["quotes"][0]["ltp"] == 100.5 and s["quotes"][0]["last_trade"]


def test_large_watchlists_are_split_into_angel_sized_requests(tmp_path):
    api = FakeApi()
    d = make(tmp_path, api)
    d._api, d.by_token, d.names = api, {str(i): f"S{i}" for i in range(120)}, {f"S{i}": "x" for i in range(120)}
    d.refresh()
    assert [len(c) for c in api.calls] == [50, 50, 20] and len(d.quotes) == 120


def test_failed_login_reports_reason_without_any_credential(tmp_path):
    s = make(tmp_path, FakeApi(login=False)).connect()
    assert not s["connected"] and "bad login" in s["error"] and SECRET not in repr(s)


def test_crash_during_login_does_not_echo_the_request(tmp_path):
    def boom(key):
        raise RuntimeError(f"request failed with {SECRET}")
    d = make(tmp_path, FakeApi())
    d._connector = boom
    s = d.connect()
    assert s["error"] == "Could not connect (RuntimeError)" and SECRET not in repr(s)


def test_expired_session_renews_itself_but_a_refused_login_stops(tmp_path):
    api = FakeApi()
    d = make(tmp_path, api)
    d.connect()
    d._stop.set()
    logins = []
    d._connector = lambda key: logins.append(1) or api
    good, api.getMarketData = api.getMarketData, lambda *a: (_ for _ in ()).throw(RuntimeError("Invalid Token"))
    d.poll_once()
    assert logins == [1] and d.connected
    api.login = False
    d.poll_once()
    assert logins == [1, 1] and not d.connected and "refused" in d.error


def test_candles_are_requested_in_angel_format_and_retried(tmp_path):
    api = FakeApi()
    d = make(tmp_path, api)
    d.connect()
    d.disconnect()
    d._api, d.candle_pause, calls = api, 0, []

    def flaky(params):
        calls.append(params)
        if len(calls) == 1:
            raise RuntimeError("Access denied because of exceeding access rate")
        return {"status": True, "data": [["2026-11-09T09:15:00+05:30", 1, 2, 0.5, 1.5, 10]]}
    api.getCandleData = flaky
    rows = d.candles("RELIANCE", "FIVE_MINUTE", datetime(2026, 11, 9, 9, 15), datetime(2026, 11, 9, 15, 30))
    assert len(rows) == 1 and len(calls) == 2
    assert calls[0] == {"exchange": "NSE", "symboltoken": "2885", "interval": "FIVE_MINUTE", "fromdate": "2026-11-09 09:15", "todate": "2026-11-09 15:30"}


def test_missing_credentials_are_named_without_values(tmp_path):
    env = tmp_path / "e.env"
    env.write_text("ANGEL_API_KEY=key\n")
    with pytest.raises(ValueError, match="ANGEL_PASSWORD"):
        A.read_credentials(str(env))


def test_project_contains_no_real_order_call():
    for path in (A.__file__, __import__("fredasl.service", fromlist=["x"]).__file__):
        assert not re.search(r"placeOrder|modifyOrder|cancelOrder|gttCreateRule|convertPosition", open(path, encoding="utf-8").read().replace("place_order", "")), path


def test_real_account_is_locked_and_nothing_connects_by_itself():
    svc = Service(seed=4, autoplay=False, universe=load_universe(), dataset_symbols=12)
    with pytest.raises(ValueError, match="locked"):
        svc.set_platform("real")
    assert svc.set_platform("paper") == {"platform": "paper"} and svc.state()["platform"] == "paper"
    v = svc.real_view()
    assert v["real_trading_locked"] is True and v["connected"] is False and "confirm" in REAL_LOCKED
