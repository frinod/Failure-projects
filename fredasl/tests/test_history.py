"""Auto-test of the post-market study on the full history of every company."""
import numpy as np
import pytest

from fredasl import history as H
from fredasl.screener import Screener
from fredasl.service import Service
from fredasl.simworld import World, BARS
from fredasl.universe import load_universe


@pytest.fixture(scope="module")
def uni():
    return load_universe()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fair_market_stays_near_coin_flip_and_changes_nothing(uni, seed):
    r = H.study(World(uni, seed=seed, edge=0.0))
    assert r["outcome"] == "NO_CHANGE" and r["weights"] == {}
    assert r["companies"] == len(uni) and r["baseline"]["calls"] > 10000
    assert 0.48 < r["baseline"]["accuracy"] < 0.52


@pytest.mark.parametrize("seed", [1, 2])
def test_real_edge_is_found_and_improves_unseen_accuracy(uni, seed):
    r = H.study(World(uni, seed=seed, edge=3.0))
    assert r["outcome"] == "ADOPTED" and r["weights"]
    assert r["candidate"]["accuracy"] >= r["baseline"]["accuracy"] + H.MIN_GAIN


def test_factors_never_use_future_days(uni):
    w = World(uni, seed=4)
    before = H.factor_matrices(w)
    k = w.D - 40
    for arr in (w.O, w.H, w.L, w.C, w.V):
        arr[:, k:] *= 1.5
    after = H.factor_matrices(w)
    for name in before:
        assert np.array_equal(np.nan_to_num(before[name][:, :k]), np.nan_to_num(after[name][:, :k])), name


def test_weights_never_flip_a_factor_and_unproven_factors_stay_at_one():
    w = H.proposed_weights({"good": (0.002, 8.0), "backwards": (-0.001, -5.0), "unproven": (0.009, 1.0)})
    assert w["backwards"] == 0.0 and w["unproven"] == 1.0 and w["good"] == 1.0


def test_screener_uses_adopted_weights(uni):
    w = World(uni, seed=4)
    w.step()
    s = Screener(w)
    plain = s.scan()["comp"]["daily_trend"].copy()
    s.factor_weights = {"daily_trend": 0.5}
    assert np.allclose(s.scan()["comp"]["daily_trend"], plain * 0.5)


def test_study_finishes_before_the_next_session_opens(uni):
    svc = Service(seed=4, autoplay=False, universe=uni, dataset_symbols=12)
    assert svc.state()["ai_ready"] is False
    svc.prepare()
    first_day = svc.state()["date"]
    assert svc.state()["ai_ready"] is True
    for _ in range(BARS):
        svc.tick()
    s = svc.state()
    assert s["day_no"] == 1 and s["date"] != first_day and s["session"] == "PRE-OPEN"
    assert s["ai_ready"] is True and svc.brain.last_study["next_session"] == s["date"]
    assert not svc.trader.inc.open()
