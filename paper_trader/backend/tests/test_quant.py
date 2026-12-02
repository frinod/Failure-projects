"""Tests for the quant engine: Monte Carlo (seeded) and risk math."""
from app.analysis.quant import montecarlo as mc
from app.analysis.quant import risk


def _closes_uptrend(n=200, start=100.0, step=0.3):
    return [round(start + i * step, 4) for i in range(n)]


def test_montecarlo_probabilities_sum_to_100():
    r = mc.simulate(_closes_uptrend(), symbol="T", horizon=20, paths=1000, seed=1)
    assert r.ok
    total = r.prob_up + r.prob_down + r.prob_flat
    assert abs(total - 100.0) < 0.001


def test_montecarlo_seed_is_deterministic():
    a = mc.simulate(_closes_uptrend(), horizon=20, paths=500, seed=42)
    b = mc.simulate(_closes_uptrend(), horizon=20, paths=500, seed=42)
    assert a.prob_up == b.prob_up and a.expected_return_pct == b.expected_return_pct


def test_montecarlo_uptrend_is_bullish():
    r = mc.simulate(_closes_uptrend(), horizon=30, paths=2000, seed=7)
    assert r.prob_up > r.prob_down  # positive drift -> more up paths


def test_montecarlo_insufficient_history():
    r = mc.simulate([1, 2, 3], horizon=10, paths=100)
    assert not r.ok and r.error == "insufficient_history"


def test_montecarlo_percentiles_ordered():
    r = mc.simulate(_closes_uptrend(), horizon=20, paths=1000, seed=3)
    assert r.p5_return_pct <= r.p95_return_pct


def test_reward_risk_ratio():
    assert risk.reward_risk_ratio(100, 115, 90) == 1.5
    assert risk.reward_risk_ratio(100, 115, 100) is None  # zero risk


def test_position_size():
    assert risk.position_size(100, 95, 10_000) == 2000   # 5 risk/share
    assert risk.position_size(100, 100, 10_000) is None  # zero risk/share


def test_max_drawdown():
    closes = [100, 120, 90, 110]   # peak 120 -> trough 90 = 25%
    assert risk.max_drawdown(closes) == 25.0


def test_assess_full():
    closes = _closes_uptrend()
    a = risk.assess(100, 115, 90, closes, risk_budget=5000)
    assert a.reward_risk == 1.5
    assert a.position_size == 500  # 10 risk/share -> 5000/10
    assert a.annualised_vol_pct is not None
    assert a.max_drawdown_pct is not None
