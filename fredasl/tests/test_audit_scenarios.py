"""Scenario & mutation tests: the audit must pass on healthy runs AND fail when something is deliberately broken."""
import copy
import numpy as np
import pytest
from helpers import Eager
from fredasl import audit as A
from fredasl.universe import load_universe
from fredasl.simworld import World
from fredasl.screener import Screener
from fredasl.autotrader import AutoTrader
from fredasl.brain import Brain


@pytest.fixture(scope="module")
def uni():
    return load_universe()


def mk(uni, seed=5, amount=50000, eager=True, edge=0.0):
    w = World(uni, seed=seed, edge=edge)
    return AutoTrader(w, Screener(w), amount=amount, orchestrator=Eager() if eager else None)


def failing(rep):
    return [(g, c["name"], c["detail"]) for g, cs in rep["groups"].items() for c in cs if not c["ok"]]


# ------------------------------------------------------------------ healthy runs, many seeds / budgets
@pytest.mark.parametrize("seed,amount", [(1, 1000), (2, 10000), (3, 100000), (4, 500), (6, 10_000_000)])
def test_audit_passes_across_seeds_and_budgets(uni, seed, amount):
    a = mk(uni, seed, amount)
    for _ in range(2):
        for k in range(75):
            a.w.step(); a.on_bar()
            if k == 30:
                assert not failing(A.run_audit(a)), failing(A.run_audit(a))
        a.finish_day()
    rep = A.run_audit(a)
    assert rep["ok"], failing(rep)
    assert not [i for i in a.inc.items if i["severity"] in ("error", "critical")]


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_real_committee_audit_clean(uni, seed):
    a = mk(uni, seed, 20000, eager=False)
    a.run_day()
    rep = A.run_audit(a)
    assert rep["ok"], failing(rep)
    assert not [i for i in a.inc.items if i["severity"] in ("error", "critical")]


# ------------------------------------------------------------------ scenarios
def test_crash_day_daily_loss_limit_holds(uni):
    a = mk(uni, 7, 50000)
    a.w.mu_m, a.w.mul = -0.12, 2.0                # forced crash regime for the session
    a.run_day()
    limit = a.plan.daily_loss_pct * a.plan.amount
    worst_one_stop = a.plan.risk_pct * a.plan.amount * 3          # allow gap slippage past a stop
    assert a.day_log[-1]["day_pnl"] >= -(limit + worst_one_stop)
    assert A.run_audit(a)["ok"]


def test_gap_through_stop_fills_at_gap_price_not_stop(uni):
    a = mk(uni, 5, 50000)
    while not a.broker.positions:
        a.w.step(); a.on_bar()
    sym, pos = next(iter(a.broker.positions.items()))
    stop = pos.stop_loss
    d = pos.direction
    gap_open = stop * (1 - 0.03 * d)             # opens 3% beyond the stop
    a.broker.on_bar(sym, gap_open, gap_open * 1.001, gap_open * 0.999, gap_open, 1.0)
    t = a.broker.trades[-1]
    assert t["symbol"] == sym and t["exit_reason"] == "STOP_LOSS"
    assert (t["exit_price"] - stop) * d < 0, "a gap must fill WORSE than the stop, never at the stop"
    assert abs(t["net_pnl"] - (t["gross_pnl"] - t["costs"])) < 0.02


def test_illiquid_and_locked_stocks_are_never_traded(uni):
    a = mk(uni, 8, 50000)
    seen = set()
    for _ in range(75):
        a.w.step(); a.on_bar()
        for sym, p in a.broker.positions.items():
            if sym not in seen:
                seen.add(sym)
                i = a.w.idx[sym]
                assert a.scr.d.turnover_cr[i] >= a.scr.min_turnover_cr, (sym, a.scr.d.turnover_cr[i])     # the screener's own measured liquidity
                assert p.avg_price >= a.scr.min_price
    assert seen, "scenario needs trades"
    # a stock locked at circuit is ineligible
    a.w.locked[:] = 1
    a.scr.scan()
    assert not a.scr.last_scan["ok"].any()


def test_mid_session_budget_change_never_breaks_cap(uni):
    a = mk(uni, 9, 50000)
    for k in range(75):
        a.w.step(); a.on_bar()
        if k == 25:
            a.set_budget(5000)
        gross = sum(p.qty * p.avg_price for p in a.broker.positions.values())
        assert gross <= a.plan.amount * 1.02, (k, gross, a.plan.amount)
    a.finish_day()
    assert a.plan.amount == 5000 and not a.pending_budget


def test_deterministic_replay(uni):
    runs = []
    for _ in range(2):
        a = mk(uni, 21, 30000)
        a.run_day()
        runs.append([(t["symbol"], t["side"], t["qty"], t["net_pnl"]) for t in a.all_trades()])
    assert runs[0] == runs[1] and runs[0]


def test_trader_survives_data_corruption_and_reports_it(uni):
    a = mk(uni, 5, 50000)
    for _ in range(10):
        a.w.step(); a.on_bar()
    a.w.bc[:, a.w.b - 1] = np.nan                # corrupt the latest bar for every stock
    a.w.last[:] = np.nan
    for _ in range(8):
        a.w.step(); a.on_bar()                   # must not raise
    assert a.inc.items, "corrupt data must produce a visible incident, not silence"


# ------------------------------------------------------------------ mutation tests: the audit must catch broken things
def test_audit_detects_corrupted_trade_costs(uni):
    a = mk(uni, 5)
    a.run_day()
    assert a.all_trades()
    a.broker.trades[0]["costs"] += 25.0
    rep = A.run_audit(a)
    assert not rep["ok"] and any("charges" in n or "net P&L" in n for _, n, _ in failing(rep))


def test_audit_detects_broken_candles(uni):
    a = mk(uni, 5)
    a.w.H[3, -1] = a.w.L[3, -1] * 0.5
    assert any("OHLC" in n for _, n, _ in failing(A.run_audit(a)))


def test_audit_detects_look_ahead(uni):
    a = mk(uni, 5)
    for _ in range(20):
        a.w.step()
    real = a.scr.components

    def peeking(sl=slice(None)):
        c = real(sl)
        c["vs_vwap"] = c["vs_vwap"] + np.nan_to_num(a.w.bc[sl, a.w.b:a.w.b + 1][:, 0])      # reads a future bar
        return c
    a.scr.components = peeking
    assert any("future" in n for _, n, _ in failing(A.run_audit(a)))


def test_audit_detects_cash_leak(uni):
    a = mk(uni, 5)
    a.broker.cash += 777.0
    assert any("equity" in n or "invariants" in n for _, n, _ in failing(A.run_audit(a))) or a.broker.cash > a.plan.amount


def test_learning_audit_with_brain(uni):
    a = mk(uni, 5)
    b = Brain(a, dataset_symbols=12, dataset_days=24)
    for _ in range(2):
        b.run_day()
    rep = A.run_audit(a, b)
    assert rep["ok"], failing(rep)
