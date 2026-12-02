import numpy as np
import pandas as pd
import pytest
from helpers import Eager
from fredasl import research as R, evaluation as E
from fredasl.universe import load_universe
from fredasl.simworld import World
from fredasl.screener import Screener
from fredasl.autotrader import AutoTrader
from fredasl.brain import Brain
from fredasl.selfheal import check_invariants
from engine import backtest as bt
from engine.learning import Journal, StrategyRegistry


@pytest.fixture(scope="module")
def uni():
    return load_universe()


@pytest.fixture(scope="module")
def world_ds(uni):
    w = World(uni, seed=3)
    return w, R.build_dataset(w, 18, 24)


def test_lookahead_audit_passes_causal_rules_and_catches_a_peeking_rule(world_ds, monkeypatch):
    w, ds = world_ds
    df = next(iter(ds.data.values()))
    for e in ("c > ema(c, 50)", "adx(14) > 20", "relvol(20) > 1.0", "c > vwap()"):
        assert R.lookahead_audit(e, df)["ok"], e

    real = R.exprlang.signal_array

    def peeking(expr, d):                      # a rule that 'knows' whether the NEXT close is higher
        return (d["c"].shift(-1) > d["c"]).fillna(False).values
    monkeypatch.setattr(R.exprlang, "signal_array", peeking)
    assert not R.lookahead_audit("anything", df)["ok"]
    monkeypatch.setattr(R.exprlang, "signal_array", real)


def test_dataset_has_aligned_days(world_ds):
    _, ds = world_ds
    assert len(ds.data) >= 6 and len(ds.days) == 24
    for df in ds.data.values():
        assert set(df["day"]) == set(ds.days)
        assert (df["h"] >= df[["o", "c"]].max(axis=1) - 1e-6).all() and (df["l"] <= df[["o", "c"]].min(axis=1) + 1e-6).all()


def _fake_eval(v1, v2_by_period, trades=60):
    """bt.evaluate stand-in: expectancy depends on (has filter, period)."""
    def f(ds, name, params, period, symbols=None, **kw):
        key = ("v2" if params.get("filter_long") else "v1", period[0])
        r = (v2_by_period if key[0] == "v2" else v1)[period[0]]
        return {"metrics": {"trades": trades, "expectancy_R": r, "win_rate": .5, "profit_factor": 1.0, "net_pnl": 0, "max_dd_pct": 1, "sharpe": 0, "return_pct": 0,
                            "expectancy": 0, "total_costs": 0, "avg_bars": 5, "avg_win": 1, "avg_loss": 1, "wins": 30}, "by_symbol": {}, "trades": [], "daily": pd.Series(dtype=float)}
    return f


def _setup(world_ds, monkeypatch, v1, v2):
    w, ds = world_ds
    j = Journal()
    reg = StrategyRegistry(j)
    sp = ds.split()
    a = {sp["train"][0]: 0, sp["validation"][0]: 1, sp["test"][0]: 2}
    monkeypatch.setattr(R.bt, "evaluate", _fake_eval({sp[k][0]: v for k, v in zip(("train", "validation", "test"), v1)},
                                                     {sp[k][0]: v for k, v in zip(("train", "validation", "test"), v2)}))
    return ds, j, reg


def test_research_promotes_only_when_validation_and_test_both_improve(world_ds, monkeypatch):
    ds, j, reg = _setup(world_ds, monkeypatch, (0.0, 0.0, 0.0), (0.3, 0.3, 0.3))
    rep = R.Researcher(j, reg).cycle(ds, "vote")
    assert rep["outcome"] == "PROMOTED" and reg.current("vote")["version"] == 2
    assert reg.current("vote")["params"]["filter_long"]
    assert sum(h["status"] == "accepted" for h in rep["hypotheses"]) == 1             # one change at a time


def test_research_rejects_validation_winner_that_fails_on_unseen_test(world_ds, monkeypatch):
    ds, j, reg = _setup(world_ds, monkeypatch, (0.0, 0.0, 0.1), (0.3, 0.3, -0.2))
    rep = R.Researcher(j, reg).cycle(ds, "vote")
    assert rep["outcome"] == "NO_CHANGE" and reg.current("vote")["version"] == 1
    assert any("untouched test" in h["why"] for h in rep["hypotheses"])


def test_research_rejects_gain_inside_multiple_testing_margin(world_ds, monkeypatch):
    ds, j, reg = _setup(world_ds, monkeypatch, (0.0, 0.0, 0.0), (0.0, 0.04, 0.5))
    rep = R.Researcher(j, reg).cycle(ds, "vote")
    assert rep["outcome"] == "NO_CHANGE"


def test_research_rejects_thin_evidence(world_ds, monkeypatch):
    ds, j, reg = _setup(world_ds, monkeypatch, (0.0, 0.0, 0.0), (0.5, 0.5, 0.5))
    monkeypatch.setattr(R.bt, "evaluate", _fake_eval({0: 0}, {}, trades=5)) if False else None
    w, d = world_ds
    sp = d.split()
    monkeypatch.setattr(R.bt, "evaluate", _fake_eval({sp[k][0]: 0.0 for k in sp}, {sp[k][0]: 0.5 for k in sp}, trades=5))
    rep = R.Researcher(j, reg, min_val_trades=20).cycle(d, "vote")
    assert rep["outcome"] == "NO_CHANGE" and "not enough evidence" in rep["hypotheses"][0]["why"]


def test_research_on_random_world_does_not_invent_edge(world_ds):
    """Real backtests on a random-walk world: whatever happens, a promotion must have passed every gate."""
    w, ds = world_ds
    j = Journal(); reg = StrategyRegistry(j)
    rep = R.Researcher(j, reg).cycle(ds, "vote")
    if rep["outcome"] == "PROMOTED":
        acc = [h for h in rep["hypotheses"] if h["status"] == "accepted"][0]
        assert acc["validation_gain_R"] > rep["required_margin_R"] and acc["test"]["v2"]["expectancy_R"] >= acc["test"]["v1"]["expectancy_R"]
    else:
        assert reg.current("vote")["version"] == 1


def test_heatmap_and_weakness_detection(world_ds):
    w, ds = world_ds
    cur = StrategyRegistry(Journal()).current("vote")
    hm = E.sensitivity_heatmap(ds, "vote", cur["params"], ds.split()["test"], stops=(1.0, 2.0), rrs=(1.5, 2.0))
    assert np.array(hm["expectancy_R"]).shape == (2, 2) and "verdict" in hm
    rng = np.random.default_rng(1)
    def tr(reg, r):
        return {"net_pnl": r, "gross_pnl": r, "costs": 0, "entry_price": 100, "qty": 1, "side": "LONG", "exit_reason": "STOP_LOSS",
                "initial_stop": 99.0, "meta": {"regime": reg, "stop_atr": 1}, "opened_at": 0, "closed_at": 1, "bars_held": 3, "id": "x"}
    good = [tr("trend", float(x)) for x in rng.normal(0.2, 0.8, 80)]
    bad = [tr("crash", float(x)) for x in rng.normal(-0.9, 0.8, 40)]
    flagged = E.detect_weaknesses(good + bad)
    assert any(f["dimension"] == "regime" and f["value"] == "crash" for f in flagged)
    same = [tr("trend" if i % 2 else "crash", float(x)) for i, x in enumerate(rng.normal(0.0, 0.8, 120))]
    assert not [f for f in E.detect_weaknesses(same) if f["dimension"] == "regime"]


def test_brain_investigates_losses_and_improves_without_incidents(uni):
    w = World(uni, seed=5)
    a = AutoTrader(w, Screener(w), amount=50000, orchestrator=Eager())
    b = Brain(a, dataset_symbols=18, dataset_days=24)
    assert a.strategy_label == "vote@v1"
    for _ in range(3):
        b.run_day()
        assert not check_invariants(a.broker, a.plan.amount)
    d = b.status()["dashboard"]
    assert d["totals"]["losses"] > 0 and d["mistakes"]["count"] == d["totals"]["losses"]       # every loss was investigated
    assert any(i["report"] for i in d["improvements"])                                          # an improvement cycle ran and was recorded
    assert not [i for i in a.inc.items if i["severity"] in ("error", "critical")], a.inc.items
    assert a.strategy_label == b.reg.current("vote")["label"]


def test_short_sale_proceeds_do_not_create_extra_buying_power(uni):
    w = World(uni, seed=5)
    a = AutoTrader(w, Screener(w), amount=50000, orchestrator=Eager())
    for _ in range(4):
        while w.step():
            a.on_bar()
            assert sum(p.qty * p.avg_price for p in a.broker.positions.values()) <= 50000 * 1.02
        a.finish_day()
    assert not [i for i in a.inc.items if i["kind"] == "kill_switch"]


def test_accounting_mismatch_is_flagged_as_script_issue_and_halts(uni):
    w = World(uni, seed=5)
    a = AutoTrader(w, Screener(w), amount=10000, orchestrator=Eager())
    b = Brain(a)
    bad = {"id": "t1", "symbol": "X", "side": "LONG", "net_pnl": -50.0, "gross_pnl": 10.0, "costs": 5.0, "entry_price": 100.0, "exit_price": 99.0,
           "qty": 10, "exit_reason": "STOP_LOSS", "stop_loss": 98.0, "target": 104.0, "bars_held": 3, "opened_at": 0, "closed_at": 100, "meta": {}}
    b.on_trade(bad)
    assert a.broker.halted and any(i["kind"] == "logic_error" and i["patch_proposal"] for i in a.inc.items)


def test_live_degradation_triggers_rollback(uni):
    w = World(uni, seed=5)
    a = AutoTrader(w, Screener(w), amount=50000, orchestrator=Eager())
    b = Brain(a)
    b.reg.promote("vote", {**b.reg.current("vote")["params"], "min_vote": 5}, {"test": {"expectancy_R": 3.0}}, "planted over-promise")
    b.sync()
    assert a.strategy_label == "vote@v2"
    for _ in range(5):
        a.run_day()
        if a.all_trades() and len(a.all_trades()) >= 25:
            break
    mon = __import__("engine.learning", fromlist=["x"]).monitor_live(b.reg, a.all_trades(), "vote")
    assert mon["action"] == "rolled_back" and b.reg.current("vote")["version"] == 1
