"""Post-market study: every company, every day of loaded history, every daily scoring factor.

Each factor's next-day, market-adjusted return is measured on the older part of history and used to propose screener weights. The proposal is
then auto-tested on the newest days, which it never saw, against the unweighted score, and is adopted only if accuracy really improves.
Each study starts from unweighted evidence, so a lucky result cannot build on itself. Fundamentals are measured and reported but do not
feed the screener. On a market with no edge the correct outcome is NO_CHANGE at about 50% accuracy.
"""
from __future__ import annotations
import time
import warnings

import numpy as np
import pandas as pd

from . import patterns as P
from .screener import ema_mat, rsi_points, trend_points

WARMUP = 60             # days of history needed before the slowest indicator is meaningful
TRAIN_SHARE = 0.7       # older share used to propose weights; the rest is the unseen test
MIN_T = 3.0             # day-clustered regression t-stat a factor needs before its weight may change (strict: several factors are tested at once)
CALL_BAND = 1.5         # |score| above this counts as a Bull / Bear call (same band the website uses)
MIN_GAIN = 0.002        # unseen-test accuracy must rise by at least 0.2 percentage points...
MIN_GAIN_T = 2.0        # ...and the day-by-day improvement must be statistically real
FUNDAMENTALS = {"roe": 1, "roce": 1, "sales_growth_pct": 1, "profit_growth_pct": 1, "promoter_pct": 1, "div_yield": 1, "pe": -1, "pb": -1, "debt_equity": -1}


def _rolling(x, n, how, shift=0):
    r = getattr(pd.DataFrame(x.T).rolling(n), how)().shift(shift)
    return r.values.T


def rsi_mat(c, n=14):
    d = np.diff(c, axis=1)
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    out = np.full(c.shape, np.nan, np.float32)
    au, ad = up[:, :n].mean(1), dn[:, :n].mean(1)
    for t in range(n, d.shape[1] + 1):
        out[:, t] = 100 - 100 / (1 + au / np.maximum(ad, 1e-9))
        if t < d.shape[1]:
            au = (au * (n - 1) + up[:, t]) / n
            ad = (ad * (n - 1) + dn[:, t]) / n
    return out


def factor_matrices(w) -> dict:
    """{factor: companies x days array}, positive = bullish, using only data up to and including that day's close.
    The screener's intraday-only factors (VWAP, 30-minute momentum) have no daily equivalent and are left at weight 1."""
    O, H, L, C, V = w.O, w.H, w.L, w.C, w.V
    prev = np.concatenate([C[:, :1], C[:, :-1]], axis=1)
    tr = np.maximum(H - L, np.maximum(np.abs(H - prev), np.abs(L - prev)))
    atr_pct = _rolling(tr, 14, "mean") / C
    ret, gap = C / prev - 1, O / prev - 1
    with np.errstate(invalid="ignore", divide="ignore"):
        relvol = V / _rolling(V, 20, "mean", shift=1)
        patterns = np.zeros(C.shape, np.float32)
        for name, mask in P.candle_patterns(O, H, L, C).items():
            bias, _, prior = P.KNOWLEDGE[name][:3]
            patterns += mask * bias * prior * 0.5                # fixed scale: measured multipliers would leak the test period into the score
        return {"daily_trend": trend_points(C, ema_mat(C, 20), ema_mat(C, 50)),
                "rsi": rsi_points(rsi_mat(C)),
                "breakout_20d": np.where(C > _rolling(H, 20, "max", shift=1), 1.5, np.where(C < _rolling(L, 20, "min", shift=1), -1.5, 0.0)),
                "candle_patterns": patterns,
                "gap_and_hold": np.where((gap > 0.3 * atr_pct) & (ret > gap * 0.5), 1.0, np.where((gap < -0.3 * atr_pct) & (ret < gap * 0.5), -1.0, 0.0)),
                "volume_confirm": np.sign(ret) * np.clip(np.nan_to_num(relvol, nan=1.0) - 1.0, 0, 2.0),
                "day_move_vs_atr": np.nan_to_num(np.clip(ret / atr_pct, -2, 2) * 0.5)}


def forward_returns(C) -> np.ndarray:
    """Next-day return minus that day's all-company average, so a rising market does not count as skill."""
    fwd = np.full(C.shape, np.nan, np.float32)
    fwd[:, :-1] = C[:, 1:] / C[:, :-1] - 1
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return fwd - np.nanmean(fwd, axis=0, keepdims=True)


def _t(x) -> float:
    x = x[np.isfinite(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)) + 1e-12)) if len(x) >= 20 else 0.0


def signal_stats(sig, fwd, days) -> dict:
    """Return earned by following the signal's direction. The t-stat is clustered by day because events on one day are not independent."""
    s, f = sig[:, days], fwd[:, days]
    signed = np.where((s != 0) & np.isfinite(s) & np.isfinite(f), np.sign(s) * f, np.nan)
    n = int(np.isfinite(signed).sum())
    if not n:
        return {"n": 0, "mean_bps": None, "hit_rate": None, "t": 0.0}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        day_mean = np.nanmean(signed, axis=0)
    return {"n": n, "mean_bps": round(float(np.nanmean(signed) * 1e4), 2), "hit_rate": round(float(np.nansum(signed > 0) / n), 4), "t": round(_t(day_mean), 2)}


def regress_factors(F, fwd, days) -> dict:
    """One all-company regression per day, averaged over days (Fama-MacBeth), so overlapping factors such as trend and breakout are not double-counted.
    Returns {factor: (average return per score point, day-clustered t-stat)}."""
    names = list(F)
    coefs = []
    for d in days:
        ok = np.isfinite(fwd[:, d])
        X = np.nan_to_num(np.stack([F[k][ok, d] for k in names], axis=1), posinf=0.0, neginf=0.0).astype(float)
        y = fwd[ok, d].astype(float)
        coefs.append(np.linalg.lstsq(X - X.mean(0), y - y.mean(), rcond=None)[0])
    coefs = np.array(coefs)
    return {k: (float(coefs[:, j].mean()), round(_t(coefs[:, j]), 2)) for j, k in enumerate(names)}


def proposed_weights(fit: dict) -> dict:
    """Proven factors are weighted by how much return each score point earned. One proven backwards is ignored, never flipped; one without proof keeps weight 1."""
    proven = [c for c, t in fit.values() if t >= MIN_T]
    mean_c = float(np.mean(proven)) if proven else 1.0
    return {k: float(np.clip(c / mean_c, 0.25, 2.0)) if t >= MIN_T else (0.0 if t <= -MIN_T else 1.0) for k, (c, t) in fit.items()}


def _score(F, weights):
    return sum(v * weights.get(k, 1.0) for k, v in F.items())


def accuracy(score, fwd, days):
    """Share of Bull / Bear calls that beat the market the next day. Returns (summary, accuracy per day)."""
    s, f = score[:, days], fwd[:, days]
    call = (np.abs(s) > CALL_BAND) & np.isfinite(f)
    right = call & (np.sign(s) * np.nan_to_num(f) > 0)
    n, per_day = int(call.sum()), np.full(len(days), np.nan)
    has = call.any(0)
    per_day[has] = right.sum(0)[has] / call.sum(0)[has]
    edge = float((np.sign(s) * np.nan_to_num(f))[call].mean() * 1e4) if n else None
    return {"calls": n, "accuracy": round(float(right.sum() / n), 4) if n else None, "avg_edge_bps": None if edge is None else round(edge, 2)}, per_day


def study(w, as_of: str | None = None) -> dict:
    t0 = time.time()
    F, fwd = factor_matrices(w), forward_returns(w.C)
    usable = np.arange(WARMUP, w.D - 1)
    cut = int(len(usable) * TRAIN_SHARE)
    train, test = usable[:cut], usable[cut:]
    factors = [{"factor": k, "train": signal_stats(v, fwd, train), "test": signal_stats(v, fwd, test)} for k, v in F.items()]
    fit = regress_factors(F, fwd, train)
    proposal = proposed_weights(fit)
    weights = {}
    if any(w_ != 1.0 for w_ in proposal.values()):
        unweighted, weighted = _score(F, {})[:, train], _score(F, proposal)[:, train]     # same score spread, so accuracy compares the same number of calls
        spread = float(np.nanstd(unweighted) / np.nanstd(weighted))
        weights = {k: round(v * spread, 3) for k, v in proposal.items()}
    for row in factors:
        row["partial_t"] = fit[row["factor"]][1]
        row["proposed_weight"] = weights.get(row["factor"], 1.0)
    base, base_day = accuracy(_score(F, {}), fwd, test)
    new, new_day = accuracy(_score(F, weights), fwd, test)
    gain = new["accuracy"] - base["accuracy"] if weights and new["accuracy"] is not None and base["accuracy"] is not None else 0.0
    gain_t = round(_t(new_day - base_day), 2) if weights else 0.0
    if not weights:
        outcome, reason = "NO_CHANGE", f"Older history gave no evidence for changing any weight (a factor needs a t-stat of {MIN_T:g} or more)."
    elif gain >= MIN_GAIN and gain_t >= MIN_GAIN_T:
        outcome, reason = "ADOPTED", f"New weights raised unseen-day accuracy by {gain * 100:+.2f} points (t={gain_t:g})."
    else:
        outcome, reason = "NO_CHANGE", f"Proposed weights changed unseen-day accuracy by {gain * 100:+.2f} points (t={gain_t:g}), short of the required gain."
    fundamentals = []
    for key, direction in FUNDAMENTALS.items():
        x = np.array([np.nan if u.get(key) is None else float(u[key]) for u in w.u], float)
        if np.isfinite(x).sum() >= 100:
            sig = np.broadcast_to(np.sign(direction * (x - np.nanmedian(x)))[:, None], fwd.shape)
            fundamentals.append({"factor": key, "better_when": "higher" if direction > 0 else "lower", "stats": signal_stats(sig, fwd, usable)})
    return {"as_of": as_of or w.dates[-1].isoformat(), "next_session": w.today.isoformat(), "companies": int(w.N), "history_days": int(w.D), "train_days": len(train), "test_days": len(test),
            "factors": factors, "fundamentals": fundamentals, "baseline": base, "candidate": new if weights else None, "accuracy_gain": round(gain, 4), "gain_t": gain_t,
            "outcome": outcome, "reason": reason, "weights": weights if outcome == "ADOPTED" else {}, "elapsed_s": round(time.time() - t0, 2)}
