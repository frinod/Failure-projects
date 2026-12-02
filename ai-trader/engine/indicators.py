"""Technical indicators (pandas/numpy). All functions take a DataFrame with
columns o, h, l, c, v and return Series/DataFrames aligned to its index."""
import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def macd(s: pd.Series, fast=12, slow=26, signal=9) -> pd.DataFrame:
    line = ema(s, fast) - ema(s, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(s: pd.Series, n=20, k=2.0) -> pd.DataFrame:
    mid = sma(s, n)
    sd = s.rolling(n).std(ddof=0)
    return pd.DataFrame({"mid": mid, "upper": mid + k * sd, "lower": mid - k * sd})


def true_range(df: pd.DataFrame) -> pd.Series:
    pc = df["c"].shift()
    return pd.concat([df["h"] - df["l"], (df["h"] - pc).abs(), (df["l"] - pc).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n=14) -> pd.Series:
    return true_range(df).ewm(alpha=1 / n, adjust=False).mean()


def vwap(df: pd.DataFrame) -> pd.Series:
    """Cumulative VWAP over the supplied window, with the session reset at
    each IST calendar day when a 't' column (epoch seconds) is present."""
    tp = (df["h"] + df["l"] + df["c"]) / 3
    pv = tp * df["v"]
    if "t" in df:
        day = pd.to_datetime(df["t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.date
        return pv.groupby(day).cumsum() / df["v"].groupby(day).cumsum().replace(0, np.nan)
    return pv.cumsum() / df["v"].cumsum().replace(0, np.nan)


def supertrend(df: pd.DataFrame, n=10, mult=3.0) -> pd.DataFrame:
    a = atr(df, n).values
    hl2 = ((df["h"] + df["l"]) / 2).values
    c = df["c"].values
    ub, lb = hl2 + mult * a, hl2 - mult * a
    fu, fl = ub.copy(), lb.copy()
    st = np.full(len(df), np.nan)
    direction = np.ones(len(df), dtype=int)
    for i in range(1, len(df)):
        if np.isnan(a[i]):
            continue
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        if direction[i - 1] == 1:
            direction[i] = -1 if c[i] < fl[i] else 1
        else:
            direction[i] = 1 if c[i] > fu[i] else -1
        st[i] = fl[i] if direction[i] == 1 else fu[i]
    return pd.DataFrame({"supertrend": st, "direction": direction}, index=df.index)


def adx(df: pd.DataFrame, n=14) -> pd.Series:
    up, dn = df["h"].diff(), -df["l"].diff()
    plus = np.where((up > dn) & (up > 0), up, 0.0)
    minus = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(df, n)
    pdi = 100 * pd.Series(plus, index=df.index).ewm(alpha=1 / n, adjust=False).mean() / a
    mdi = 100 * pd.Series(minus, index=df.index).ewm(alpha=1 / n, adjust=False).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean()


def stochastic(df: pd.DataFrame, k=14, d=3) -> pd.DataFrame:
    lo, hi = df["l"].rolling(k).min(), df["h"].rolling(k).max()
    kk = 100 * (df["c"] - lo) / (hi - lo).replace(0, np.nan)
    return pd.DataFrame({"k": kk, "d": kk.rolling(d).mean()})


def obv(df: pd.DataFrame) -> pd.Series:
    return (np.sign(df["c"].diff().fillna(0)) * df["v"]).cumsum()


def heikin_ashi(df: pd.DataFrame) -> pd.DataFrame:
    hc = (df["o"] + df["h"] + df["l"] + df["c"]) / 4
    ho = np.empty(len(df))
    ho[0] = (df["o"].iloc[0] + df["c"].iloc[0]) / 2
    for i in range(1, len(df)):
        ho[i] = (ho[i - 1] + hc.iloc[i - 1]) / 2
    ho = pd.Series(ho, index=df.index)
    out = df.copy()
    out["o"], out["c"] = ho, hc
    out["h"] = pd.concat([df["h"], ho, hc], axis=1).max(axis=1)
    out["l"] = pd.concat([df["l"], ho, hc], axis=1).min(axis=1)
    return out


def pivots(prev_h: float, prev_l: float, prev_c: float) -> dict:
    p = (prev_h + prev_l + prev_c) / 3
    return {"P": p, "R1": 2 * p - prev_l, "S1": 2 * p - prev_h,
            "R2": p + (prev_h - prev_l), "S2": p - (prev_h - prev_l)}


def resample(df: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Aggregate 1-minute bars into N-minute bars (bucketed on epoch time)."""
    if minutes <= 1:
        return df.reset_index(drop=True)
    bucket = (df["t"] // (minutes * 60)) * (minutes * 60)
    g = df.groupby(bucket)
    out = pd.DataFrame({"t": g["t"].first().index.values,
                        "o": g["o"].first().values, "h": g["h"].max().values,
                        "l": g["l"].min().values, "c": g["c"].last().values,
                        "v": g["v"].sum().values})
    return out.reset_index(drop=True)


def _clean(s):
    return [None if (v is None or (isinstance(v, float) and not np.isfinite(v))) else round(float(v), 4)
            for v in s]


def ichimoku(df: pd.DataFrame, tenkan=9, kijun=26, senkou_b=52, shift=26) -> dict:
    """Spans are displaced forward by `shift` bars as usual, i.e. value at bar i uses data up to i-shift: no look-ahead.
    (The forward-projected cloud beyond the last bar and the lagging span are not drawn.)"""
    hl = lambda n: (df["h"].rolling(n).max() + df["l"].rolling(n).min()) / 2
    t, k = hl(tenkan), hl(kijun)
    return {"tenkan": t, "kijun": k, "span_a": ((t + k) / 2).shift(shift), "span_b": hl(senkou_b).shift(shift)}


def compute_all(df: pd.DataFrame) -> dict:
    """Everything the chart UI can toggle, as JSON-safe lists."""
    c = df["c"]
    bb, mc, st, sto = bollinger(c), macd(c), supertrend(df), stochastic(df)
    return {
        "sma20": _clean(sma(c, 20)), "sma50": _clean(sma(c, 50)),
        "ema9": _clean(ema(c, 9)), "ema21": _clean(ema(c, 21)), "ema50": _clean(ema(c, 50)),
        "vwap": _clean(vwap(df)),
        "bb_upper": _clean(bb["upper"]), "bb_mid": _clean(bb["mid"]), "bb_lower": _clean(bb["lower"]),
        "supertrend": _clean(st["supertrend"]), "supertrend_dir": [int(x) for x in st["direction"]],
        "rsi": _clean(rsi(c)),
        "macd": _clean(mc["macd"]), "macd_signal": _clean(mc["signal"]), "macd_hist": _clean(mc["hist"]),
        "atr": _clean(atr(df)), "adx": _clean(adx(df)),
        "stoch_k": _clean(sto["k"]), "stoch_d": _clean(sto["d"]),
        "obv": _clean(obv(df)),
        **{f"ich_{k}": _clean(v) for k, v in ichimoku(df).items()},
    }
