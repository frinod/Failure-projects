"""Pattern & level knowledge library: 26 candlestick patterns, chart patterns, support/resistance, Fibonacci, pivots.

Candlestick detectors are vectorised over arrays shaped [..., T] (any number of stocks x bars) and only use bars <= t
(no look-ahead). Swing pivots need k bars to the right to be confirmed, so they are only used k bars later.
Every pattern carries its textbook meaning AND a `prior` reliability; the platform multiplies that by the edge it actually
MEASURES on the loaded data (see screener.measure_pattern_edge) - on random data that measured edge is ~0, and says so.
"""
from __future__ import annotations
import numpy as np

# name -> (bias, kind, prior reliability 0..1, description)
KNOWLEDGE = {
    "Doji": (0, "indecision", .2, "Open ~ close: buyers and sellers balanced; matters after a strong move."),
    "Dragonfly Doji": (1, "reversal", .4, "Long lower shadow, close at the high: sellers rejected after a decline."),
    "Gravestone Doji": (-1, "reversal", .4, "Long upper shadow, close at the low: buyers rejected after a rally."),
    "Hammer": (1, "reversal", .5, "Small body on top, long lower shadow after a decline: sellers failed to hold lows."),
    "Hanging Man": (-1, "reversal", .4, "Hammer shape after an advance: first warning that buyers are tiring."),
    "Inverted Hammer": (1, "reversal", .4, "Long upper shadow after a decline: buyers are testing higher."),
    "Shooting Star": (-1, "reversal", .5, "Long upper shadow after an advance: rally rejected."),
    "Bullish Marubozu": (1, "continuation", .5, "Full-body green candle, almost no shadows: buyers in control all session."),
    "Bearish Marubozu": (-1, "continuation", .5, "Full-body red candle, almost no shadows: sellers in control all session."),
    "Spinning Top": (0, "indecision", .15, "Small body, shadows both sides: indecision."),
    "Bullish Engulfing": (1, "reversal", .6, "Green body fully engulfs the prior red body after a decline."),
    "Bearish Engulfing": (-1, "reversal", .6, "Red body fully engulfs the prior green body after an advance."),
    "Bullish Harami": (1, "reversal", .35, "Small green body inside a prior large red body: selling pressure fading."),
    "Bearish Harami": (-1, "reversal", .35, "Small red body inside a prior large green body: buying pressure fading."),
    "Piercing Line": (1, "reversal", .5, "Opens lower, closes above the midpoint of the prior red candle."),
    "Dark Cloud Cover": (-1, "reversal", .5, "Opens higher, closes below the midpoint of the prior green candle."),
    "Tweezer Bottom": (1, "reversal", .45, "Two candles with matching lows after a decline: support held twice."),
    "Tweezer Top": (-1, "reversal", .45, "Two candles with matching highs after an advance: resistance held twice."),
    "Morning Star": (1, "reversal", .65, "Red candle, small-bodied star, then a green candle closing above the red's midpoint."),
    "Evening Star": (-1, "reversal", .65, "Green candle, small-bodied star, then a red candle closing below the green's midpoint."),
    "Three White Soldiers": (1, "continuation", .6, "Three rising green candles, each opening inside the prior body."),
    "Three Black Crows": (-1, "continuation", .6, "Three falling red candles, each opening inside the prior body."),
    "Three Inside Up": (1, "reversal", .55, "Bullish harami confirmed by a close above the first candle's open."),
    "Three Inside Down": (-1, "reversal", .55, "Bearish harami confirmed by a close below the first candle's open."),
    "Bullish Kicker": (1, "reversal", .6, "Red candle followed by a gap-up green candle opening above the prior open."),
    "Bearish Kicker": (-1, "reversal", .6, "Green candle followed by a gap-down red candle opening below the prior open."),
}
CHART_KNOWLEDGE = {
    "Double Top": (-1, "Two similar swing highs, confirmed when price closes below the valley between them."),
    "Double Bottom": (1, "Two similar swing lows, confirmed when price closes above the peak between them."),
    "Head & Shoulders": (-1, "Three peaks, the middle one highest; confirmed by a close below the neckline."),
    "Inverse Head & Shoulders": (1, "Three troughs, the middle one lowest; confirmed by a close above the neckline."),
    "Ascending Triangle": (1, "Flat resistance with rising lows: pressure building upward."),
    "Descending Triangle": (-1, "Flat support with falling highs: pressure building downward."),
    "Symmetrical Triangle": (0, "Converging highs and lows: breakout direction decides."),
    "Range Breakout": (1, "Close above the prior N-bar high on above-average volume."),
    "Range Breakdown": (-1, "Close below the prior N-bar low on above-average volume."),
    "Uptrend (HH+HL)": (1, "Higher highs and higher lows."),
    "Downtrend (LH+LL)": (-1, "Lower highs and lower lows."),
}


def _sh(x, k):
    """Value k bars ago along the last axis (NaN-padded)."""
    out = np.full(x.shape, np.nan, dtype=float)
    if k < x.shape[-1]:
        out[..., k:] = x[..., :x.shape[-1] - k]
    return out


def candle_patterns(o, h, l, c, trend_n: int = 5) -> dict:
    """-> {pattern name: bool array same shape as c}. Reversal patterns require a matching prior trend."""
    o, h, l, c = (np.asarray(a, dtype=float) for a in (o, h, l, c))
    body, rng = np.abs(c - o), np.maximum(h - l, 1e-12)
    top, bot = np.maximum(o, c), np.minimum(o, c)
    up, lw = h - top, bot - l
    green, red = c > o, c < o
    o1, h1, l1, c1 = (_sh(a, 1) for a in (o, h, l, c))
    o2, h2, l2, c2 = (_sh(a, 2) for a in (o, h, l, c))
    b1, b2 = np.abs(c1 - o1), np.abs(c2 - o2)
    r1 = np.maximum(h1 - l1, 1e-12)
    top1, bot1 = np.maximum(o1, c1), np.minimum(o1, c1)
    with np.errstate(invalid="ignore"):
        down = _sh(c, 1) < _sh(c, 1 + trend_n)          # prior downtrend (measured up to the previous bar)
        upt = _sh(c, 1) > _sh(c, 1 + trend_n)
        doji = body <= 0.1 * rng
        hammer_shape = (lw >= 2 * body) & (up <= np.maximum(0.3 * body, 0.1 * rng)) & (body >= 0.03 * rng) & (bot >= l + 0.55 * rng)
        star_shape = (up >= 2 * body) & (lw <= np.maximum(0.3 * body, 0.1 * rng)) & (body >= 0.03 * rng) & (top <= h - 0.55 * rng)
        P = {}
        P["Doji"] = doji
        P["Dragonfly Doji"] = doji & (up <= 0.1 * rng) & (lw >= 0.6 * rng) & down
        P["Gravestone Doji"] = doji & (lw <= 0.1 * rng) & (up >= 0.6 * rng) & upt
        P["Hammer"] = hammer_shape & down
        P["Hanging Man"] = hammer_shape & upt
        P["Inverted Hammer"] = star_shape & down
        P["Shooting Star"] = star_shape & upt
        P["Bullish Marubozu"] = green & (body >= 0.9 * rng)
        P["Bearish Marubozu"] = red & (body >= 0.9 * rng)
        P["Spinning Top"] = (body <= 0.3 * rng) & (body > 0.1 * rng) & (up >= body) & (lw >= body)
        P["Bullish Engulfing"] = (c1 < o1) & green & (o <= c1) & (c >= o1) & (body > b1) & down
        P["Bearish Engulfing"] = (c1 > o1) & red & (o >= c1) & (c <= o1) & (body > b1) & upt
        P["Bullish Harami"] = (c1 < o1) & (b1 >= 0.6 * r1) & green & (o >= c1) & (c <= o1) & (body < b1) & down
        P["Bearish Harami"] = (c1 > o1) & (b1 >= 0.6 * r1) & red & (o <= c1) & (c >= o1) & (body < b1) & upt
        P["Piercing Line"] = (c1 < o1) & (b1 >= 0.5 * r1) & green & (o < c1) & \
            (c > (o1 + c1) / 2) & (c < o1) & down
        P["Dark Cloud Cover"] = (c1 > o1) & (b1 >= 0.5 * r1) & red & (o > c1) & (c < (o1 + c1) / 2) & (c > o1) & upt
        tol = 0.1 * np.maximum(rng, r1)
        P["Tweezer Bottom"] = (c1 < o1) & green & (np.abs(l - l1) <= tol) & down
        P["Tweezer Top"] = (c1 > o1) & red & (np.abs(h - h1) <= tol) & upt
        down2 = _sh(c, 2) < _sh(c, 2 + trend_n)
        up2 = _sh(c, 2) > _sh(c, 2 + trend_n)
        P["Morning Star"] = (c2 < o2) & (b2 >= 0.5 * np.maximum(h2 - l2, 1e-12)) & (b1 <= 0.35 * b2) & (top1 < c2 + 0.25 * b2) & green & (c > (o2 + c2) / 2) & down2
        P["Evening Star"] = (c2 > o2) & (b2 >= 0.5 * np.maximum(h2 - l2, 1e-12)) & (b1 <= 0.35 * b2) & (bot1 > c2 - 0.25 * b2) & red & (c < (o2 + c2) / 2) & up2
        P["Three White Soldiers"] = green & (c1 > o1) & (c2 > o2) & (c > c1) & (c1 > c2) & (o > o1) & (o < c1) & (o1 > o2) & (o1 < c2) & \
            (body >= 0.5 * rng) & (b1 >= 0.5 * r1) & (up <= 0.3 * body)
        P["Three Black Crows"] = red & (c1 < o1) & (c2 < o2) & (c < c1) & (c1 < c2) & (o < o1) & (o > c1) & (o1 < o2) & (o1 > c2) & \
            (body >= 0.5 * rng) & (b1 >= 0.5 * r1) & (lw <= 0.3 * body)
        # harami on bars t-2 / t-1 then confirmation on t
        bh = (c2 < o2) & (c1 > o1) & (o1 >= c2) & (c1 <= o2) & (b1 < b2) & down2
        P["Three Inside Up"] = bh & green & (c > o2)
        beh = (c2 > o2) & (c1 < o1) & (o1 <= c2) & (c1 >= o2) & (b1 < b2) & up2
        P["Three Inside Down"] = beh & red & (c < o2)
        P["Bullish Kicker"] = (c1 < o1) & green & (o > o1) & (body >= 0.5 * rng) & (b1 >= 0.5 * r1)
        P["Bearish Kicker"] = (c1 > o1) & red & (o < o1) & (body >= 0.5 * rng) & (b1 >= 0.5 * r1)
    return {k: np.nan_to_num(v, nan=0).astype(bool) if v.dtype != bool else v for k, v in P.items()}


def detect_last(o, h, l, c) -> list[dict]:
    """Patterns present on the LAST bar of one series."""
    P = candle_patterns(np.asarray(o)[None, -12:], np.asarray(h)[None, -12:], np.asarray(l)[None, -12:], np.asarray(c)[None, -12:])
    return [{"pattern": k, "bias": KNOWLEDGE[k][0], "kind": KNOWLEDGE[k][1], "prior": KNOWLEDGE[k][2], "desc": KNOWLEDGE[k][3]}
            for k, v in P.items() if v[0, -1]]


def scan_series(o, h, l, c) -> list[dict]:
    """Every pattern occurrence across a whole series (for chart annotation)."""
    P = candle_patterns(np.asarray(o)[None], np.asarray(h)[None], np.asarray(l)[None], np.asarray(c)[None])
    out = []
    for k, v in P.items():
        for i in np.flatnonzero(v[0]):
            out.append({"i": int(i), "pattern": k, "bias": KNOWLEDGE[k][0]})
    return sorted(out, key=lambda x: x["i"])


# ------------------------------------------------------------------ swings, S/R, Fibonacci, pivots
def swings(h, l, k: int = 3):
    """Fractal pivots confirmed k bars later. Returns (high_idx, low_idx); an index i is only usable from bar i+k on."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    hi, lo = [], []
    for i in range(k, len(h) - k):
        w = slice(i - k, i + k + 1)
        if h[i] == h[w].max() and (h[i] > h[i - k:i]).all() and (h[i] >= h[i + 1:i + k + 1]).all():
            hi.append(i)
        if l[i] == l[w].min() and (l[i] < l[i - k:i]).all() and (l[i] <= l[i + 1:i + k + 1]).all():
            lo.append(i)
    return hi, lo


def atr_last(h, l, c, n=14):
    h, l, c = (np.asarray(a, float) for a in (h, l, c))
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    return float(tr[-n:].mean()) if len(tr) else 0.0


def sr_levels(h, l, c, lookback: int = 150, k: int = 3, tol_atr: float = 0.6, max_levels: int = 8) -> list[dict]:
    """Cluster confirmed swing prices into support/resistance zones. strength = number of touches (+ recency)."""
    h, l, c = (np.asarray(a, float)[-lookback:] for a in (h, l, c))
    hi, lo = swings(h, l, k)
    tol = max(tol_atr * atr_last(h, l, c), 1e-9)
    pts = sorted([(h[i], i, "H") for i in hi] + [(l[i], i, "L") for i in lo])
    zones = []
    for p, i, t in pts:
        if zones and abs(p - np.mean([x[0] for x in zones[-1]])) <= tol:
            zones[-1].append((p, i, t))
        else:
            zones.append([(p, i, t)])
    last, out = float(c[-1]), []
    for z in zones:
        price = float(np.mean([x[0] for x in z]))
        rec = float(np.mean([x[1] for x in z])) / max(len(c), 1)
        out.append({"price": round(price, 4), "touches": len(z), "strength": round(len(z) + rec, 2), "type": "support" if price < last else "resistance",
                    "lo": round(min(x[0] for x in z), 4), "hi": round(max(x[0] for x in z), 4)})
    out.sort(key=lambda z: -z["strength"])
    return sorted(out[:max_levels], key=lambda z: z["price"])


def nearest_levels(levels: list[dict], price: float):
    sup = [z for z in levels if z["price"] < price]
    res = [z for z in levels if z["price"] > price]
    return (max(sup, key=lambda z: z["price"]) if sup else None, min(res, key=lambda z: z["price"]) if res else None)


def fibonacci(h, l, lookback: int = 120, k: int = 3) -> dict | None:
    """Retracement/extension levels of the most recent major swing in the lookback window."""
    h, l = np.asarray(h, float)[-lookback:], np.asarray(l, float)[-lookback:]
    hi, lo = swings(h, l, k)
    if not hi or not lo:
        return None
    ih, il = max(hi, key=lambda i: h[i]), min(lo, key=lambda i: l[i])
    up = il < ih
    a, b = (l[il], h[ih]) if up else (h[ih], l[il])
    d = b - a
    ratios = {"0.236": .236, "0.382": .382, "0.5": .5, "0.618": .618, "0.786": .786}
    lv = {k_: round(b - d * r, 4) for k_, r in ratios.items()}
    ext = {"1.272": round(b + d * .272, 4), "1.618": round(b + d * .618, 4)}
    return {"direction": "up" if up else "down", "swing_from": round(float(a), 4), "swing_to": round(float(b), 4), "retracements": lv, "extensions": ext}


def pivots_classic(h, l, c) -> dict:
    p = (h + l + c) / 3
    return {"P": p, "R1": 2 * p - l, "S1": 2 * p - h, "R2": p + (h - l), "S2": p - (h - l), "R3": h + 2 * (p - l), "S3": l - 2 * (h - p)}


def pivots_camarilla(h, l, c) -> dict:
    r = h - l
    return {"R4": c + r * 1.1 / 2, "R3": c + r * 1.1 / 4, "R2": c + r * 1.1 / 6, "R1": c + r * 1.1 / 12,
            "S1": c - r * 1.1 / 12, "S2": c - r * 1.1 / 6, "S3": c - r * 1.1 / 4, "S4": c - r * 1.1 / 2}


# ------------------------------------------------------------------ chart patterns
def chart_patterns(o, h, l, c, v=None, k: int = 3, lookback: int = 120) -> list[dict]:
    h, l, c = (np.asarray(a, float)[-lookback:] for a in (h, l, c))
    v = None if v is None else np.asarray(v, float)[-lookback:]
    n, last = len(c), float(c[-1])
    hi, lo = swings(h, l, k)
    hi = [i for i in hi if i <= n - 1 - k]
    lo = [i for i in lo if i <= n - 1 - k]
    out = []

    def add(name, **kw):
        out.append({"pattern": name, "bias": CHART_KNOWLEDGE[name][0], "desc": CHART_KNOWLEDGE[name][1], **kw})
    if len(hi) >= 2:
        a, b = hi[-2], hi[-1]
        if abs(h[a] - h[b]) / h[a] <= 0.015 and b - a >= 5:
            valley = float(l[a:b + 1].min())
            if (h[a] - valley) / h[a] >= 0.02:
                add("Double Top", level=round(valley, 4), confirmed=bool(last < valley), target=round(valley - (h[b] - valley), 4))
    if len(lo) >= 2:
        a, b = lo[-2], lo[-1]
        if abs(l[a] - l[b]) / l[a] <= 0.015 and b - a >= 5:
            peak = float(h[a:b + 1].max())
            if (peak - l[a]) / l[a] >= 0.02:
                add("Double Bottom", level=round(peak, 4), confirmed=bool(last > peak), target=round(peak + (peak - l[b]), 4))
    if len(hi) >= 3:
        a, b, d = hi[-3:]
        if h[b] > max(h[a], h[d]) * 1.02 and abs(h[a] - h[d]) / h[b] <= 0.04:
            neck = float(min(l[a:b + 1].min(), l[b:d + 1].min()))
            add("Head & Shoulders", level=round(neck, 4), confirmed=bool(last < neck), target=round(neck - (h[b] - neck), 4))
    if len(lo) >= 3:
        a, b, d = lo[-3:]
        if l[b] < min(l[a], l[d]) * 0.98 and abs(l[a] - l[d]) / max(l[b], 1e-9) <= 0.04:
            neck = float(max(h[a:b + 1].max(), h[b:d + 1].max()))
            add("Inverse Head & Shoulders", level=round(neck, 4), confirmed=bool(last > neck), target=round(neck + (neck - l[b]), 4))
    if len(hi) >= 3 and len(lo) >= 3:
        xs_h, xs_l = np.array(hi[-3:]), np.array(lo[-3:])
        sh = np.polyfit(xs_h, h[xs_h], 1)[0] / max(np.mean(h[xs_h]), 1e-9) * 100
        sl = np.polyfit(xs_l, l[xs_l], 1)[0] / max(np.mean(l[xs_l]), 1e-9) * 100
        if abs(sh) < 0.03 and sl > 0.05:
            add("Ascending Triangle", resistance=round(float(h[xs_h].mean()), 4))
        elif abs(sl) < 0.03 and sh < -0.05:
            add("Descending Triangle", support=round(float(l[xs_l].mean()), 4))
        elif sh < -0.05 and sl > 0.05:
            add("Symmetrical Triangle")
    if n >= 22:
        prior_hi, prior_lo = float(h[-21:-1].max()), float(l[-21:-1].min())
        vol_ok = True if v is None else bool(v[-1] >= 1.5 * np.mean(v[-21:-1]))
        if last > prior_hi and vol_ok:
            add("Range Breakout", level=round(prior_hi, 4), volume_confirmed=v is not None)
        if last < prior_lo and vol_ok:
            add("Range Breakdown", level=round(prior_lo, 4), volume_confirmed=v is not None)
    if len(hi) >= 2 and len(lo) >= 2:
        if h[hi[-1]] > h[hi[-2]] and l[lo[-1]] > l[lo[-2]]:
            add("Uptrend (HH+HL)")
        elif h[hi[-1]] < h[hi[-2]] and l[lo[-1]] < l[lo[-2]]:
            add("Downtrend (LH+LL)")
    return out
