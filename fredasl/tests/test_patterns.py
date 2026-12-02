import numpy as np
import pytest
from fredasl import patterns as P


def trend(n=8, start=100.0, step=-1.0):
    out, p = [], start
    for _ in range(n):
        o, c = p, p + step
        out.append((o, max(o, c) + .2, min(o, c) - .2, c))
        p = c
    return out


def run(prefix, *candles):
    bars = prefix + list(candles)
    a = np.array(bars, float)
    return P.candle_patterns(a[None, :, 0], a[None, :, 1], a[None, :, 2], a[None, :, 3])


def last(res, name):
    return bool(res[name][0, -1])


DOWN, UP = trend(8, 100, -1), trend(8, 100, 1)          # DOWN ends at 92, UP ends at 108


def test_hammer_only_after_downtrend():
    ham = (92, 92.6, 89.0, 92.5)          # tiny body on top, long lower shadow
    assert last(run(DOWN, ham), "Hammer") and not last(run(DOWN, ham), "Hanging Man")
    ham_up = (108, 108.1, 105.0, 108.4)
    assert last(run(UP, (108, 108.9, 105, 108.8)), "Hanging Man")
    assert not last(run(UP, ham_up), "Hammer")


def test_shooting_star_and_inverted_hammer():
    assert last(run(UP, (108, 111.5, 107.9, 108.3)), "Shooting Star")
    assert last(run(DOWN, (92, 95.5, 91.9, 92.3)), "Inverted Hammer")
    assert not last(run(UP, (108, 111.5, 107.9, 108.3)), "Inverted Hammer")


def test_doji_family():
    assert last(run(DOWN, (92, 92.0, 89.0, 92.05)), "Dragonfly Doji")
    assert last(run(UP, (108, 111.0, 108.0, 108.05)), "Gravestone Doji")
    assert last(run(DOWN, (92, 93, 91, 92.1)), "Doji")
    assert not last(run(DOWN, (92, 94, 91, 93.5)), "Doji")


def test_marubozu_and_spinning_top():
    assert last(run(DOWN, (92, 96.05, 91.95, 96)), "Bullish Marubozu")
    assert last(run(UP, (108, 108.05, 103.95, 104)), "Bearish Marubozu")
    assert last(run(DOWN, (92, 94, 90, 92.8)), "Spinning Top")


def test_engulfing():
    assert last(run(DOWN, (93, 93.2, 91.8, 92), (91.8, 94.5, 91.5, 94.2)), "Bullish Engulfing")
    assert last(run(UP, (107, 108.2, 106.9, 108), (108.2, 108.4, 105.5, 105.8)), "Bearish Engulfing")
    # not engulfing when the body is smaller
    assert not last(run(DOWN, (95, 95.2, 91.8, 92), (92.5, 94.0, 92.4, 93.8)), "Bullish Engulfing")
    # wrong trend
    assert not last(run(UP, (108.5, 108.7, 107.4, 107.6), (107.5, 110, 107.3, 109.8)), "Bullish Engulfing")


def test_harami():
    assert last(run(DOWN, (96, 96.2, 91.8, 92), (93, 94.2, 92.8, 94)), "Bullish Harami")
    assert last(run(UP, (104, 108.2, 103.8, 108), (107, 107.3, 105.8, 106)), "Bearish Harami")
    assert not last(run(DOWN, (96, 96.2, 91.8, 92), (91.5, 97.0, 91.3, 96.8)), "Bullish Harami")


def test_piercing_and_dark_cloud():
    assert last(run(DOWN, (96, 96.2, 91.8, 92), (91.5, 94.6, 91.4, 94.4)), "Piercing Line")
    assert last(run(UP, (104, 108.2, 103.8, 108), (108.6, 108.8, 105.2, 105.5)), "Dark Cloud Cover")
    assert not last(run(DOWN, (96, 96.2, 91.8, 92), (91.5, 93.0, 91.4, 92.9)), "Piercing Line")        # below midpoint


def test_tweezers():
    assert last(run(DOWN, (93, 93.2, 90.0, 90.5), (90.6, 92.5, 90.0, 92.3)), "Tweezer Bottom")
    assert last(run(UP, (107, 110.0, 106.9, 109.5), (109.4, 110.0, 107.0, 107.2)), "Tweezer Top")
    assert not last(run(DOWN, (93, 93.2, 90.0, 90.5), (90.6, 92.5, 89.0, 92.3)), "Tweezer Bottom")


def test_stars():
    assert last(run(DOWN, (96, 96.2, 91.8, 92), (91.0, 91.6, 90.4, 91.2), (91.5, 95.6, 91.4, 95.4)), "Morning Star")
    assert last(run(UP, (104, 108.2, 103.8, 108), (108.9, 109.5, 108.5, 109.1), (108.5, 108.6, 104.2, 104.5)), "Evening Star")
    assert not last(run(DOWN, (96, 96.2, 91.8, 92), (91.0, 91.6, 90.4, 91.2), (91.5, 93.0, 91.4, 92.8)), "Morning Star")   # no close above midpoint


def test_soldiers_and_crows():
    assert last(run(DOWN, (92, 94.1, 91.9, 94), (93.2, 96.1, 93.0, 96), (95.2, 98.1, 95.0, 98)), "Three White Soldiers")
    assert last(run(UP, (108, 108.1, 105.9, 106), (106.8, 107.0, 103.9, 104), (104.8, 105.0, 101.9, 102)), "Three Black Crows")
    assert not last(run(DOWN, (92, 94.1, 91.9, 94), (93.2, 96.1, 93.0, 96), (97.5, 98.1, 97.4, 98)), "Three White Soldiers")  # opens outside body


def test_three_inside_and_kickers():
    assert last(run(DOWN, (96, 96.2, 91.8, 92), (93, 94.2, 92.8, 94), (94.2, 97.2, 94.0, 97)), "Three Inside Up")
    assert last(run(UP, (104, 108.2, 103.8, 108), (107, 107.3, 105.8, 106), (105.8, 106.0, 102.8, 103)), "Three Inside Down")
    assert last(run(DOWN, (95, 95.1, 91.9, 92), (96, 99.1, 95.9, 99)), "Bullish Kicker")
    assert last(run(UP, (105, 108.1, 104.9, 108), (104, 104.1, 100.9, 101)), "Bearish Kicker")


def test_no_pattern_in_flat_noise_is_rare_and_no_lookahead():
    rng = np.random.default_rng(0)
    c = 100 + np.cumsum(rng.normal(0, 1, (1, 300)), axis=1)
    o = np.concatenate([c[:, :1], c[:, :-1]], axis=1)
    h, l = np.maximum(o, c) + rng.uniform(0, .5, c.shape), np.minimum(o, c) - rng.uniform(0, .5, c.shape)
    full = P.candle_patterns(o, h, l, c)
    # truncating the future must not change any past detection
    cut = P.candle_patterns(o[:, :200], h[:, :200], l[:, :200], c[:, :200])
    for k in full:
        assert np.array_equal(full[k][:, :200], cut[k]), k
    assert sum(v.sum() for v in full.values()) > 0


def test_vectorised_equals_single_series():
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 1, (20, 120)), axis=1)
    o = np.concatenate([c[:, :1], c[:, :-1]], axis=1)
    h, l = np.maximum(o, c) + rng.uniform(0, .6, c.shape), np.minimum(o, c) - rng.uniform(0, .6, c.shape)
    allp = P.candle_patterns(o, h, l, c)
    for i in (0, 7, 19):
        one = P.candle_patterns(o[i:i + 1], h[i:i + 1], l[i:i + 1], c[i:i + 1])
        for k in allp:
            assert np.array_equal(allp[k][i], one[k][0]), k


# ------------------------------------------------------------------ levels / chart patterns
def synth(points, n_between=8):
    """piecewise-linear close path through `points` with small wicks."""
    c = []
    for a, b in zip(points[:-1], points[1:]):
        c += list(np.linspace(a, b, n_between, endpoint=False))
    c.append(points[-1])
    c = np.array(c)
    o = np.concatenate([[c[0]], c[:-1]])
    return o, np.maximum(o, c) + .2, np.minimum(o, c) - .2, c


def test_swings_confirmed_late():
    o, h, l, c = synth([100, 110, 100, 110, 100])
    hi, lo = P.swings(h, l, 3)
    assert len(hi) == 2 and len(lo) >= 1
    hi_cut, _ = P.swings(h[:hi[-1] + 3], l[:hi[-1] + 3], 3)       # last pivot not yet confirmed 2 bars after it
    assert hi[-1] not in hi_cut


def test_sr_levels_find_touches():
    o, h, l, c = synth([100, 110, 102, 110, 101, 110.1, 104])
    lv = P.sr_levels(h, l, c)
    res = [z for z in lv if z["type"] == "resistance"]
    assert res and max(res, key=lambda z: z["touches"])["touches"] >= 3 and abs(max(res, key=lambda z: z["touches"])["price"] - 110.3) < 1
    s, r = P.nearest_levels(lv, float(c[-1]))
    assert s["price"] < c[-1] < r["price"]


def test_fibonacci_levels():
    o, h, l, c = synth([110, 100, 120, 111, 113])
    fb = P.fibonacci(h, l)
    assert fb["direction"] == "up"
    lo, hi = fb["swing_from"], fb["swing_to"]
    assert fb["retracements"]["0.5"] == pytest.approx((lo + hi) / 2, abs=0.01)
    assert fb["retracements"]["0.618"] == pytest.approx(hi - (hi - lo) * .618, abs=0.01)


def test_pivots_formulas():
    pv = P.pivots_classic(110, 100, 105)
    assert pv["P"] == pytest.approx(105) and pv["R1"] == pytest.approx(110) and pv["S1"] == pytest.approx(100)
    cm = P.pivots_camarilla(110, 100, 105)
    assert cm["R3"] == pytest.approx(105 + 10 * 1.1 / 4)


def test_double_top_and_bottom():
    o, h, l, c = synth([100, 120, 108, 120.5, 104])
    names = {x["pattern"]: x for x in P.chart_patterns(o, h, l, c)}
    assert "Double Top" in names and names["Double Top"]["confirmed"]
    o, h, l, c = synth([120, 100, 112, 100.4, 116])
    names = {x["pattern"]: x for x in P.chart_patterns(o, h, l, c)}
    assert "Double Bottom" in names and names["Double Bottom"]["confirmed"]


def test_double_top_not_confirmed_until_break():
    o, h, l, c = synth([100, 120, 108, 120.5, 113])
    d = {x["pattern"]: x for x in P.chart_patterns(o, h, l, c)}
    assert "Double Top" in d and not d["Double Top"]["confirmed"]


def test_head_and_shoulders():
    o, h, l, c = synth([100, 112, 104, 120, 104, 112, 100])
    d = {x["pattern"]: x for x in P.chart_patterns(o, h, l, c)}
    assert "Head & Shoulders" in d and d["Head & Shoulders"]["confirmed"]
    o, h, l, c = synth([120, 108, 116, 100, 116, 108, 120])
    d = {x["pattern"]: x for x in P.chart_patterns(o, h, l, c)}
    assert "Inverse Head & Shoulders" in d


def test_triangles_and_breakout():
    o, h, l, c = synth([100, 110, 102, 110, 105, 110, 107.5, 110, 108.8])
    d = {x["pattern"] for x in P.chart_patterns(o, h, l, c)}
    assert "Ascending Triangle" in d
    rng = np.random.default_rng(0)
    c = 100 + rng.normal(0, .3, 60); o = np.concatenate([[c[0]], c[:-1]]); h, l = np.maximum(o, c) + .1, np.minimum(o, c) - .1
    c[-1] = c[:-1].max() + 2; h[-1] = c[-1] + .1
    v = np.ones(60) * 1000; v[-1] = 5000
    assert "Range Breakout" in {x["pattern"] for x in P.chart_patterns(o, h, l, c, v)}
    v[-1] = 1000
    assert "Range Breakout" not in {x["pattern"] for x in P.chart_patterns(o, h, l, c, v)}      # needs volume


def test_chart_patterns_ignore_unconfirmed_pivot():
    """A swing high only 2 bars old must not be used (it needs k=3 bars to confirm)."""
    o, h, l, c = synth([100, 120, 108, 120.4, 118.5], n_between=8)
    n = len(c)
    for cut in range(n - 3, n):
        hi, _ = P.swings(h[:cut], l[:cut], 3)
        assert all(i <= cut - 1 - 3 for i in hi)
