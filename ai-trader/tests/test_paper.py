import pytest

from engine.costs import compute_costs
from engine.paper import PaperBroker, RejectedOrder, RiskLimits


def make(price=1000.0, **kw):
    b = PaperBroker(capital=1_000_000, slippage_bps=0, **kw)
    b.on_bar("TEST", price, price, price, price)
    return b


# ------------------------------------------------------------------ costs
def test_intraday_costs_components():
    buy = compute_costs("BUY", 100, 1000, "MIS")
    sell = compute_costs("SELL", 100, 1000, "MIS")
    assert buy["stt"] == 0 and sell["stt"] == pytest.approx(25.0)
    assert buy["stamp"] > 0 and sell["stamp"] == 0
    assert buy["brokerage"] == pytest.approx(min(20, 0.0003 * 100_000))
    gst = 0.18 * (sell["brokerage"] + sell["exchange"] + sell["sebi"])
    assert sell["gst"] == pytest.approx(gst, abs=1e-3)


def test_delivery_stt_both_sides():
    assert compute_costs("BUY", 10, 500, "CNC")["stt"] == pytest.approx(5.0)
    assert compute_costs("SELL", 10, 500, "CNC")["stt"] == pytest.approx(5.0)


# ------------------------------------------------------------------ entries / exits
def test_market_buy_and_manual_close_pnl():
    b = make()
    b.place_order("TEST", "BUY", 100, stop_loss=980)
    assert b.positions["TEST"].qty == 100
    b.on_bar("TEST", 1010, 1020, 1005, 1010)
    assert b.close_position("TEST")
    t = b.trades[0]
    assert t["gross_pnl"] == pytest.approx(1000.0)
    assert 0 < t["costs"] < 100
    assert t["net_pnl"] == pytest.approx(t["gross_pnl"] - t["costs"], abs=0.01)
    assert b.cash == pytest.approx(1_000_000 + t["net_pnl"], abs=0.02)


def test_stop_loss_hit():
    b = make()
    b.place_order("TEST", "BUY", 100, stop_loss=990)
    b.on_bar("TEST", 1000, 1001, 985, 988)
    assert not b.positions
    assert b.trades[0]["exit_reason"] == "STOP_LOSS"
    assert b.trades[0]["exit_price"] == 990
    assert b.trades[0]["net_pnl"] < 0


def test_gap_down_fills_at_open_not_stop():
    b = make()
    b.place_order("TEST", "BUY", 100, stop_loss=990)
    b.on_bar("TEST", 970, 975, 965, 972)
    assert b.trades[0]["exit_price"] == 970


def test_stop_checked_before_target_in_same_bar():
    b = make()
    b.place_order("TEST", "BUY", 100, stop_loss=990, target=1010)
    b.on_bar("TEST", 1000, 1015, 985, 1000)  # bar touches both
    assert b.trades[0]["exit_reason"] == "STOP_LOSS"


def test_target_hit():
    b = make()
    b.place_order("TEST", "BUY", 100, stop_loss=990, target=1010)
    b.on_bar("TEST", 1000, 1012, 999, 1011)
    assert b.trades[0]["exit_reason"] == "TARGET"
    assert b.trades[0]["net_pnl"] > 0


def test_trailing_stop_ratchets_up_never_down():
    b = make()
    b.place_order("TEST", "BUY", 100, stop_loss=980, trail_pct=0.01)
    b.on_bar("TEST", 1000, 1050, 1000, 1045)
    sl_after_rally = b.positions["TEST"].stop_loss
    assert sl_after_rally == pytest.approx(1050 * 0.99, abs=0.01)
    b.on_bar("TEST", 1045, 1046, 1040, 1041)       # pullback must not lower the stop
    assert b.positions["TEST"].stop_loss == sl_after_rally
    b.on_bar("TEST", 1041, 1042, 1030, 1032)       # hits trailing stop
    assert not b.positions
    assert b.trades[0]["net_pnl"] > 0


def test_short_intraday_profit():
    b = make()
    b.place_order("TEST", "SELL", 100, stop_loss=1020, target=980)
    b.on_bar("TEST", 1000, 1001, 975, 980)
    t = b.trades[0]
    assert t["side"] == "SHORT" and t["exit_reason"] == "TARGET"
    assert t["gross_pnl"] == pytest.approx(2000.0)


def test_slippage_is_adverse():
    b = PaperBroker(capital=1_000_000, slippage_bps=10)
    b.on_bar("TEST", 1000, 1000, 1000, 1000)
    o = b.place_order("TEST", "BUY", 10, stop_loss=990)
    assert o.fill_price == pytest.approx(1001.0)


def test_limit_buy_fills_when_touched():
    b = make()
    o = b.place_order("TEST", "BUY", 50, order_type="LIMIT", limit_price=995, stop_loss=985)
    assert o.status == "PENDING" and not b.positions
    b.on_bar("TEST", 1000, 1002, 999, 1001)
    assert o.status == "PENDING"
    b.on_bar("TEST", 1000, 1000, 994, 996)
    assert o.status == "FILLED" and o.fill_price == 995
    assert b.positions["TEST"].qty == 50


# ------------------------------------------------------------------ risk
def test_stop_loss_required():
    b = make()
    with pytest.raises(RejectedOrder, match="stop-loss"):
        b.place_order("TEST", "BUY", 10)


def test_stop_on_wrong_side_rejected():
    b = make()
    with pytest.raises(RejectedOrder, match="wrong side"):
        b.place_order("TEST", "BUY", 10, stop_loss=1010)


def test_position_size_limit():
    b = make()
    with pytest.raises(RejectedOrder, match="exceeds"):
        b.place_order("TEST", "BUY", 1000, stop_loss=999)  # 1,000,000 notional


def test_risk_per_trade_limit():
    b = make()
    with pytest.raises(RejectedOrder, match="per trade"):
        b.place_order("TEST", "BUY", 200, stop_loss=900)   # risk 20,000 > 1% of 1M


def test_short_not_allowed_for_delivery():
    b = make()
    with pytest.raises(RejectedOrder, match="intraday"):
        b.place_order("TEST", "SELL", 10, product="CNC", stop_loss=1010)


def test_max_open_positions():
    b = PaperBroker(capital=1_000_000, slippage_bps=0, risk=RiskLimits(max_open_positions=1))
    for s in ("A", "B"):
        b.on_bar(s, 100, 100, 100, 100)
    b.place_order("A", "BUY", 10, stop_loss=95)
    with pytest.raises(RejectedOrder, match="max open"):
        b.place_order("B", "BUY", 10, stop_loss=95)


def test_duplicate_client_id_returns_same_order():
    b = make()
    o1 = b.place_order("TEST", "BUY", 10, stop_loss=990, client_id="abc")
    o2 = b.place_order("TEST", "BUY", 10, stop_loss=990, client_id="abc")
    assert o1 is o2 and b.positions["TEST"].qty == 10


def test_daily_loss_halts_new_entries_but_allows_exits():
    b = PaperBroker(capital=1_000_000, slippage_bps=0,
                    risk=RiskLimits(max_daily_loss_pct=0.001, max_risk_per_trade_pct=0.01))
    b.on_bar("TEST", 1000, 1000, 1000, 1000)
    b.place_order("TEST", "BUY", 200, stop_loss=980)
    b.on_bar("TEST", 1000, 1000, 970, 975)     # stopped out, ~4000 loss > 1000 limit
    assert b.halted
    with pytest.raises(RejectedOrder, match="halted"):
        b.place_order("TEST", "BUY", 10, stop_loss=970)
    b.new_trading_day()
    assert not b.halted


def test_square_off_intraday_only():
    b = PaperBroker(capital=1_000_000, slippage_bps=0)
    for s in ("A", "B"):
        b.on_bar(s, 100, 100, 100, 100)
    b.place_order("A", "BUY", 10, product="MIS", stop_loss=95)
    b.place_order("B", "BUY", 10, product="CNC", stop_loss=95)
    b.square_off_intraday()
    assert "A" not in b.positions and "B" in b.positions


def test_cannot_close_more_than_held():
    b = make()
    b.place_order("TEST", "BUY", 10, stop_loss=990)
    with pytest.raises(RejectedOrder, match="cannot close"):
        b.place_order("TEST", "SELL", 20)


def test_summary_stats_and_trade_meta_recorded():
    b = make()
    meta = {"judge": "APPROVE BUY", "bull": "breakout", "bear": "low volume"}
    b.place_order("TEST", "BUY", 100, stop_loss=990, target=1010, meta=meta)
    b.on_bar("TEST", 1000, 1012, 999, 1011)
    b.place_order("TEST", "BUY", 100, stop_loss=990)
    b.on_bar("TEST", 1011, 1011, 980, 985)
    b.snapshot()
    s = b.summary()
    assert s["total_trades"] == 2 and s["wins"] == 1 and s["losses"] == 1
    assert s["win_rate"] == 0.5
    assert b.trades[0]["meta"]["judge"] == "APPROVE BUY"
    assert s["total_costs"] > 0


# ------------------------------------------------------------------ phase 2 additions
def test_preview_order_changes_nothing_and_reports_reason():
    b = make()
    assert b.preview_order("TEST", "BUY", 10, stop_loss=990)["ok"]
    r = b.preview_order("TEST", "BUY", 10)
    assert not r["ok"] and "stop-loss" in r["reason"]
    assert not b.positions and not b.orders


def test_size_for_risk_respects_limits():
    b = make()
    q = b.size_for_risk("TEST", 1000, 990)       # risk 10/share, limit 1% of 1M = 10,000 -> <= 980
    assert 0 < q <= 980
    b.place_order("TEST", "BUY", q, stop_loss=990)   # must be accepted by the real validator
    assert b.size_for_risk("TEST", 1000, 1000) == 0


def test_listener_called_and_faulty_listener_ignored():
    b = make()
    seen = []
    b.listeners.append(lambda t: (_ for _ in ()).throw(RuntimeError("boom")))
    b.listeners.append(seen.append)
    b.place_order("TEST", "BUY", 10, stop_loss=990)
    b.on_bar("TEST", 1000, 1001, 985, 988)
    assert len(seen) == 1 and seen[0]["exit_reason"] == "STOP_LOSS"
    assert seen[0]["initial_stop"] == 990 and seen[0]["bars_held"] >= 1


def test_state_restore_roundtrip(tmp_path):
    db = str(tmp_path / "p.db")
    b = PaperBroker(capital=1_000_000, slippage_bps=0, db_path=db)
    b.on_bar("TEST", 1000, 1000, 1000, 1000)
    b.place_order("TEST", "BUY", 50, stop_loss=990, target=1020, meta={"judge": "APPROVE BUY"})
    b.on_bar("TEST", 1000, 1005, 998, 1004)
    cash, pos = b.cash, b.positions["TEST"]
    b2 = PaperBroker(capital=1_000_000, slippage_bps=0, db_path=db, restore=True)
    assert b2.cash == pytest.approx(cash)
    assert b2.positions["TEST"].qty == 50 and b2.positions["TEST"].meta["judge"] == "APPROVE BUY"
    assert b2.positions["TEST"].target == 1020


def test_pending_limit_order_survives_restore_and_cancel_cleans_up(tmp_path):
    db = str(tmp_path / "p.db")
    b = PaperBroker(capital=1_000_000, slippage_bps=0, db_path=db)
    b.on_bar("TEST", 1000, 1000, 1000, 1000)
    o = b.place_order("TEST", "BUY", 10, order_type="LIMIT", limit_price=990, stop_loss=980)
    b2 = PaperBroker(capital=1_000_000, slippage_bps=0, db_path=db, restore=True)
    assert len(b2._pending) == 1
    assert b2.cancel_order(o.id) and not b2._pending


def test_non_persistent_broker_for_backtests():
    b = PaperBroker(capital=1_000_000, slippage_bps=0, persist=False)
    b.on_bar("T", 100, 100, 100, 100)
    b.place_order("T", "BUY", 10, stop_loss=95)
    b.close_position("T")
    assert len(b.trades) == 1
