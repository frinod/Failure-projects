"""Rule-based strategies. Each strategy turns a bar DataFrame into entry signals
(+1 long / -1 short) evaluated at bar CLOSE; the backtester enters on the next
bar's open, so there is no look-ahead.

A "strategy version" is just (name, params). Self-improvement changes
parameters and filter switches, never source code.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from . import indicators as ind
from . import exprlang
from .data import BARS_PER_DAY

COMMON = {"atr_n": 14, "stop_atr": 1.5, "rr": 2.0, "trail_atr": 0.0, "max_hold": 48,
          "min_adx": 0.0, "min_rel_vol": 0.0, "htf_filter": False, "htf_n": 120,
          "skip_open": 3, "skip_close": 6, "allow_short": True,
          "filter_long": "", "filter_short": ""}   # optional safe-expression confirmation rules (see exprlang)

DEFAULTS = {
    "ema_cross": {**COMMON, "fast": 9, "slow": 21, "trend": 50},
    "rsi_reversion": {**COMMON, "rsi_n": 14, "rsi_lo": 30, "rsi_hi": 70, "trend": 100},
    "breakout": {**COMMON, "lookback": 20, "min_rel_vol": 1.3},
    "supertrend": {**COMMON, "st_n": 10, "st_mult": 3.0},
    "vote": {**COMMON, "min_vote": 4, "window": 6},
    "custom": {**COMMON, "entry_long": "crossover(ema(c, 9), ema(c, 21))",
               "entry_short": "crossunder(ema(c, 9), ema(c, 21))"},
}

# search space for the optimiser (kept small on purpose: fewer knobs = less overfitting)
SPACE = {
    "ema_cross": {"fast": [5, 9, 12], "slow": [21, 26, 34], "trend": [0, 50, 100],
                  "stop_atr": [1.0, 1.5, 2.0, 2.5], "rr": [1.5, 2.0, 3.0], "min_adx": [0, 15, 20], "min_rel_vol": [0, 1.0, 1.3], "htf_filter": [False, True]},
    "rsi_reversion": {"rsi_lo": [20, 25, 30], "rsi_hi": [70, 75, 80], "trend": [0, 100, 200],
                      "stop_atr": [1.0, 1.5, 2.0, 2.5], "rr": [1.0, 1.5, 2.0], "min_rel_vol": [0, 1.0], "htf_filter": [False, True]},
    "breakout": {"lookback": [12, 20, 30], "min_rel_vol": [1.0, 1.3, 1.8], "stop_atr": [1.0, 1.5, 2.0, 2.5],
                 "rr": [1.5, 2.0, 3.0], "min_adx": [0, 15, 20], "htf_filter": [False, True]},
    "vote": {"min_vote": [3, 4, 5], "window": [3, 6, 10], "stop_atr": [1.0, 1.5, 2.0, 2.5], "rr": [1.5, 2.0, 3.0], "min_adx": [0, 15, 20],
             "min_rel_vol": [0, 1.0, 1.3], "htf_filter": [False, True]},
    "supertrend": {"st_n": [7, 10, 14], "st_mult": [2.0, 3.0, 4.0], "stop_atr": [1.5, 2.0, 2.5], "rr": [1.5, 2.0, 3.0],
                   "min_adx": [0, 15, 20], "min_rel_vol": [0, 1.0], "htf_filter": [False, True]},
}


def bar_of_day(df: pd.DataFrame) -> np.ndarray:
    return df.groupby("day").cumcount().values


def prepare(name: str, params: dict, df: pd.DataFrame) -> dict:
    """Return arrays aligned to df: side (+1/-1/0), atr, and entry-time features."""
    p = {**DEFAULTS[name], **params}
    c = df["c"]
    n = len(df)
    atr = ind.atr(df, p["atr_n"]).values
    adx = ind.adx(df).values
    rsi14 = ind.rsi(c).values
    relv = (df["v"] / df["v"].rolling(20).mean().replace(0, np.nan)).values
    long_ = np.zeros(n, bool)
    short_ = np.zeros(n, bool)

    if name == "ema_cross":
        f, s_ = ind.ema(c, p["fast"]), ind.ema(c, p["slow"])
        up, dn = (f > s_) & (f.shift() <= s_.shift()), (f < s_) & (f.shift() >= s_.shift())
        if p["trend"]:
            t = ind.ema(c, p["trend"])
            up, dn = up & (c > t), dn & (c < t)
        long_, short_ = up.values, dn.values
    elif name == "rsi_reversion":
        r = ind.rsi(c, p["rsi_n"])
        up = (r > p["rsi_lo"]) & (r.shift() <= p["rsi_lo"])
        dn = (r < p["rsi_hi"]) & (r.shift() >= p["rsi_hi"])
        if p["trend"]:
            t = ind.ema(c, p["trend"])
            up, dn = up & (c > t), dn & (c < t)
        long_, short_ = up.values, dn.values
    elif name == "breakout":
        hh = df["h"].rolling(p["lookback"]).max().shift()
        ll = df["l"].rolling(p["lookback"]).min().shift()
        long_, short_ = (c > hh).values, (c < ll).values
    elif name == "supertrend":
        d = ind.supertrend(df, p["st_n"], p["st_mult"])["direction"]
        long_, short_ = ((d == 1) & (d.shift() == -1)).values, ((d == -1) & (d.shift() == 1)).values
    elif name == "vote":
        st = ind.supertrend(df)["direction"].values
        vote = (np.sign(c - ind.ema(c, 50)).values + np.sign(ind.ema(c, 9) - ind.ema(c, 21)).values + st +
                np.sign(ind.macd(c)["hist"]).values + np.where(rsi14 > 55, 1, np.where(rsi14 < 45, -1, 0)) + np.sign(c - ind.vwap(df)).values)
        vote = np.nan_to_num(vote)

        def fresh(raw):
            cross = raw & ~np.concatenate([[False], raw[:-1]])
            recent = pd.Series(cross.astype(float)).rolling(int(p["window"]), min_periods=1).max().values > 0
            return raw & recent
        long_, short_ = fresh(vote >= p["min_vote"]), fresh(vote <= -p["min_vote"])
    elif name == "custom":
        long_ = exprlang.signal_array(p["entry_long"], df)
        short_ = exprlang.signal_array(p["entry_short"], df) if p.get("entry_short") else short_
    else:
        raise ValueError(f"unknown strategy {name}")

    ok = np.ones(n, bool)
    if p["min_adx"]:
        ok &= np.nan_to_num(adx) >= p["min_adx"]
    if p["min_rel_vol"]:
        ok &= np.nan_to_num(relv) >= p["min_rel_vol"]
    htf = ind.ema(c, p["htf_n"]).values
    if p["htf_filter"]:
        long_, short_ = long_ & (c.values > htf), short_ & (c.values < htf)
    if p.get("filter_long"):
        long_ = long_ & exprlang.signal_array(p["filter_long"], df)
    if p.get("filter_short"):
        short_ = short_ & exprlang.signal_array(p["filter_short"], df)
    bod = bar_of_day(df)
    ok &= (bod >= p["skip_open"]) & (bod <= BARS_PER_DAY - p["skip_close"] - 2)
    ok &= np.isfinite(atr) & (atr > 0)
    if not p["allow_short"]:
        short_ = np.zeros(n, bool)
    side = np.where(long_ & ok, 1, np.where(short_ & ok, -1, 0)).astype(np.int8)
    return {"side": side, "atr": atr, "adx": adx, "rsi": rsi14, "rel_vol": relv,
            "htf_up": (c.values > htf), "params": p}


def random_params(name: str, rng, base: dict | None = None) -> dict:
    out = dict(base or DEFAULTS[name])
    for k, choices in SPACE[name].items():
        if rng.random() < 0.5:
            out[k] = choices[int(rng.integers(len(choices)))]
    return out


def neighbors(name: str, params: dict) -> list[dict]:
    """All single-step changes around `params` (used for local search and robustness checks)."""
    out = []
    for k, choices in SPACE[name].items():
        cur = params.get(k, DEFAULTS[name][k])
        i = choices.index(cur) if cur in choices else None
        for j in ([i - 1, i + 1] if i is not None else range(len(choices))):
            if 0 <= j < len(choices) and choices[j] != cur:
                out.append({**params, k: choices[j]})
    return out
