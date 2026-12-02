"""All-company screener: ranks every listed stock (13k) bullish / bearish for TODAY from daily context + live intraday data.

Score components are transparent (see Screener.explain). Pattern weights are NOT trusted blindly: they are multiplied by the
edge measured on the loaded data (measure_pattern_edge), so on a market with no edge they shrink instead of pretending.
"""
from __future__ import annotations
import warnings

import numpy as np

from . import patterns as P
from .simworld import BARS, U_SHAPE

CUM_U = np.cumsum(U_SHAPE)


def ema_mat(x, n):
    a = 2.0 / (n + 1)
    out = np.empty_like(x, dtype=np.float32)
    out[:, 0] = x[:, 0]
    for t in range(1, x.shape[1]):
        out[:, t] = a * x[:, t] + (1 - a) * out[:, t - 1]
    return out


def rsi_last(c, n=14):
    d = np.diff(c, axis=1)
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    au, ad = up[:, :n].mean(1), dn[:, :n].mean(1)
    for t in range(n, d.shape[1]):
        au = (au * (n - 1) + up[:, t]) / n
        ad = (ad * (n - 1) + dn[:, t]) / n
    return 100 - 100 / (1 + au / np.maximum(ad, 1e-9))


def atr_last_mat(h, l, c, n=14):
    tr = np.maximum(h[:, 1:] - l[:, 1:], np.maximum(np.abs(h[:, 1:] - c[:, :-1]), np.abs(l[:, 1:] - c[:, :-1])))
    return tr[:, -n:].mean(1)


def trend_points(close, ema20, ema50):
    return np.where((close > ema20) & (ema20 > ema50), 1.5, np.where((close < ema20) & (ema20 < ema50), -1.5, 0.0))


def rsi_points(r):
    return np.where(r > 75, -1.0, np.where(r >= 55, 0.8, np.where(r < 25, 1.0, np.where(r <= 45, -0.8, 0.0))))


class Daily:
    """Per-day context computed once from daily history (vectorised over all stocks)."""

    def __init__(self, w):
        O, H, L, C, V = w.O, w.H, w.L, w.C, w.V
        self.ema20, self.ema50 = ema_mat(C, 20)[:, -1], ema_mat(C, 50)[:, -1]
        self.rsi = rsi_last(C)
        self.atr = atr_last_mat(H, L, C)
        self.atr_pct = self.atr / C[:, -1]
        self.hi20, self.lo20 = H[:, -21:-1].max(1), L[:, -21:-1].min(1)
        self.hi52, self.lo52 = H.max(1), L.min(1)
        self.avg_vol = V[:, -20:].mean(1)
        self.turnover_cr = (V[:, -20:] * C[:, -20:]).mean(1) / 1e7
        self.ret5, self.ret20 = C[:, -1] / C[:, -6] - 1, C[:, -1] / C[:, -21] - 1
        pats = P.candle_patterns(O[:, -12:], H[:, -12:], L[:, -12:], C[:, -12:])
        self.pat_last = {k: v[:, -1] for k, v in pats.items() if v[:, -1].any()}
        self.close = C[:, -1].copy()


def measure_pattern_edge(w, sample: int = 2500, horizon: int = 1, cost_bps: float = 0.0) -> dict:
    """Forward `horizon`-day return after each pattern (signed by its bias), with a Bonferroni-corrected significance test.
    Returns {pattern: {n, mean_bps, t, hit_rate, significant, multiplier}}."""
    rng = np.random.default_rng(0)
    ix = rng.choice(w.N, min(sample, w.N), replace=False)
    O, H, L, C = w.O[ix], w.H[ix], w.L[ix], w.C[ix]
    pats = P.candle_patterns(O, H, L, C)
    fwd = np.full(C.shape, np.nan)
    fwd[:, :-horizon] = C[:, horizon:] / C[:, :-horizon] - 1
    warnings.simplefilter("ignore", RuntimeWarning)
    fwd = fwd - np.nanmean(fwd, axis=0, keepdims=True)            # market-adjusted: strip the common factor
    out, m = {}, len(P.KNOWLEDGE)
    thresh = 3.0
    for name, mask in pats.items():
        bias = P.KNOWLEDGE[name][0]
        sel = mask & np.isfinite(fwd)
        n = int(sel.sum())
        if n < 30 or bias == 0:
            out[name] = {"n": n, "mean_bps": None, "t": None, "hit_rate": None, "significant": False, "multiplier": 0.25 if bias else 0.0}
            continue
        r_ev = np.where(sel, fwd * bias - cost_bps / 1e4, np.nan)
        day_mean = np.nanmean(np.where(sel.any(0)[None, :], r_ev, np.nan), axis=0)        # cluster by day: events on one day are not independent
        day_mean = day_mean[np.isfinite(day_mean)]
        nd = len(day_mean)
        r = r_ev[sel]
        t = float(day_mean.mean() / (day_mean.std(ddof=1) / np.sqrt(nd) + 1e-12)) if nd >= 30 else 0.0
        sig = t >= thresh and n >= 200
        out[name] = {"n": n, "days": int(nd), "mean_bps": round(float(r.mean() * 1e4), 2), "t": round(t, 2), "hit_rate": round(float((r > 0).mean()), 3),
                     "significant": bool(sig), "multiplier": round(0.25 + 0.75 * min(1.0, t / 6), 2) if sig else 0.1}
    return out


class Screener:
    def __init__(self, world, pattern_stats: dict | None = None, min_turnover_cr: float = 0.5, min_price: float = 5.0):
        self.w = world
        self.min_turnover_cr, self.min_price = min_turnover_cr, min_price
        self.pattern_stats = pattern_stats or {}
        self.factor_weights: dict = {}             # set by the post-market study; a missing factor counts as weight 1
        self.d = None
        self.day_key = None
        self.last_scan = None

    def refresh_day(self):
        if self.day_key != self.w.today:
            self.d = Daily(self.w)
            self.day_key = self.w.today

    def pattern_weight(self, name):
        st = self.pattern_stats.get(name)
        return (st["multiplier"] if st else 0.25) * P.KNOWLEDGE[name][2]

    # ------------------------------------------------------------ scoring
    def components(self, sl=slice(None)):
        """Dict of {component: float array} for stocks in `sl`, positive = bullish."""
        self.refresh_day()
        w, d = self.w, self.d
        b = max(w.b, 1)
        last = w.last[sl]
        pc = w.pc[sl]
        atr = np.maximum(d.atr[sl], 1e-9)
        comp = {}
        c0 = d.close[sl]
        comp["daily_trend"] = trend_points(c0, d.ema20[sl], d.ema50[sl])
        comp["rsi"] = rsi_points(d.rsi[sl])
        comp["breakout_20d"] = np.where(last > d.hi20[sl], 1.5, np.where(last < d.lo20[sl], -1.5, 0.0))
        pat = np.zeros(last.shape, float)
        for name, mask in d.pat_last.items():
            bias = P.KNOWLEDGE[name][0]
            if bias:
                pat += mask[sl] * bias * self.pattern_weight(name) * 2.0
        comp["candle_patterns"] = pat
        gap = (w.day_open[sl] / pc - 1)
        ret = last / pc - 1
        comp["gap_and_hold"] = np.where((gap > 0.3 * d.atr_pct[sl]) & (ret > gap * 0.5), 1.0, np.where((gap < -0.3 * d.atr_pct[sl]) & (ret < gap * 0.5), -1.0, 0.0))
        vw = w.vwap()[sl]
        comp["vs_vwap"] = np.where(last > vw * 1.001, 1.0, np.where(last < vw * 0.999, -1.0, 0.0))
        expected = np.maximum(d.avg_vol[sl] * CUM_U[min(b, BARS) - 1], 1e-9)
        relvol = w.vol_cum[sl] / expected
        comp["volume_confirm"] = np.sign(ret) * np.clip(relvol - 1.0, 0, 2.0) * 1.0
        if w.b >= 7:
            mom = w.bc[sl, w.b - 1] / w.bc[sl, w.b - 7] - 1
            comp["momentum_30m"] = np.clip(mom / (0.6 * d.atr_pct[sl]), -2, 2) * 0.7
        else:
            comp["momentum_30m"] = np.zeros(last.shape)
        comp["day_move_vs_atr"] = np.clip(ret / (d.atr_pct[sl] + 1e-9), -2, 2) * 0.5
        for k, weight in self.factor_weights.items():
            comp[k] = comp[k] * weight
        comp["_relvol"] = relvol
        return comp

    def eligibility(self, sl=slice(None)):
        w, d = self.w, self.d
        ok = ((d.turnover_cr[sl] >= self.min_turnover_cr) & (w.last[sl] >= self.min_price) & (w.locked[sl] == 0) &
              (d.atr_pct[sl] > 0.004) & (d.atr_pct[sl] < 0.08) & np.isfinite(d.rsi[sl]))
        return ok

    def scan(self):
        self.refresh_day()
        comp = self.components()
        net = sum(v for k, v in comp.items() if not k.startswith("_"))
        ok = self.eligibility()
        self.last_scan = {"net": net.astype(np.float32), "ok": ok, "comp": comp}
        return self.last_scan

    def top(self, k=15, side="bull", max_price=None, scan=None):
        s = scan or self.last_scan or self.scan()
        net, ok = s["net"], s["ok"].copy()
        if max_price is not None:
            ok &= self.w.last <= max_price
        score = np.where(ok, net if side == "bull" else -net, -1e9)
        idx = np.argpartition(-score, min(k, len(score) - 1))[:k]
        idx = idx[np.argsort(-score[idx])]
        return [self.row(int(i), s) for i in idx if score[i] > 0]

    def row(self, i, scan=None):
        s = scan or self.last_scan
        w, d, u = self.w, self.d, self.w.u[i]
        q = w.quote(i)
        return {**q, "name": u["name"], "sector": u["sector"], "tier": u["tier"], "net_score": round(float(s["net"][i]), 2),
                "side": "BULL" if s["net"][i] > 0 else "BEAR", "rsi": round(float(d.rsi[i]), 1), "atr_pct": round(float(d.atr_pct[i] * 100), 2),
                "turnover_cr": round(float(d.turnover_cr[i]), 2), "rel_volume": round(float(s["comp"]["_relvol"][i]), 2),
                "pe": u["pe"], "mcap_cr": u["mcap_cr"], "eligible": bool(s["ok"][i])}

    def explain(self, i: int) -> list[dict]:
        comp = self.components(slice(i, i + 1))
        out = [{"factor": k, "points": round(float(v[0]), 2)} for k, v in comp.items() if not k.startswith("_") and abs(v[0]) > 1e-9]
        self.refresh_day()
        out += [{"factor": f"pattern: {n}", "points": None, "bias": P.KNOWLEDGE[n][0]} for n, m in self.d.pat_last.items() if m[i]]
        return sorted(out, key=lambda x: -abs(x["points"] or 0))
