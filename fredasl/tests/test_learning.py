import pytest
from engine import backtest as bt, learning as L
from engine.data import generate_universe

SYMS = ["RELIANCE", "TCS", "SBIN", "INFY"]


def mk_trade(**kw):
    t = {"id": "T1", "symbol": "X", "side": "LONG", "qty": 10, "product": "MIS", "entry_price": 100.0, "exit_price": 98.0,
         "opened_at": 0, "closed_at": 1, "exit_reason": "STOP_LOSS", "gross_pnl": -20.0, "costs": 5.0, "net_pnl": -25.0,
         "stop_loss": 98.0, "target": 104.0, "initial_stop": 98.0, "bars_held": 3, "entry_extreme_hi": 100.2, "entry_extreme_lo": 97.9, "meta": {}}
    t.update(kw)
    return t


def test_failure_classification():
    fa = L.analyze_failure(mk_trade(meta={"rel_vol": 0.6, "htf_aligned": False}))
    codes = [c["code"] for c in fa["causes"]]
    assert "VOLUME_WEAK" in codes and "COUNTER_TREND" in codes and "TECH_WRONG" in codes
    assert all(c["question"] for c in fa["causes"])


def test_gap_and_cost_and_logic():
    assert L.analyze_failure(mk_trade(exit_price=95.0, net_pnl=-55, gross_pnl=-50, costs=5))["primary"] == "EVENT_GAP"
    fa = L.analyze_failure(mk_trade(exit_reason="TARGET", gross_pnl=3.0, costs=5.0, net_pnl=-2.0, exit_price=100.3))
    assert "COST_DRAG" in [c["code"] for c in fa["causes"]]
    fa = L.analyze_failure(mk_trade(net_pnl=-5.0))          # does not equal gross - costs
    assert fa["primary"] == "LOGIC_ERROR"


def test_stop_too_tight_needs_evidence():
    t = mk_trade(entry_extreme_lo=98.0)
    fa = L.analyze_failure(t, future_closes=[99, 101, 104.5])
    assert fa["causes"][0]["code"] == "STOP_TOO_TIGHT" and fa["causes"][0]["fix"]["param"] == "stop_atr"


def test_registry_promote_rollback():
    j = L.Journal()
    r = L.StrategyRegistry(j)
    v1 = r.current("ema_cross")
    assert v1["version"] == 1
    v2 = r.promote("ema_cross", {**v1["params"], "rr": 3.0}, {"test": {"expectancy_R": 0.2}}, "x")
    assert v2["version"] == 2 and r.current("ema_cross")["params"]["rr"] == 3.0
    back = r.rollback("ema_cross", "bad")
    assert back["version"] == 1 and r.current("ema_cross")["version"] == 1
    assert [h["status"] for h in r.history("ema_cross")] == ["stable", "rolled_back"]
    assert r.rollback("ema_cross", "again") is None          # cannot roll back past v1


def test_proposals_are_human_gated():
    j = L.Journal()
    pid = j.propose("Change gate", "body")
    assert j.propose("Change gate", "body") is None             # no duplicates
    assert j.proposals("pending")[0]["id"] == pid
    assert j.decide_proposal(pid, True) and not j.decide_proposal(pid, True)
    # nothing in the learning module applies code changes
    import inspect
    assert "exec(" not in inspect.getsource(L) and "open(" not in inspect.getsource(L)


def test_no_promotion_without_edge():
    ds = bt.Dataset(generate_universe(days=250, seed=11, symbols=SYMS, edge=0.0))
    j = L.Journal()
    reg = L.StrategyRegistry(j)
    rep = L.improve(ds, j, reg, "ema_cross", n_random=12, symbols=SYMS)
    assert rep["outcome"] in ("NO_CHANGE", "REJECTED")
    assert reg.current("ema_cross")["version"] == 1


def test_finds_injected_edge_and_validates_on_fresh_holdout():
    ds = bt.Dataset(generate_universe(days=250, seed=7, symbols=SYMS, edge=0.35))
    hold = bt.Dataset(generate_universe(days=120, seed=99, symbols=SYMS, edge=0.35))
    j = L.Journal()
    reg = L.StrategyRegistry(j)
    out = []
    for strategy in ("ema_cross", "breakout", "supertrend"):
        rep = L.improve(ds, j, reg, strategy, holdout=hold, n_random=14, symbols=SYMS)
        out.append(rep)
        assert rep["outcome"] in ("PROMOTED", "REJECTED", "NO_CHANGE")
        if rep["outcome"] == "PROMOTED":
            assert all(g["ok"] for g in rep["gates"])
            assert rep["test"]["candidate"]["expectancy_R"] > 0
            assert reg.current(strategy)["version"] == rep["to_version"] > 1
    # every report must carry its gate trail so a human can audit it
    assert all("gates" in r for r in out)
    assert len(j.q("SELECT 1 FROM improvements")) == 3


def test_monitor_live_rolls_back_underperformer():
    j = L.Journal()
    reg = L.StrategyRegistry(j)
    v1 = reg.current("ema_cross")
    v2 = reg.promote("ema_cross", v1["params"], {"test": {"expectancy_R": 0.30}}, "x")
    bad = [mk_trade(id=f"t{i}", meta={"strategy_version": v2["label"]}) for i in range(25)]
    assert L.monitor_live(reg, bad[:5])["action"] == "none"          # too few trades
    out = L.monitor_live(reg, bad)
    assert out["action"] == "rolled_back" and reg.current("ema_cross")["version"] == 1


def test_agent_accuracy_skill():
    import numpy as np
    j = L.Journal()
    rng = np.random.default_rng(0)
    for _ in range(300):
        o = rng.random() < 0.5
        j.add_prediction("good", 0.8 if o else 0.2, o, "bt")
        j.add_prediction("noise", 0.5, o, "bt")
        j.add_prediction("liar", 0.2 if o else 0.8, o, "bt")
    acc = {a["agent"]: a for a in j.agent_accuracy()}
    assert acc["good"]["skill"] > 0.5 and acc["liar"]["skill"] < 0 and abs(acc["noise"]["skill"]) < 0.05


def test_learner_on_trade_and_dashboard():
    lr = L.Learner()
    for i in range(9):
        lr.on_trade(mk_trade(id=f"t{i}", meta={"rel_vol": 0.5}))
    assert lr.improvement_due()
    d = lr.dashboard([mk_trade(id="a")])
    assert d["mistakes"]["count"] == 9 and d["current"]["version"] == 1
    import json; json.dumps(d, default=str)


def test_orchestrator_uses_registry_strategy():
    from engine.master import Orchestrator
    from engine import analysis as A
    d = generate_universe(days=40, seed=3, symbols=["SBIN"], edge=0.35)["SBIN"]
    hits = 0
    for i in range(300, len(d), 7):
        c = A.candidate_from_strategy(d.iloc[:i], "breakout", {"stop_atr": 2.0, "rr": 3.0})
        if c:
            hits += 1
            assert c["strategy"] == "breakout" and abs(c["target"] - c["entry"]) == pytest.approx(3.0 * 2.0 * c["atr"], rel=0.01)
            a = Orchestrator().analyze("SBIN", d.iloc[:i], strategy=("breakout", {"stop_atr": 2.0, "rr": 3.0}), strategy_version="breakout@v1")
            assert a["candidate"]["strategy"] == "breakout"
            break
    assert hits
