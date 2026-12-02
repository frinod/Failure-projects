"""The three analysis engines. Each one is a Bull / Bear / Judge debate built on
engine.debate.EngineBase:

  TechnicalEngine    price action, indicators, volume, levels, patterns
  FundamentalEngine  company financials, holdings, events (needs REAL data)
  QuantEngine        Monte Carlo, expected value, statistics, sizing

Every engine debates the same CANDIDATE trade:
    {"side": "LONG"|"SHORT", "entry", "stop", "target", "rr", "risk", "atr"}
"Bull" = the agent advocating the trade, "Bear" = the agent trying to break it.
(For a SHORT candidate the Bull cites bearish market evidence.)

The Judge recomputes every number an agent cites from the raw bars with
`_np_*` helpers (plain numpy loops, no pandas / indicators module), so a wrong
or invented figure is caught instead of trusted.
"""
from __future__ import annotations
import math

import numpy as np
import pandas as pd

from . import indicators as ind
from .costs import compute_costs
from .data import BARS_PER_DAY
from .debate import Argument, Claim, EngineBase, close as _close


# ============================================================ independent numpy helpers
def _ewm(x, alpha):
    x = np.asarray(x, float)
    y = np.full(len(x), np.nan)
    prev = None
    for i, v in enumerate(x):
        if np.isnan(v):
            y[i] = prev if prev is not None else np.nan
            continue
        prev = v if prev is None else alpha * v + (1 - alpha) * prev
        y[i] = prev
    return y


def _np_ema(x, n):
    return _ewm(x, 2.0 / (n + 1))


def _np_atr(h, l, c, n=14):
    pc = np.concatenate([[np.nan], c[:-1]])
    tr = np.fmax.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    return _ewm(tr, 1.0 / n)


def _np_rsi(c, n=14):
    d = np.diff(c)
    up, dn = _ewm(np.clip(d, 0, None), 1.0 / n), _ewm(np.clip(-d, 0, None), 1.0 / n)
    rs = up[-1] / dn[-1] if dn[-1] else np.inf
    return 100 - 100 / (1 + rs)


def _np_adx(h, l, c, n=14):
    up, dn = np.concatenate([[0], np.diff(h)]), np.concatenate([[0], -np.diff(l)])
    plus, minus = np.where((up > dn) & (up > 0), up, 0.0), np.where((dn > up) & (dn > 0), dn, 0.0)
    a = _np_atr(h, l, c, n)
    pdi, mdi = 100 * _ewm(plus, 1.0 / n) / a, 100 * _ewm(minus, 1.0 / n) / a
    with np.errstate(invalid="ignore", divide="ignore"):
        dx = np.where((pdi + mdi) > 0, 100 * np.abs(pdi - mdi) / (pdi + mdi), np.nan)
    return float(_ewm(dx, 1.0 / n)[-1])


def _np_macd_hist(c, f=12, s=26, g=9):
    line = _np_ema(c, f) - _np_ema(c, s)
    return float((line - _np_ema(line, g))[-1])


def _last_day_mask(df):
    d = df["day"].values
    return d == d[-1]


def _np_vwap(df):
    m = _last_day_mask(df)
    tp = (df["h"].values[m] + df["l"].values[m] + df["c"].values[m]) / 3
    v = df["v"].values[m].astype(float)
    return float((tp * v).sum() / v.sum()) if v.sum() else float("nan")


def _bar_idx(df):
    return int(_last_day_mask(df).sum() - 1)


def _swing_levels(h, l, k=3, span=200):
    n = len(h)
    highs, lows = [], []
    for i in range(max(k, n - span), n - k):
        if h[i] >= h[i - k:i + k + 1].max():
            highs.append(float(h[i]))
        if l[i] <= l[i - k:i + k + 1].min():
            lows.append(float(l[i]))
    return highs, lows


def _patterns(o, h, l, c):
    """Candle patterns on the last two bars (arrays of at least 2 values)."""
    o1, h1, l1, c1, o0, c0 = o[-1], h[-1], l[-1], c[-1], o[-2], c[-2]
    body, rng = abs(c1 - o1), max(h1 - l1, 1e-9)
    lw, uw = min(o1, c1) - l1, h1 - max(o1, c1)
    return {
        "bull_engulf": bool(c0 < o0 and c1 > o1 and c1 >= o0 and o1 <= c0),
        "bear_engulf": bool(c0 > o0 and c1 < o1 and c1 <= o0 and o1 >= c0),
        "hammer": bool(body > 0 and lw >= 2 * body and uw <= 0.3 * body + 1e-9),
        "shooting_star": bool(body > 0 and uw >= 2 * body and lw <= 0.3 * body + 1e-9),
        "doji": bool(body <= 0.1 * rng),
    }


def _f(x, nd=4):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), nd)


def _claim(cid, text, w, ev, rebuts=None):
    return Claim(cid, text, w, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in ev.items()}, rebuts)


def bias_votes(df: pd.DataFrame) -> dict | None:
    """Directional bias in [-6, 6] from six transparent trend/momentum votes (same votes make_candidate uses)."""
    if len(df) < 260:
        return None
    c = df["c"]
    last = float(c.iloc[-1])
    parts = {"price_vs_ema50": np.sign(last - float(ind.ema(c, 50).iloc[-1])),
             "ema9_vs_ema21": np.sign(float(ind.ema(c, 9).iloc[-1]) - float(ind.ema(c, 21).iloc[-1])),
             "supertrend": int(ind.supertrend(df).iloc[-1]["direction"]),
             "macd_hist": np.sign(float(ind.macd(c).iloc[-1]["hist"])),
             "rsi": (lambda r: 1 if r > 55 else -1 if r < 45 else 0)(float(ind.rsi(c).iloc[-1])),
             "price_vs_vwap": np.sign(last - float(ind.vwap(df).iloc[-1]))}
    return {"vote": int(sum(parts.values())), "parts": {k: int(v) for k, v in parts.items()}}


def make_candidate(df: pd.DataFrame, params: dict | None = None, min_score: int = 3) -> dict | None:
    """Pick a direction from a simple, transparent trend/momentum vote and set
    ATR-based stop and target. Returns None when there is no clear bias."""
    p = {"stop_atr": 1.5, "rr": 2.0, "atr_n": 14, **(params or {})}
    if len(df) < 260:
        return None
    c = df["c"]
    last = float(c.iloc[-1])
    atr = float(ind.atr(df, p["atr_n"]).iloc[-1])
    st = int(ind.supertrend(df).iloc[-1]["direction"])
    macd_h = float(ind.macd(c).iloc[-1]["hist"])
    rsi = float(ind.rsi(c).iloc[-1])
    vote = (np.sign(last - float(ind.ema(c, 50).iloc[-1])) + np.sign(float(ind.ema(c, 9).iloc[-1]) - float(ind.ema(c, 21).iloc[-1]))
            + st + np.sign(macd_h) + (1 if rsi > 55 else -1 if rsi < 45 else 0)
            + np.sign(last - float(ind.vwap(df).iloc[-1])))
    if abs(vote) < min_score or not np.isfinite(atr) or atr <= 0:
        return None
    d = 1 if vote > 0 else -1
    risk = p["stop_atr"] * atr
    return {"side": "LONG" if d > 0 else "SHORT", "entry": round(last, 2), "stop": round(last - d * risk, 2),
            "target": round(last + d * p["rr"] * risk, 2), "rr": float(p["rr"]), "risk": round(risk, 4),
            "atr": round(atr, 4), "vote": int(vote)}


def candidate_from_strategy(df: pd.DataFrame, name: str, params: dict | None = None) -> dict | None:
    """Candidate from a registered strategy version: fires only if the strategy signals on the LAST closed bar.
    Stop/target come from that version's own stop_atr / rr, so a promoted parameter set really changes what is proposed."""
    from . import strategies as strat
    if len(df) < 260:
        return None
    p = {**strat.DEFAULTS[name], **(params or {})}
    pr = strat.prepare(name, p, df)
    d = int(pr["side"][-1])
    atr = float(pr["atr"][-1])
    if d == 0 or not np.isfinite(atr) or atr <= 0:
        return None
    if d < 0 and not p.get("allow_short", True):
        return None
    last = float(df["c"].iloc[-1])
    risk = p["stop_atr"] * atr
    return {"side": "LONG" if d > 0 else "SHORT", "entry": round(last, 2), "stop": round(last - d * risk, 2),
            "target": round(last + d * p["rr"] * risk, 2), "rr": float(p["rr"]), "risk": round(risk, 4),
            "atr": round(atr, 4), "vote": d, "strategy": name,
            "features": {"rel_vol": _f(pr["rel_vol"][-1], 3), "adx": _f(pr["adx"][-1], 2), "rsi": _f(pr["rsi"][-1], 2),
                         "htf_up": None if pr.get("htf_up") is None else bool(pr["htf_up"][-1])}}


# ============================================================ TECHNICAL
class TechnicalEngine(EngineBase):
    name = "technical"
    approve_margin = 0.45

    def candidate(self, facts, ctx):
        return ctx.get("candidate")

    # ---------------------------------------------------------- facts
    def facts(self, df, ctx):
        c, h, l, o, v = (df[k].values.astype(float) for k in ("c", "h", "l", "o", "v"))
        s = df["c"]
        n = len(df)
        last = float(c[-1])
        f = {"n_bars": n, "close": _f(last, 2), "prev_close": _f(c[-2], 2), "open": _f(o[-1], 2),
             "high": _f(h[-1], 2), "low": _f(l[-1], 2)}
        if n < 260:
            f["insufficient"] = True
            return f
        e9, e21, e50 = (float(ind.ema(s, k).iloc[-1]) for k in (9, 21, 50))
        bb = ind.bollinger(s).iloc[-1]
        relv = float(df["v"].iloc[-1] / df["v"].rolling(20).mean().iloc[-1])
        tp = (df["h"] + df["l"] + df["c"]) / 3
        day = df["day"] == df["day"].iloc[-1]
        vw = float((tp[day] * df["v"][day]).sum() / df["v"][day].sum())
        hi_l, lo_l = _swing_levels(h, l)
        res = [x for x in hi_l if x > last]
        sup = [x for x in lo_l if x < last]
        hh, ll = float(h[-21:-1].max()), float(l[-21:-1].min())
        false_up = any(h[i] > h[i - 20:i].max() and last <= h[i - 20:i].max() for i in range(n - 3, n - 1))
        false_dn = any(l[i] < l[i - 20:i].min() and last >= l[i - 20:i].min() for i in range(n - 3, n - 1))
        f.update({
            "ema9": _f(e9, 2), "ema21": _f(e21, 2), "ema50": _f(e50, 2),
            "ema60": _f(ind.ema(s, 60).iloc[-1], 2), "ema240": _f(ind.ema(s, 240).iloc[-1], 2),
            "rsi14": _f(ind.rsi(s).iloc[-1], 2), "macd_hist": _f(ind.macd(s).iloc[-1]["hist"], 4),
            "adx14": _f(ind.adx(df).iloc[-1], 2), "atr14": _f(ind.atr(df).iloc[-1], 4), "vwap": _f(vw, 2),
            "rel_vol": _f(relv, 3), "pct_b": _f((last - bb["lower"]) / (bb["upper"] - bb["lower"]), 3),
            "supertrend_dir": int(ind.supertrend(df).iloc[-1]["direction"]),
            "nearest_resistance": _f(min(res), 2) if res else None, "nearest_support": _f(max(sup), 2) if sup else None,
            "high20": _f(hh, 2), "low20": _f(ll, 2), "false_break_up": bool(false_up), "false_break_down": bool(false_dn),
            "bar_of_day": _bar_idx(df), "patterns": _patterns(o, h, l, c),
        })
        f["htf_trend"] = 1 if f["ema60"] > f["ema240"] else -1
        return f

    # ---------------------------------------------------------- independent recomputation
    def recompute(self, df, ctx, cand, facts):
        if facts.get("insufficient"):
            return {}
        c, h, l, o, v = (df[k].values.astype(float) for k in ("c", "h", "l", "o", "v"))
        last = float(c[-1])
        hi_l, lo_l = _swing_levels(h, l)
        res, sup = [x for x in hi_l if x > last], [x for x in lo_l if x < last]
        e60, e240 = _np_ema(c, 60)[-1], _np_ema(c, 240)[-1]
        t = {"close": round(last, 2), "prev_close": round(float(c[-2]), 2), "open": round(float(o[-1]), 2),
             "high": round(float(h[-1]), 2), "low": round(float(l[-1]), 2), "n_bars": len(df),
             "ema9": round(_np_ema(c, 9)[-1], 2), "ema21": round(_np_ema(c, 21)[-1], 2), "ema50": round(_np_ema(c, 50)[-1], 2),
             "ema60": round(e60, 2), "ema240": round(e240, 2), "htf_trend": 1 if e60 > e240 else -1,
             "rsi14": round(_np_rsi(c), 2), "macd_hist": round(_np_macd_hist(c), 4), "adx14": round(_np_adx(h, l, c), 2),
             "atr14": round(float(_np_atr(h, l, c)[-1]), 4), "vwap": round(_np_vwap(df), 2),
             "rel_vol": round(float(v[-1] / v[-20:].mean()), 3),
             "nearest_resistance": round(min(res), 2) if res else None, "nearest_support": round(max(sup), 2) if sup else None,
             "high20": round(float(h[-21:-1].max()), 2), "low20": round(float(l[-21:-1].min()), 2),
             "bar_of_day": _bar_idx(df), "patterns": _patterns(o, h, l, c)}
        if cand:
            t["rr"] = round(abs(cand["target"] - cand["entry"]) / abs(cand["entry"] - cand["stop"]), 4)
        return t

    # ---------------------------------------------------------- stances (+1 supports LONG, -1 supports SHORT)
    @staticmethod
    def _stances(f):
        P = f["patterns"]
        out = []
        out.append(("trend", "Price/EMA structure", 0.5, {"close": f["close"], "ema50": f["ema50"]},
                    (1 if f["close"] > f["ema50"] and f["ema9"] > f["ema21"] else -1 if f["close"] < f["ema50"] and f["ema9"] < f["ema21"] else 0),
                    {"ema9": f["ema9"], "ema21": f["ema21"]}))
        out.append(("momentum", "MACD histogram", 0.35, {"macd_hist": f["macd_hist"]}, 1 if f["macd_hist"] > 0 else -1, {}))
        out.append(("vwap", "Price vs session VWAP", 0.3, {"close": f["close"], "vwap": f["vwap"]}, 1 if f["close"] > f["vwap"] else -1, {}))
        out.append(("htf", "Higher-timeframe trend (EMA60 vs EMA240)", 0.45, {"htf_trend": f["htf_trend"]}, f["htf_trend"], {}))
        pat = (1 if P["bull_engulf"] or P["hammer"] else -1 if P["bear_engulf"] or P["shooting_star"] else 0)
        out.append(("candle", "Candlestick pattern on the last bars", 0.25,
                    {"open": f["open"], "high": f["high"], "low": f["low"], "close": f["close"], "prev_close": f["prev_close"]}, pat, {}))
        brk = 1 if f["close"] > f["high20"] and f["rel_vol"] >= 1.3 else -1 if f["close"] < f["low20"] and f["rel_vol"] >= 1.3 else 0
        out.append(("breakout", "Confirmed 20-bar breakout/breakdown", 0.4, {"close": f["close"], "high20": f["high20"], "low20": f["low20"], "rel_vol": f["rel_vol"]}, brk, {}))
        return out

    # ---------------------------------------------------------- agents
    def bull(self, facts, cand, extra, rnd, prev_bear=None):
        if facts.get("insufficient"):
            return Argument("Technical Bull", "bull", [], None, "not enough bars", rnd)
        f, d = facts, 1 if cand["side"] == "LONG" else -1
        cl = []
        for cid, text, w, ev, st, xe in self._stances(f):
            if st * d > 0:
                cl.append(_claim(f"t_{cid}", f"{text} supports a {cand['side']}.", w, {**ev, **xe}))
        if f["adx14"] >= 22:
            cl.append(_claim("t_adx", f"ADX {f['adx14']:.0f}: trend has real strength.", 0.35, {"adx14": f["adx14"]}))
        if f["rel_vol"] >= 1.3:
            cl.append(_claim("t_volume", f"Relative volume {f['rel_vol']:.1f}x confirms participation.", 0.45, {"rel_vol": f["rel_vol"]}))
        room = (f["nearest_resistance"] - cand["entry"]) if d > 0 and f["nearest_resistance"] else \
               (cand["entry"] - f["nearest_support"]) if d < 0 and f["nearest_support"] else None
        if room is None or room >= 1.5 * cand["risk"]:
            cl.append(_claim("t_room", "Clear room to the target before the next swing level.", 0.3,
                             {"nearest_resistance": f["nearest_resistance"], "nearest_support": f["nearest_support"]}))
        # round 2: rebuttals backed by extra evidence the Judge asked for
        if prev_bear:
            for bc in prev_bear.claims:
                if bc.weight >= 0.8 and bc.id == "b_trap" and extra.get("volume_confirm", {}).get("rel_vol_3bar", 0) >= 1.5:
                    cl.append(_claim("t_rebut_trap", "Volume over the last 3 bars is expanding in the trade direction, which argues against a trap.",
                                     0.5, {"rel_vol": f["rel_vol"]}, rebuts=bc.id))
                if bc.weight >= 0.8 and bc.id == "b_level" and extra.get("htf_confirm", {}).get("aligned"):
                    cl.append(_claim("t_rebut_level", "Higher-timeframe trend is aligned, so the nearby level is more likely to give way.",
                                     0.5, {"htf_trend": f["htf_trend"]}, rebuts=bc.id))
        p = 0.5 + 0.35 * math.tanh(sum(c.weight for c in cl) - 1.5)
        return Argument("Technical Bull", "bull", cl, round(p, 3), f"{len(cl)} supporting technical points", rnd)

    def bear(self, facts, cand, bull, extra, rnd):
        if facts.get("insufficient"):
            return Argument("Technical Bear", "bear", [], None, "not enough bars", rnd)
        f, d = facts, 1 if cand["side"] == "LONG" else -1
        cl = []
        for cid, text, w, ev, st, xe in self._stances(f):
            if st * d < 0:
                cl.append(_claim(f"b_{cid}", f"{text} points AGAINST a {cand['side']}.", w, {**ev, **xe}))
        if f["adx14"] < 18:
            cl.append(_claim("b_adx", f"ADX {f['adx14']:.0f}: weak trend, chop risk.", 0.4, {"adx14": f["adx14"]}))
        if f["rel_vol"] < 0.8:
            cl.append(_claim("b_volume", f"Relative volume only {f['rel_vol']:.1f}x: weak confirmation.", 0.45, {"rel_vol": f["rel_vol"]}))
        if (d > 0 and f["rsi14"] > 75) or (d < 0 and f["rsi14"] < 25):
            cl.append(_claim("b_stretched", f"RSI {f['rsi14']:.0f} is stretched in the trade direction.", 0.4, {"rsi14": f["rsi14"]}))
        if (d > 0 and f["pct_b"] > 1.0) or (d < 0 and f["pct_b"] < 0.0):
            cl.append(_claim("b_band", "Price is outside the Bollinger band (chasing).", 0.3, {"close": f["close"]}))
        opp = f["nearest_resistance"] if d > 0 else f["nearest_support"]
        if opp is not None and abs(opp - cand["entry"]) < 0.8 * cand["atr"]:
            cl.append(_claim("b_level", f"Opposing swing level {opp} sits within 0.8 ATR of entry.", 0.85,
                             {"nearest_resistance": f["nearest_resistance"], "nearest_support": f["nearest_support"], "atr14": f["atr14"]}))
        if (d > 0 and f["false_break_up"]) or (d < 0 and f["false_break_down"]):
            cl.append(_claim("b_trap", "A recent break of the 20-bar extreme failed and closed back inside: possible liquidity trap.", 0.85,
                             {"high20": f["high20"], "low20": f["low20"], "close": f["close"]}))
        if f["bar_of_day"] < 3 or f["bar_of_day"] > BARS_PER_DAY - 7:
            cl.append(_claim("b_session", "Entry falls in the noisy open/close window.", 0.3, {"bar_of_day": f["bar_of_day"]}))
        return Argument("Technical Bear", "bear", cl, None, f"{len(cl)} technical objections", rnd)

    def gates(self, facts, cand, bull, bear, truth, ctx):
        g = []
        if facts.get("insufficient"):
            return [{"name": "data_sufficient", "ok": False, "missing": True, "detail": f"Only {facts['n_bars']} bars; need 260."}]
        rr = truth.get("rr", 0)
        g.append({"name": "min_rr", "ok": rr >= 1.5, "detail": f"R:R {rr:.2f} (minimum 1.5)"})
        atr_pct = facts["atr14"] / facts["close"] * 100
        g.append({"name": "volatility_sane", "ok": 0.03 <= atr_pct <= 3.0, "detail": f"ATR is {atr_pct:.2f}% of price"})
        return g

    def evidence_for(self, key, df, ctx, cand, facts):
        out = {}
        if key in ("volume_confirm", "tiebreak", "more_support"):
            v = df["v"].values.astype(float)
            out["volume_confirm"] = {"rel_vol_3bar": float(v[-3:].mean() / v[-23:-3].mean())}
        if key in ("htf_confirm", "tiebreak", "more_support"):
            d = 1 if cand["side"] == "LONG" else -1
            out["htf_confirm"] = {"aligned": facts.get("htf_trend") == d}
        return out


# ============================================================ FUNDAMENTAL
EVENT_TYPES = ("earnings", "results", "board_meeting")


def _events(rec, ctx):
    """Events with `days_away` filled in from their date (relative to ctx['today'] or now)."""
    import datetime as _dt
    today = ctx.get("today") or _dt.date.today()
    out = []
    for e in (rec or {}).get("events", []):
        e = dict(e)
        if "days_away" not in e and e.get("date"):
            e["days_away"] = (_dt.date.fromisoformat(e["date"]) - today).days
        out.append(e)
    return out


GOOD = {"revenue_growth_yoy": (8, 0), "profit_growth_yoy": (10, 0), "roe": (15, 8), "roce": (15, 8)}


class FundamentalEngine(EngineBase):
    """Debates the candidate using company fundamentals. Placeholder data is
    never allowed to approve a trade: the engine ABSTAINS and says why."""
    name = "fundamental"
    approve_margin = 0.4

    def facts(self, df, ctx):
        rec = ctx.get("fundamentals")
        if not rec:
            return {"available": False, "reliable": False}
        f = {k: v for k, v in rec.items() if k != "events"}
        f["available"] = True
        f["reliable"] = rec.get("source") not in (None, "SAMPLE_PLACEHOLDER")
        pe, spe = rec.get("pe"), rec.get("sector_pe")
        f["pe_premium"] = round(pe / spe - 1, 4) if pe and spe else None
        f["events"] = _events(rec, ctx)
        return f

    def recompute(self, df, ctx, cand, facts):
        rec = (ctx.get("fundamentals") or {})
        t = {k: rec.get(k) for k in rec if k != "events"}
        pe, spe = rec.get("pe"), rec.get("sector_pe")
        t["pe_premium"] = round(pe / spe - 1, 4) if pe and spe else None
        near = [e["days_away"] for e in _events(rec, ctx) if e.get("type") in EVENT_TYPES and 0 <= e["days_away"] <= 2]
        t["event_days_away"] = min(near) if near else None
        return t

    @staticmethod
    def _signals(f):
        """(id, text, weight, evidence, stance +1 bullish / -1 bearish)"""
        s = []
        def add(cid, text, w, ev, st):
            if all(v is not None for v in ev.values()):
                s.append((cid, text, w, ev, st))
        for k, label in (("revenue_growth_yoy", "Revenue growth"), ("profit_growth_yoy", "Profit growth")):
            v = f.get(k)
            if v is not None:
                add(f"f_{k}", f"{label} {v:.1f}% YoY", 0.4, {k: v}, 1 if v >= GOOD[k][0] else -1 if v < GOOD[k][1] else 0)
        for k, label in (("roe", "ROE"), ("roce", "ROCE")):
            v = f.get(k)
            if v is not None:
                add(f"f_{k}", f"{label} {v:.1f}%", 0.35, {k: v}, 1 if v >= GOOD[k][0] else -1 if v < GOOD[k][1] else 0)
        if f.get("debt_to_equity") is not None:
            add("f_de", f"Debt/equity {f['debt_to_equity']:.2f}", 0.4, {"debt_to_equity": f["debt_to_equity"]},
                1 if f["debt_to_equity"] <= 0.5 else -1 if f["debt_to_equity"] > 1.2 else 0)
        if f.get("pe_premium") is not None:
            add("f_val", f"P/E is {f['pe_premium'] * 100:+.0f}% vs sector", 0.35, {"pe_premium": f["pe_premium"]},
                1 if f["pe_premium"] <= -0.05 else -1 if f["pe_premium"] >= 0.30 else 0)
        if f.get("operating_cash_flow_positive") is not None:
            add("f_ocf", "Operating cash flow " + ("positive" if f["operating_cash_flow_positive"] else "negative"), 0.4,
                {"operating_cash_flow_positive": f["operating_cash_flow_positive"]}, 1 if f["operating_cash_flow_positive"] else -1)
        if f.get("promoter_holding_change_qoq") is not None:
            x = f["promoter_holding_change_qoq"]
            add("f_promoter", f"Promoter holding changed {x:+.2f} pts QoQ", 0.3, {"promoter_holding_change_qoq": x},
                1 if x > 0.25 else -1 if x < -0.5 else 0)
        return s

    def bull(self, facts, cand, extra, rnd, prev_bear=None):
        d = 1 if cand["side"] == "LONG" else -1
        cl = [_claim(cid, f"{t} supports a {cand['side']}.", w, ev) for cid, t, w, ev, st in self._signals(facts) if st * d > 0]
        p = 0.5 + 0.3 * math.tanh(sum(c.weight for c in cl) - 1.0)
        return Argument("Fundamental Bull", "bull", cl, round(p, 3), f"{len(cl)} fundamental positives for the trade", rnd)

    def bear(self, facts, cand, bull, extra, rnd):
        d = 1 if cand["side"] == "LONG" else -1
        cl = [_claim("b" + cid, f"{t} argues against a {cand['side']}.", w, ev) for cid, t, w, ev, st in self._signals(facts) if st * d < 0]
        near = [e for e in facts.get("events", []) if e.get("type") in EVENT_TYPES and 0 <= e["days_away"] <= 2]
        if near:      # event risk inside the next 2 days
            e0 = min(near, key=lambda e: e["days_away"])
            cl.append(Claim("b_event", f"{e0['type']} due in {e0['days_away']} day(s): gap risk can jump the stop.", 0.9,
                            {"event_days_away": e0["days_away"]}))
        return Argument("Fundamental Bear", "bear", cl, None, f"{len(cl)} fundamental risks", rnd)

    def gates(self, facts, cand, bull, bear, truth, ctx):
        if not facts.get("available"):
            return [{"name": "fundamentals_available", "ok": False, "missing": True, "detail": "No fundamentals for this symbol."}]
        return []

    def run(self, symbol, df, ctx):
        out = super().run(symbol, df, ctx)
        f = out["facts"]
        out["reliable"] = bool(f.get("reliable"))
        out["abstain"] = not out["reliable"]
        if out["abstain"]:
            why = "No fundamentals available." if not f.get("available") else \
                  "Fundamentals are SAMPLE_PLACEHOLDER data (random numbers); they cannot support or block a trade. Import real data."
            out["verdict"]["rationale"].insert(0, "ABSTAIN: " + why)
        return out



# ============================================================ QUANT
class QuantEngine(EngineBase):
    name = "quant"
    approve_margin = 0.45
    TOL = {"mc_p_target": 0.05, "mc_ev_R": 0.15, "hist_mean_bps": 3.0}

    # ---------------------------------------------------------- maths
    @staticmethod
    def sigma_bar(c, lam=0.94):
        r = np.diff(np.log(c[-500:]))
        var = float(np.var(r[:50])) if len(r) >= 50 else float(np.var(r))
        for x in r:
            var = lam * var + (1 - lam) * x * x
        return math.sqrt(var)

    @staticmethod
    def cost_R(cand, qty=200, slippage_bps=5.0):
        e = cand["entry"]
        legs = compute_costs("BUY", qty, e, "MIS")["total"] + compute_costs("SELL", qty, e, "MIS")["total"]
        return (legs + qty * e * 2 * slippage_bps / 1e4) / (qty * cand["risk"])

    @staticmethod
    def monte_carlo(c, cand, horizon, n=4000, seed=1, drift=0.0):
        """Bootstrap the last 500 returns, rescale to the current EWMA volatility, and walk
        `horizon` bars. Returns P(target first), P(stop first) and mean outcome in R."""
        rng = np.random.default_rng(seed)
        r = np.diff(np.log(c[-500:]))
        r = (r - r.mean()) / (r.std() or 1.0) * QuantEngine.sigma_bar(c)
        d = 1 if cand["side"] == "LONG" else -1
        steps = rng.choice(r, size=(n, horizon)) + d * drift        # drift > 0 means in the trade's favour
        paths = cand["entry"] * np.exp(np.cumsum(steps, axis=1))
        tgt = (paths >= cand["target"]) if d > 0 else (paths <= cand["target"])
        stp = (paths <= cand["stop"]) if d > 0 else (paths >= cand["stop"])
        BIG = horizon + 1
        t_hit = np.where(tgt.any(1), tgt.argmax(1), BIG)
        s_hit = np.where(stp.any(1), stp.argmax(1), BIG)
        win, loss = t_hit < s_hit, s_hit <= t_hit
        loss &= s_hit < BIG
        flat = ~(win | loss)
        R = np.where(win, cand["rr"], np.where(loss, -1.0, d * (paths[:, -1] - cand["entry"]) / cand["risk"]))
        return {"p_target": float(win.mean()), "p_stop": float(loss.mean()), "p_flat": float(flat.mean()), "ev_R_gross": float(R.mean())}

    @staticmethod
    def trend_t(c, n=60):
        y = np.log(c[-n:])
        x = np.arange(n, dtype=float)
        xm, ym = x.mean(), y.mean()
        b = ((x - xm) * (y - ym)).sum() / ((x - xm) ** 2).sum()
        res = y - (ym + b * (x - xm))
        se = math.sqrt((res ** 2).sum() / (n - 2) / ((x - xm) ** 2).sum())
        return float(b / se) if se > 0 else 0.0

    @staticmethod
    def vol_pct(h, l, c):
        a = _np_atr(h, l, c) / c
        a = a[~np.isnan(a)]
        return float((a < a[-1]).mean())

    @staticmethod
    def hist_edge(c, d, sigma, lookahead=12, back=60):
        """Forward `lookahead`-bar returns (in trade direction) after past bars whose trailing
        `back`-bar move was strong in the same direction. Only uses data up to now."""
        n = len(c)
        idx = np.arange(back, n - lookahead)
        ret_b = c[idx] / c[idx - back] - 1
        fwd = (c[idx + lookahead] / c[idx] - 1) * d
        m = (np.sign(ret_b) == d) & (np.abs(ret_b) > sigma * math.sqrt(back))
        x = fwd[m]
        if len(x) < 2:
            return {"n": int(len(x)), "n_eff": 0.0, "mean_bps": 0.0, "win": 0.0, "t": 0.0}
        sd = x.std(ddof=1)
        n_eff = len(x) / lookahead          # forward windows overlap, so independent samples ~ n / lookahead
        return {"n": int(len(x)), "n_eff": round(n_eff, 1), "mean_bps": float(x.mean() * 1e4), "win": float((x > 0).mean()),
                "t": float(x.mean() / (sd / math.sqrt(n_eff))) if sd > 0 else 0.0}

    @staticmethod
    def edge_drift(hist, lookahead=12):
        """Per-bar drift in the trade's favour, only when the analogue evidence is solid; shrunk by half."""
        if hist["n_eff"] >= 8 and hist["t"] >= 1.5 and hist["mean_bps"] > 0:
            return 0.5 * hist["mean_bps"] / 1e4 / lookahead
        return 0.0

    def _horizon(self, df):
        return int(max(5, min(BARS_PER_DAY - 1 - _bar_idx(df), 40)))

    # ---------------------------------------------------------- facts / truth
    def facts(self, df, ctx):
        n = len(df)
        if n < 300:
            return {"insufficient": True, "n_bars": n}
        c, h, l = (df[k].values.astype(float) for k in ("c", "h", "l"))
        cand = ctx.get("candidate")
        f = {"n_bars": n, "sigma_bar": round(self.sigma_bar(c), 6), "vol_pct": round(self.vol_pct(h, l, c), 3)}
        if cand:
            d = 1 if cand["side"] == "LONG" else -1
            hist = self.hist_edge(c, d, self.sigma_bar(c))
            drift = self.edge_drift(hist)
            mc = self.monte_carlo(c, cand, self._horizon(df), seed=1, drift=drift)
            cr = self.cost_R(cand, slippage_bps=ctx.get("slippage_bps", 5.0))
            f.update({"horizon": self._horizon(df), "mc_p_target": round(mc["p_target"], 4), "mc_p_stop": round(mc["p_stop"], 4),
                      "mc_p_flat": round(mc["p_flat"], 4), "cost_R": round(cr, 4), "mc_ev_R": round(mc["ev_R_gross"] - cr, 4),
                      "trend_t": round(self.trend_t(c) * 1.0, 3), "p_zero_drift": round(1 / (1 + cand["rr"]), 4),
                      "hist": hist, "mc_drift_bps_per_bar": round(drift * 1e4, 3), "dir": d})
            f["kelly"] = round(max(0.0, f["mc_p_target"] - (f["mc_p_stop"] + 0.0) / cand["rr"]), 4)
        return f

    def recompute(self, df, ctx, cand, facts):
        if facts.get("insufficient") or not cand:
            return {}
        c, h, l = (df[k].values.astype(float) for k in ("c", "h", "l"))
        hist = self.hist_edge(c, 1 if cand["side"] == "LONG" else -1, self.sigma_bar(c))
        mc = self.monte_carlo(c, cand, self._horizon(df), n=6000, seed=977, drift=self.edge_drift(hist))   # new seed and size
        cr = self.cost_R(cand, slippage_bps=ctx.get("slippage_bps", 5.0))
        return {"sigma_bar": round(self.sigma_bar(c), 6), "vol_pct": round(self.vol_pct(h, l, c), 3),
                "mc_p_target": mc["p_target"], "mc_ev_R": mc["ev_R_gross"] - cr, "cost_R": round(cr, 4),
                "trend_t": round(self.trend_t(c), 3), "p_zero_drift": round(1 / (1 + cand["rr"]), 4),
                "hist_n": hist["n"], "hist_mean_bps": round(hist["mean_bps"], 2)}

    def verify(self, arg, truth):
        for cl in arg.claims:
            if not cl.evidence:
                cl.status, cl.note = "unverifiable", "no numeric evidence cited"
                continue
            checked = [k for k in cl.evidence if k in truth]
            bad = []
            for k in checked:
                if k in self.TOL:
                    if abs(float(cl.evidence[k]) - float(truth[k])) > self.TOL[k]:
                        bad.append(k)
                elif not _close(cl.evidence[k], truth[k]):
                    bad.append(k)
            if bad:
                cl.status = "incorrect"
                cl.note = "; ".join(f"{k}: cited {cl.evidence[k]} vs recomputed {truth[k]}" for k in bad)
            elif checked:
                cl.status = "verified"
            else:
                cl.status, cl.note = "unverifiable", "judge has no independent source for this metric"

    # ---------------------------------------------------------- agents
    def bull(self, facts, cand, extra, rnd, prev_bear=None):
        if facts.get("insufficient"):
            return Argument("Quant Bull", "bull", [], None, "not enough bars", rnd)
        f, d = facts, facts["dir"]
        cl = []
        if f["mc_ev_R"] > 0.15:
            cl.append(_claim("q_ev", f"Monte Carlo expected value is {f['mc_ev_R']:+.2f}R after costs and slippage.", 0.6, {"mc_ev_R": f["mc_ev_R"]}))
        if f["mc_p_target"] > f["p_zero_drift"] + 0.03:
            cl.append(_claim("q_prob", f"Target-first probability {f['mc_p_target']:.0%} beats the zero-drift baseline {f['p_zero_drift']:.0%}.", 0.45,
                             {"mc_p_target": f["mc_p_target"], "p_zero_drift": f["p_zero_drift"]}))
        if f["trend_t"] * d >= 2.0:
            cl.append(_claim("q_trend", f"Trend regression t-stat {f['trend_t']:+.1f} is significant in the trade direction.", 0.4, {"trend_t": f["trend_t"]}))
        h = f["hist"]
        if h["n_eff"] >= 8 and h["mean_bps"] > 0 and h["t"] >= 1.5:
            cl.append(_claim("q_hist", f"Similar past setups: {h['n']} overlapping samples (~{h['n_eff']:.0f} independent), {h['win']:.0%} positive, mean {h['mean_bps']:+.1f} bps, t={h['t']:.1f}.", 0.4,
                             {"hist_n": h["n"], "hist_mean_bps": round(h["mean_bps"], 2)}))
        st = (extra.get("strategy_stats") or {})
        if st.get("trades", 0) >= 30 and st.get("expectancy_R", 0) > 0:
            cl.append(Claim("q_strategy", f"Validated strategy expectancy {st['expectancy_R']:+.2f}R over {st['trades']} trades.", 0.35, {}))
        p = max(0.05, min(0.95, f["mc_p_target"]))
        return Argument("Quant Bull", "bull", cl, round(p, 3), f"{len(cl)} quantitative supports", rnd)

    def bear(self, facts, cand, bull, extra, rnd):
        if facts.get("insufficient"):
            return Argument("Quant Bear", "bear", [], None, "not enough bars", rnd)
        f, d = facts, facts["dir"]
        cl = []
        if f["mc_ev_R"] <= 0.05:
            cl.append(_claim("qb_ev", f"Monte Carlo expected value only {f['mc_ev_R']:+.2f}R after costs.", 0.8, {"mc_ev_R": f["mc_ev_R"]}))
        if f["mc_p_target"] < f["p_zero_drift"]:
            cl.append(_claim("qb_prob", f"Target-first probability {f['mc_p_target']:.0%} is below the zero-drift baseline.", 0.45,
                             {"mc_p_target": f["mc_p_target"], "p_zero_drift": f["p_zero_drift"]}))
        if f["trend_t"] * d <= -2.0:
            cl.append(_claim("qb_trend", f"Trend regression t-stat {f['trend_t']:+.1f} is significant AGAINST the trade.", 0.5, {"trend_t": f["trend_t"]}))
        if f["vol_pct"] >= 0.92:
            cl.append(_claim("qb_vol", f"Volatility at the {f['vol_pct']:.0%} percentile: stops are more likely to be gapped or whipsawed.", 0.4, {"vol_pct": f["vol_pct"]}))
        if f["cost_R"] > 0.25:
            cl.append(_claim("qb_cost", f"Round-trip costs eat {f['cost_R']:.2f}R.", 0.5, {"cost_R": f["cost_R"]}))
        h = f["hist"]
        if h["n_eff"] < 8:
            cl.append(_claim("qb_hist_n", f"Only ~{h['n_eff']:.0f} independent historical analogues: no statistical evidence of an edge.", 0.3, {"hist_n": h["n"]}))
        elif h["mean_bps"] < 0:
            cl.append(_claim("qb_hist", f"Similar past setups lost on average ({h['mean_bps']:+.1f} bps over {h['n']} samples).", 0.45,
                             {"hist_n": h["n"], "hist_mean_bps": round(h["mean_bps"], 2)}))
        st = (extra.get("strategy_stats") or {})
        if st.get("trades", 0) >= 30 and st.get("expectancy_R", 0) <= 0:
            cl.append(Claim("qb_strategy", f"Strategy expectancy is {st['expectancy_R']:+.2f}R over {st['trades']} trades.", 0.6, {}))
        dd = (extra.get("bootstrap") or {})
        if dd.get("max_dd_p95_pct", 0) > 15:
            cl.append(Claim("qb_dd", f"Bootstrapped 95th-percentile drawdown is {dd['max_dd_p95_pct']:.0f}%.", 0.5, {}))
        return Argument("Quant Bear", "bear", cl, None, f"{len(cl)} quantitative objections", rnd)

    def gates(self, facts, cand, bull, bear, truth, ctx):
        if facts.get("insufficient"):
            return [{"name": "data_sufficient", "ok": False, "missing": True, "detail": f"Only {facts['n_bars']} bars; need 300."}]
        g = [{"name": "positive_expected_value", "ok": truth["mc_ev_R"] > 0.05, "detail": f"EV {truth['mc_ev_R']:+.2f}R (verified re-run)"}]
        size = ctx.get("size")
        if size is not None:
            g.append({"name": "position_size_feasible", "ok": size >= 1, "detail": f"max quantity under risk limits = {size}"})
        return g

    def evidence_for(self, key, df, ctx, cand, facts):
        out = {}
        if ctx.get("strategy_stats"):
            out["strategy_stats"] = ctx["strategy_stats"]
        if ctx.get("strategy_pnl") and len(ctx["strategy_pnl"]) >= 20:
            from .backtest import bootstrap_paths
            out["bootstrap"] = bootstrap_paths(ctx["strategy_pnl"], ctx.get("capital", 1_000_000.0), 1000)
        return out

    def initial_extra(self, df, ctx, cand, facts):
        return self.evidence_for("", df, ctx, cand, facts)

