import numpy as np
import pytest
from fredasl import universe as U, simworld as W, screener as S


@pytest.fixture(scope="module")
def uni():
    return U.load_universe()


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_no_pattern_is_called_significant_on_random_market(uni, seed):
    """The classic pitfall: stocks share a market factor, so naive t-stats find 'edge' in noise. Ours must not."""
    ps = S.measure_pattern_edge(W.World(uni, seed=seed, edge=0.0))
    assert [k for k, v in ps.items() if v["significant"]] == []


@pytest.mark.parametrize("seed", [1, 2])
def test_pattern_edge_detected_when_it_exists(uni, seed):
    ps = S.measure_pattern_edge(W.World(uni, seed=seed, edge=3.0))
    sig = {k for k, v in ps.items() if v["significant"]}
    assert {"Three White Soldiers", "Three Black Crows"} <= sig
    assert all(ps[k]["multiplier"] > 0.5 for k in ("Three White Soldiers",))


def test_unproven_patterns_get_small_weight(uni):
    w = W.World(uni, seed=1)
    sc = S.Screener(w, S.measure_pattern_edge(w))
    assert all(sc.pattern_weight(n) <= 0.1 * 0.7 for n in ("Hammer", "Bullish Engulfing"))


def test_scan_lists_and_filters(uni):
    w = W.World(uni, seed=2)
    for _ in range(25):
        w.step()
    sc = S.Screener(w)
    s = sc.scan()
    bulls, bears = sc.top(10, "bull"), sc.top(10, "bear")
    assert bulls and bears
    assert all(r["net_score"] > 0 and r["side"] == "BULL" and r["eligible"] for r in bulls)
    assert all(r["net_score"] < 0 and r["side"] == "BEAR" and r["eligible"] for r in bears)
    assert [r["net_score"] for r in bulls] == sorted([r["net_score"] for r in bulls], reverse=True)
    assert all(r["turnover_cr"] >= sc.min_turnover_cr and r["ltp"] >= sc.min_price and r["locked"] == 0 for r in bulls + bears)
    cheap = sc.top(10, "bull", max_price=100)
    assert cheap and all(r["ltp"] <= 100 for r in cheap)


def test_locked_and_illiquid_never_eligible(uni):
    w = W.World(uni, seed=2)
    for _ in range(40):
        w.step()
    sc = S.Screener(w)
    s = sc.scan()
    assert not s["ok"][w.locked != 0].any()
    assert not s["ok"][sc.d.turnover_cr < sc.min_turnover_cr].any()
    assert not s["ok"][w.last < sc.min_price].any()


def test_explain_sums_to_score(uni):
    w = W.World(uni, seed=3)
    for _ in range(30):
        w.step()
    sc = S.Screener(w)
    s = sc.scan()
    for i in (0, 10, 500, 2000):
        ex = sc.explain(i)
        assert sum(e["points"] for e in ex if e["points"] is not None) == pytest.approx(float(s["net"][i]), abs=0.02)


def test_bullish_setup_scores_positive_and_mirror_is_negative(uni):
    """Force one stock into a textbook bull setup and its mirror into a bear setup."""
    w = W.World(uni[:200], seed=4)
    i, j = 5, 6
    for k, sgn in ((i, 1), (j, -1)):
        base = float(w.C[k, -1])
        w.C[k, -60:] = base * (1 + sgn * np.linspace(-.12, 0, 60) * -1 * 1.0) if False else base * (1 - sgn * np.linspace(.12, 0, 60))
    for _ in range(30):
        w.step()
        w.last[i] = np.minimum(w.last[i] * 1.003, w.hi_band[i] * .99)
        w.last[j] = np.maximum(w.last[j] * .997, w.lo_band[j] * 1.01)
    sc = S.Screener(w)
    s = sc.scan()
    assert s["net"][i] > 0 > s["net"][j]


def test_scan_is_fast_for_whole_universe(uni):
    import time
    w = W.World(uni, seed=2)
    for _ in range(10):
        w.step()
    sc = S.Screener(w)
    sc.refresh_day()
    t = time.time()
    sc.scan()
    assert time.time() - t < 0.5
