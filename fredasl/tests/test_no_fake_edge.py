"""The most important test in the project: on a FAIR (random-walk) market no strategy may look profitable.
If this ever fails, the data generator or the backtester is leaking the future and every 'result' is fiction."""
import numpy as np
import pytest
from engine import backtest as bt, strategies as st
from engine.learning import _m
from fredasl import research as R
from fredasl.simworld import World
from fredasl.universe import load_universe


@pytest.fixture(scope="module")
def uni():
    return load_universe()


def lag1_autocorr(w, ix, days=5):
    a, b = [], []
    for i in ix:
        for di in range(w.D - days, w.D):
            r = np.diff(np.log(w.bridge_day(i, di).c.values))
            a += list(r[1:]); b += list(r[:-1])
    return np.corrcoef(a, b)[0, 1]


def test_research_bars_have_no_intraday_autocorrelation(uni):
    w = World(uni, seed=4)
    ix = [int(i) for i in np.flatnonzero((w.turnover >= 1) & (w.price0 >= 20))[:60]]
    assert abs(lag1_autocorr(w, ix)) < 0.03


def test_live_bars_have_no_intraday_autocorrelation(uni):
    w = World(uni, seed=4)
    while w.step():
        pass
    ix = np.flatnonzero((w.turnover >= 1) & (w.price0 >= 20))[:200]
    r = np.diff(np.log(w.bc[ix]), axis=1)
    assert abs(np.corrcoef(r[:, 1:].ravel(), r[:, :-1].ravel())[0, 1]) < 0.03


def test_bridge_days_match_daily_candles(uni):
    w = World(uni, seed=4)
    for i in range(0, 600, 60):
        for di in (w.D - 1, w.D - 7):
            df = w.bridge_day(i, di)
            assert df.o.iloc[0] == pytest.approx(w.O[i, di], rel=1e-4) and df.c.iloc[-1] == pytest.approx(w.C[i, di], rel=1e-4)
            assert df.h.max() == pytest.approx(w.H[i, di], rel=1e-3) and df.l.min() == pytest.approx(w.L[i, di], rel=1e-3)
            assert (df.h >= df[["o", "c"]].max(axis=1) - 1e-9).all() and (df.l <= df[["o", "c"]].min(axis=1) + 1e-9).all()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_no_builtin_strategy_profits_on_a_fair_market(uni, seed):
    w = World(uni, seed=seed)
    ds = R.build_dataset(w, 36, 30)
    for name in ("vote", "ema_cross", "breakout", "rsi_reversion", "supertrend"):
        m = _m(bt.evaluate(ds, name, st.DEFAULTS[name], (0, 30)))
        if m["trades"] >= 60:
            assert m["expectancy_R"] < 0.05, f"{name} shows +{m['expectancy_R']:.2f}R on random data: the data or the backtester is leaking the future"
