import pytest
from fredasl.universe import load_universe
from fredasl.simworld import World
from fredasl.screener import Screener
from fredasl.autotrader import AutoTrader
from fredasl.selfheal import check_invariants


from helpers import Eager


@pytest.fixture(scope="module")
def uni():
    return load_universe()


def make(uni, amount, seed=5, eager=True, edge=0.0):
    w = World(uni, seed=seed, edge=edge)
    return AutoTrader(w, Screener(w), amount=amount, orchestrator=Eager() if eager else None)


def run_days(a, n):
    for _ in range(n):
        while a.w.step():
            a.on_bar()
            bad = check_invariants(a.broker, a.plan.amount)
            assert not bad, bad
        a.finish_day()


@pytest.mark.parametrize("amount", [500, 1000, 10000, 100000])
def test_budget_never_exceeded_and_cash_never_negative(uni, amount):
    a = make(uni, amount)
    peak = 0.0
    for _ in range(3):
        while a.w.step():
            a.on_bar()
            gross = sum(p.qty * p.avg_price for p in a.broker.positions.values())
            peak = max(peak, gross)
            assert a.broker.cash >= -0.5
            assert gross <= amount * 1.02
        a.finish_day()
    assert not a.broker.positions
    assert peak <= amount * 1.02


def test_trades_happen_and_accounting_balances(uni):
    a = make(uni, 10000)
    run_days(a, 3)
    tr = a.all_trades()
    assert len(tr) > 0
    for t in tr:
        assert t["net_pnl"] == pytest.approx(t["gross_pnl"] - t["costs"], abs=0.02)
    eq = a.broker.equity()
    assert eq == pytest.approx(a.plan.amount + sum(t["net_pnl"] for t in a.broker.trades), abs=0.5)


def test_every_trade_has_stop_and_is_squared_off_by_close(uni):
    a = make(uni, 10000)
    run_days(a, 2)
    for o in a.broker.orders:
        if o.status == "FILLED" and not o.meta.get("exit"):
            assert o.stop_loss is not None
    assert not a.broker.positions


def test_invalid_budgets_rejected(uni):
    a = make(uni, 10000)
    for bad in (0, -5, 499, float("nan"), 2e8):
        with pytest.raises(ValueError):
            a.set_budget(bad)
    assert a.plan.amount == 10000


def test_budget_change_is_deferred_while_positions_open(uni):
    a = make(uni, 10000)
    while a.w.step():
        a.on_bar()
        if a.broker.positions:
            break
    assert a.broker.positions, "scenario needs an open position"
    r = a.set_budget(2000)
    assert r["applied"] is False and a.plan.amount == 10000
    a.finish_day()
    assert a.plan.amount == 2000 and a.pending_budget is None and not a.broker.positions


def test_budget_change_when_flat_is_immediate_and_keeps_history(uni):
    a = make(uni, 10000)
    run_days(a, 1)
    n = len(a.all_trades())
    r = a.set_budget(1000)
    assert r["applied"] and a.plan.amount == 1000 and a.broker.cash == 1000
    assert len(a.all_trades()) == n


def test_stats_cover_trades_from_earlier_budgets(uni):
    a = make(uni, 10000)
    run_days(a, 3)
    before = a.portfolio()
    assert before["summary"]["total_trades"] > 0
    assert a.set_budget(1000)["applied"]
    after = a.portfolio()
    for k in ("total_trades", "wins", "win_rate", "net_pnl", "total_costs"):
        assert after["summary"][k] == before["summary"][k], k
    assert after["total_pnl"] == pytest.approx(before["total_pnl"], abs=0.02)
    assert after["pnl"] == 0 and after["equity"] == 1000 and after["summary"]["equity"] == 1000


def test_budget_is_split_equally_across_companies(uni):
    a = make(uni, 3000)
    assert a.plan.max_positions == 3
    peak = 0
    for _ in range(2):
        while a.w.step():
            a.on_bar()
            peak = max(peak, len(a.broker.positions))
            for p in a.broker.positions.values():
                assert p.qty * p.avg_price <= 1000 * 1.02
        a.finish_day()
    assert peak >= 2


def test_budget_cannot_exceed_paper_account(uni):
    a = make(uni, 3000)
    assert a.account_balance() == 50000
    with pytest.raises(ValueError):
        a.set_budget(50001)
    assert a.plan.amount == 3000


def test_account_and_today_profit_add_up_across_budget_changes(uni):
    a = make(uni, 10000)
    while not a.all_trades():
        assert a.w.step()
        a.on_bar()
    a.finish_day()
    day_one = a.day_log[-1]["day_pnl"]
    assert day_one == pytest.approx(sum(t["net_pnl"] for t in a.all_trades()), abs=0.02)
    assert a.today_pnl() == pytest.approx(0.0, abs=0.02)
    assert a.account_balance() == pytest.approx(50000 + day_one, abs=0.02)
    assert a.portfolio()["equity"] == pytest.approx(10000 + day_one, abs=0.5)      # cash carries per-trade rounding
    assert a.set_budget(4000)["applied"]
    assert a.account_balance() == pytest.approx(50000 + day_one, abs=0.02) and a.portfolio()["equity"] == 4000


def test_tiny_budget_only_buys_affordable_stocks(uni):
    a = make(uni, 500)
    run_days(a, 2)
    for t in a.all_trades():
        assert t["qty"] * t["entry_price"] <= 500 * 1.02


def test_failing_stage_is_contained_diagnosed_and_quarantined(uni):
    a = make(uni, 10000)
    a.orch.analyze = lambda *x, **k: 1 / 0
    run_days(a, 1)                                   # must not raise
    kinds = [i["kind"] for i in a.inc.items]
    assert "exception" in kinds and "quarantine" in kinds
    d = [i for i in a.inc.items if i["kind"] == "exception"][0]["diagnosis"]
    assert d["type"] == "ZeroDivisionError" and d["remedy"]
    assert "analyze" in a.guard.quarantined


def test_invariant_violation_halts_trading(uni):
    a = make(uni, 10000)
    a.broker.cash = -100.0
    a.w.step(); a.on_bar()
    assert a.broker.halted and any(i["kind"] == "kill_switch" for i in a.inc.items)


def test_real_committee_runs_without_incident(uni):
    a = make(uni, 10000, eager=False)
    run_days(a, 1)
    assert not [i for i in a.inc.items if i["severity"] in ("error", "critical")]


def test_deterministic_given_seed(uni):
    r = []
    for _ in range(2):
        a = make(uni, 10000, seed=9)
        run_days(a, 2)
        r.append([(t["symbol"], round(t["net_pnl"], 2)) for t in a.all_trades()])
    assert r[0] == r[1]
