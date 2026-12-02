from datetime import datetime

import numpy as np
import pandas as pd

from engine import indicators as ind
from engine.market import IST, SimFeed, market_status

CAL = {"holidays": ["2026-11-10"], "special_sessions": []}


def at(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=IST)


def test_open_during_regular_hours():
    s = market_status(at(2026, 11, 9, 10, 0), CAL)   # Monday
    assert s["state"] == "OPEN" and s["is_live"]


def test_session_boundaries():
    assert market_status(at(2026, 11, 9, 9, 5), CAL)["state"] == "PRE_OPEN"
    assert market_status(at(2026, 11, 9, 9, 15), CAL)["state"] == "OPEN"
    assert market_status(at(2026, 11, 9, 15, 29), CAL)["state"] == "OPEN"
    assert market_status(at(2026, 11, 9, 15, 30), CAL)["state"] == "POST_CLOSE"
    assert market_status(at(2026, 11, 9, 16, 30), CAL)["state"] == "CLOSED"


def test_weekend_closed_and_next_open_skips_holiday():
    s = market_status(at(2026, 11, 7, 23, 0), CAL)   # Saturday night
    assert s["state"] == "CLOSED" and s["reason"] == "Weekend" and not s["is_live"]
    assert s["next_open"].startswith("2026-11-09T09:15")
    s2 = market_status(at(2026, 11, 9, 20, 0), CAL)  # Monday evening, Tuesday is a holiday
    assert s2["next_open"].startswith("2026-11-11T09:15")


def test_holiday_closed():
    s = market_status(at(2026, 11, 10, 11, 0), CAL)
    assert s["state"] == "CLOSED" and s["reason"] == "Exchange holiday"


def test_special_session_open_on_holiday():
    cal = {"holidays": ["2026-11-10"],
           "special_sessions": [{"date": "2026-11-10", "start": "18:00", "end": "19:00"}]}
    assert market_status(at(2026, 11, 10, 18, 30), cal)["is_live"]


def test_sim_feed_bars_are_valid_ohlc():
    f = SimFeed(seed=1, history=200)
    for _ in range(20):
        f.step()
    for bars in f.bars.values():
        for b in bars:
            assert b["l"] <= min(b["o"], b["c"]) and b["h"] >= max(b["o"], b["c"]) and b["v"] >= 0
    assert f.source == "SIMULATED"


def _df(n=200, seed=3):
    r = np.random.default_rng(seed)
    c = 100 + np.cumsum(r.normal(0, 1, n))
    return pd.DataFrame({"t": np.arange(n) * 60 + 1_700_000_000, "o": c, "h": c + 1, "l": c - 1, "c": c,
                         "v": r.integers(1000, 5000, n)})


def test_rsi_bounds_and_sma():
    df = _df()
    r = ind.rsi(df["c"]).dropna()
    assert ((r >= 0) & (r <= 100)).all()
    assert abs(ind.sma(df["c"], 5).iloc[-1] - df["c"].iloc[-5:].mean()) < 1e-9


def test_bollinger_ordering_and_supertrend_direction():
    df = _df()
    bb = ind.bollinger(df["c"]).dropna()
    assert (bb["upper"] >= bb["mid"]).all() and (bb["mid"] >= bb["lower"]).all()
    st = ind.supertrend(df)
    assert set(st["direction"].unique()) <= {1, -1}


def test_resample_preserves_totals():
    df = _df(300)
    r = ind.resample(df, 5)
    assert r["v"].sum() == df["v"].sum()
    assert r["h"].max() == df["h"].max() and r["l"].min() == df["l"].min()


def test_heikin_ashi_valid():
    ha = ind.heikin_ashi(_df())
    assert (ha["h"] >= ha[["o", "c"]].max(axis=1) - 1e-9).all()


def test_compute_all_json_safe_lengths():
    df = _df()
    out = ind.compute_all(df)
    assert all(len(v) == len(df) for v in out.values())
