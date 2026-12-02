import numpy as np
import pytest
from fredasl import universe as U, simworld as W


@pytest.fixture(scope="module")
def uni():
    return U.load_universe()


def small(uni, n=600):
    # keep every tier represented
    return uni[:n // 2] + [x for x in uni if x["curated"]][:n // 2]


def test_universe_size_and_integrity(uni):
    assert 2500 < len(uni) < 2800 and len(U.other_scrips()) > 10000
    assert not any(x['name'].upper() == x['symbol'] for x in uni)
    syms = [x["symbol"] for x in uni]
    assert len(set(syms)) == len(syms)
    assert {x["tier"] for x in uni} == set(U.TIERS)
    for x in uni[:3000]:
        assert x["price0"] > 0 and x["mcap_cr"] > 0 and x["data_source"] == "SIMULATED"
        if x["pe"] is not None and x["price0"] > 50:
            assert abs(x["eps"] * x["pe"] - x["price0"]) / x["price0"] < 0.02
    assert all(x["price0"] < 10 for x in uni if x["tier"] == "penny")
    assert not any(x["sector_verified"] for x in uni if x["sector"] == "Unclassified")


def test_universe_is_deterministic():
    a, b = U.load_universe(), U.load_universe()
    assert a[100] == b[100] and a[-1] == b[-1]


def test_history_ohlc_invariants(uni):
    w = W.World(small(uni), seed=3)
    assert np.all(w.H >= np.maximum(w.O, w.C) - 1e-3) and np.all(w.L <= np.minimum(w.O, w.C) + 1e-3)
    assert np.all(w.C > 0) and np.all(w.V >= 0) and np.isfinite(w.C).all()
    assert np.allclose(w.C[:, -1], w.price0, rtol=1e-4)                      # anchored


def test_same_seed_same_world_and_different_seed_differs(uni):
    a, b, c = W.World(small(uni, 100), seed=5), W.World(small(uni, 100), seed=5), W.World(small(uni, 100), seed=6)
    for _ in range(10):
        a.step(); b.step()
    assert np.array_equal(a.last, b.last) and np.array_equal(a.C, b.C)
    assert not np.array_equal(a.C, c.C)


def test_session_bars_respect_circuit_and_ohlc(uni):
    w = W.World(small(uni), seed=2)
    while w.step():
        pass
    assert w.b == W.BARS and not w.step()
    assert np.all(w.bc <= w.hi_band[:, None] * 1.0001) and np.all(w.bc >= w.lo_band[:, None] * 0.9999)
    assert np.all(w.bh >= np.maximum(w.bo, w.bc) - 1e-3) and np.all(w.bl <= np.minimum(w.bo, w.bc) + 1e-3)
    assert np.all(w.vol_cum > 0)


def test_no_future_data_before_reveal(uni):
    w = W.World(small(uni, 100), seed=4)
    for _ in range(10):
        w.step()
    assert np.all(w.bc[:, 10:] == 0) and len(w.today_df(0)) == 10
    assert len(w.frame_5m(0)) == 5 * W.BARS + 10


def test_end_day_rolls_history(uni):
    w = W.World(small(uni, 100), seed=4)
    for _ in range(30):
        w.step()
    close_before, d0 = w.last.copy(), w.today
    w.end_day()
    assert w.dates[-1] == d0 and w.today > d0 and w.today.weekday() < 5 and w.b == 0
    assert w.C.shape[1] == w.D and len(w.dates) == w.D
    assert np.allclose(w.pc, w.C[:, -1])
    assert w.C[:, -1].min() > 0


def test_bridge_matches_daily_bar(uni):
    w = W.World(small(uni, 100), seed=1)
    for i in (0, 5, 50):
        for di in (w.D - 1, w.D - 3):
            d = w.bridge_day(i, di)
            assert d["o"].iloc[0] == pytest.approx(w.O[i, di], rel=1e-4) and d["c"].iloc[-1] == pytest.approx(w.C[i, di], rel=1e-4)
            assert d["h"].max() <= w.H[i, di] * 1.0001 and d["l"].min() >= w.L[i, di] * 0.9999
            assert d["v"].sum() == pytest.approx(w.V[i, di], rel=0.4)
            assert (d["h"] >= d[["o", "c"]].max(axis=1) - 1e-6).all() and (d["l"] <= d[["o", "c"]].min(axis=1) + 1e-6).all()


def test_no_edge_by_default_and_edge_creates_autocorrelation(uni):
    def intraday_ac(edge):
        w = W.World(small(uni, 400), seed=8, edge=edge)
        while w.step():
            pass
        r = np.diff(np.log(w.bc[:, 1:]), axis=1)
        return float(np.mean([np.corrcoef(x[:-1], x[1:])[0, 1] for x in r]))
    base, e = intraday_ac(0.0), intraday_ac(3.0)
    assert abs(base) < 0.05 and e > base + 0.15
