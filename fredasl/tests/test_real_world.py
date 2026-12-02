"""The real-price pipeline end to end, with a stand-in for Angel One: real history -> live quotes -> 5-minute bars -> AI -> paper trades."""
from datetime import date

import numpy as np
import pytest

from fake_feed import Clock, FakeFeed
from helpers import Eager
from fredasl import realworld as RW
from fredasl.audit import run_audit
from fredasl.autotrader import fundamentals_of
from fredasl.service import Service
from fredasl.simworld import BARS
from fredasl.universe import load_universe
from server import create_app


@pytest.fixture(scope="module")
def companies():
    return [u for u in load_universe() if u["curated"]][:30]


def make(companies, clock, tmp_path=None, short=(), eager=True):
    feed = FakeFeed({u["symbol"]: u["name"] for u in companies}, short)
    ledger = str(tmp_path / "ledger.jsonl") if tmp_path else None
    svc = Service(real=True, feed=feed, universe=companies, clock=clock, amount=10000, ledger_path=ledger)
    svc.start = lambda: None
    svc.real.connect()
    svc.boot["phase"] = "loading"
    svc._boot_real()
    assert svc.boot["phase"] == "ready", svc.boot
    svc.real.on_quotes = svc._on_quotes
    if eager:
        svc.trader.orch = Eager()
    return svc


def run_bars(svc, clock, n):
    for _ in range(n):
        svc._on_quotes(svc.real.quotes(svc.w))
        clock.advance(5)
        while svc._bar_due():
            svc.tick()


def test_nothing_runs_and_no_price_exists_before_connect(companies):
    svc = Service(real=True, feed=FakeFeed({}), universe=companies)
    client = create_app(svc).test_client()
    assert svc.w is None and svc.state()["needs_connect"] is True and client.get("/api/state").status_code == 200
    assert client.get("/api/market").status_code == 409 and client.post("/api/budget", json={"amount": 2000}).status_code == 409


def test_history_comes_from_the_feed_and_stops_before_today(companies):
    svc = make(companies, Clock(2026, 11, 3, 9, 10))
    w = svc.w
    assert w.today == date(2026, 11, 3) and w.dates[-1] == date(2026, 11, 2) and w.D == RW.HISTORY_DAYS and w.N == 30
    o, h, l, c, v = svc.real._ohlc(w.symbols[0], w.dates[-1])
    assert w.C[0, -1] == pytest.approx(c) and w.O[0, -1] == pytest.approx(o) and w.V[0, -1] == pytest.approx(v)
    assert w.u[0]["data_source"] == RW.UNAVAILABLE and w.u[0]["pe"] is None and fundamentals_of(w.u[0]) is None
    page = svc.company(w.symbols[0])
    assert page["fundamentals"]["source"] == RW.UNAVAILABLE and page["peers"] is not None


def test_company_with_incomplete_history_is_left_out_not_invented(companies):
    bad = companies[3]["symbol"]
    svc = make(companies, Clock(2026, 11, 3, 9, 10), short=[bad])
    assert bad not in svc.w.symbols and svc.boot["dropped"] == [bad] and svc.w.N == 29


def test_starting_mid_session_fills_finished_bars_from_real_candles(companies):
    svc = make(companies, Clock(2026, 11, 3, 11, 2))
    w = svc.w
    assert w.b == 21 and w.today == date(2026, 11, 3)
    o = svc.real._ohlc(w.symbols[0], w.today)[0]
    assert w.day_open[0] == pytest.approx(o) and w.bars_due() == w.b


def test_quotes_build_real_bars_and_closed_market_quotes_are_ignored(companies):
    clock = Clock(2026, 11, 3, 9, 15)
    svc = make(companies, clock)
    w = svc.w
    w.ingest([{"symbol": w.symbols[0], "ltp": 500.0, "open": 490.0, "high": 505.0, "low": 488.0, "volume": 1000, "avg_price": 495.0, "upper_circuit": 600.0, "lower_circuit": 400.0}])
    w.ingest([{"symbol": w.symbols[0], "ltp": 503.0, "open": 490.0, "high": 505.0, "low": 488.0, "volume": 1600, "avg_price": 496.0, "upper_circuit": 600.0, "lower_circuit": 400.0}])
    assert w.step()
    assert (w.bo[0, 0], w.bc[0, 0], w.bv[0, 0]) == (490.0, 503.0, 1600.0) and w.bh[0, 0] >= 503.0 and w.hi_band[0] == 600.0 and w.vwap()[0] == pytest.approx(496.0)
    clock.now = clock.now.replace(hour=16)
    w.ingest([{"symbol": w.symbols[0], "ltp": 999.0}])
    assert w.last[0] == 503.0


def test_stale_or_closed_market_blocks_the_ai_gates(companies):
    clock = Clock(2026, 11, 3, 10, 0)
    w = make(companies, clock).w
    assert w.market_live and not w.data_fresh
    clock.now = clock.now.replace(hour=16)
    assert not w.market_live


@pytest.mark.parametrize("args", [(2026, 11, 10, 10, 0), (2026, 11, 14, 10, 0), (2026, 11, 9, 16, 0)])
def test_no_bars_on_holidays_weekends_or_after_close(companies, args):
    clock = Clock(*args)
    svc = make(companies, clock)
    assert svc.w.today > clock.now.date() and svc.w.bars_due() == 0 and not svc._bar_due()


def test_full_session_paper_trades_at_real_prices_then_rolls_past_a_holiday(companies, tmp_path):
    clock = Clock(2026, 11, 9, 9, 15)
    svc = make(companies, clock, tmp_path)
    svc.prepare()
    run_bars(svc, clock, BARS)
    w, trades = svc.w, svc.trader.all_trades()
    assert svc.day_no == 1 and w.today == date(2026, 11, 11) and w.dates[-1] == date(2026, 11, 9) and w.b == 0
    assert trades and not svc.trader.broker.positions and not svc.trader.inc.open()
    assert svc.state()["ai_ready"] is True and svc.state()["data_mode"] == "real"
    assert run_audit(svc.trader, svc.brain)["ok"]
    assert w.bridge_day(0, w.D - 1)["day"].iloc[0] == "2026-11-09"
    with pytest.raises(ValueError, match="real market"):
        svc.control("pause")
    again = make(companies, Clock(2026, 11, 11, 9, 0), tmp_path)
    assert len(again.trader.all_trades()) == len(trades)
    assert again.trader.account_balance() == pytest.approx(svc.trader.account_balance(), abs=0.5)
    assert len(again.trader.day_log) == 1


def test_real_committee_runs_without_fundamentals_and_without_errors(companies):
    clock = Clock(2026, 11, 3, 9, 15)
    svc = make(companies, clock, eager=False)
    run_bars(svc, clock, 12)
    records = svc.trader.order_block
    assert records and not [i for i in svc.trader.inc.items if i["severity"] in ("error", "critical")]
    assert any("fundamental: abstain" in (r.get("summary") or "") for r in records)


def test_a_session_with_no_quotes_is_not_added_to_history(companies):
    clock = Clock(2026, 11, 3, 9, 15)
    w = make(companies, clock).w
    last = w.dates[-1]
    w.end_day()
    assert w.dates[-1] == last and w.today == date(2026, 11, 4)


def test_failed_history_is_reported(companies):
    feed = FakeFeed({u["symbol"]: u["name"] for u in companies})
    feed.candles = lambda *a: []
    svc = Service(real=True, feed=feed, universe=companies, clock=Clock(2026, 11, 3, 9, 10))
    svc.start = lambda: None
    feed.connect()
    svc._boot_real()
    assert svc.boot["phase"] == "failed" and "history" in svc.boot["error"] and svc.w is None
