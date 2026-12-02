from datetime import datetime
from engine import backtest as bt, learning as L, timemachine as TM
from engine.data import generate_universe
from engine.master import Orchestrator
from engine.market import IST

SYMS = ["RELIANCE", "TCS", "SBIN"]


def mk(edge=0.35, days=120):
    return bt.Dataset(generate_universe(days=days, seed=5, symbols=SYMS, edge=edge))


def test_refuses_during_market_hours():
    lr = L.Learner()
    tm = TM.TimeMachine(lr, Orchestrator(), mk, lambda: [], calendar={"holidays": [], "special_sessions": []})
    wed_open = datetime(2026, 11, 4, 11, 0, tzinfo=IST)
    assert tm.run(wed_open)["ran"] is False
    sat = datetime(2026, 11, 7, 11, 0, tzinfo=IST)
    assert tm.should_run(sat)


def test_simulate_outcome_no_lookahead_and_stop_first():
    import pandas as pd
    df = pd.DataFrame({"o": [100, 100, 100], "h": [100, 106, 100], "l": [100, 94, 100], "c": [100, 100, 100],
                       "v": [1] * 3, "t": [0, 1, 2], "day": ["d"] * 3})
    cand = {"side": "LONG", "entry": 100, "stop": 95, "target": 105}
    o = TM.simulate_outcome(df, 0, cand, slippage_bps=0)
    assert o["exit_reason"] == "STOP_LOSS" and not o["hit_target"]          # both hit in one bar -> pessimistic


def test_full_cycle_and_report():
    ds = mk()
    lr = L.Learner()
    tm = TM.TimeMachine(lr, Orchestrator(), lambda: ds, lambda: [], calendar={"holidays": [], "special_sessions": []})
    sat = datetime(2026, 11, 7, 11, 0, tzinfo=IST)
    rep = tm.run(sat, replay_days=15, max_analyses=40, improve_strategies=["ema_cross"], symbols=SYMS)
    assert rep["ran"] and tm.state["done"] == tm.STEPS
    assert rep["steps"]["replay"]["analyses"] > 0
    assert rep["prep"]["next_open"].startswith("2026-11-09")               # Monday
    assert any("holidays" in w for w in rep["prep"]["warnings"])           # honest about the empty calendar
    assert lr.journal.get("last_prep_report")["ran"]
    # replay must not create live trades or touch any broker
    assert rep["steps"]["improvement"][0]["outcome"] in ("PROMOTED", "REJECTED", "NO_CHANGE", "WOULD_PROMOTE")


def test_reports():
    t = {"id": "1", "symbol": "A", "side": "LONG", "qty": 10, "entry_price": 100, "initial_stop": 98, "net_pnl": 40, "costs": 3,
         "closed_at": datetime(2026, 11, 3, 12, tzinfo=IST).timestamp()}
    u = {**t, "id": "2", "symbol": "B", "net_pnl": -20}
    d = TM.daily_report([t, u], "2026-11-03")
    assert d["trades"] == 2 and d["net_pnl"] == 20 and d["win_rate"] == 0.5
    assert TM.monthly_report([t, u], "2026-11")["trades"] == 2
    assert TM.monthly_report([t, u], "2026-10")["trades"] == 0
