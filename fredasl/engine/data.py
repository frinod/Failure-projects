"""Historical data: synthetic multi-regime generator, CSV import, validation,
regime tagging and a fundamentals store.

The generator exists so strategies, the debate pipeline and the learning loop
can be developed and tested end-to-end without a data licence. Results on
generated data say NOTHING about real-market profitability. Real research
needs real NSE/BSE history imported with `load_csv()` (or a provider plugged in
behind the same DataFrame shape: columns t,o,h,l,c,v).
"""
from __future__ import annotations
import json
import os
from datetime import datetime, time as dtime, timedelta

import numpy as np
import pandas as pd

from .market import IST, UNIVERSE

BAR_MIN = 5
BARS_PER_DAY = 75          # 09:15-15:30 in 5-minute bars
# regime: (annual drift, annual vol, volume multiplier)
REGIMES = {"bull": (0.28, 0.15, 1.1), "bear": (-0.32, 0.24, 1.25), "sideways": (0.0, 0.11, 0.85),
           "volatile": (0.0, 0.40, 1.7), "crash": (-2.2, 0.65, 2.4)}
# daily transition probabilities
_TRANS = {"bull": {"bull": .965, "sideways": .02, "volatile": .01, "bear": .004, "crash": .001},
          "bear": {"bear": .955, "sideways": .02, "volatile": .02, "bull": .004, "crash": .001},
          "sideways": {"sideways": .95, "bull": .02, "bear": .015, "volatile": .015},
          "volatile": {"volatile": .90, "bull": .03, "bear": .04, "sideways": .03},
          "crash": {"crash": .80, "volatile": .17, "bear": .03}}
_U = np.concatenate([np.linspace(1.8, 1.0, 8), np.ones(59), np.linspace(1.0, 1.6, 8)])  # U-shaped intraday vol
COLS = ["t", "o", "h", "l", "c", "v"]


def business_days(n: int, end: datetime | None = None) -> list[datetime]:
    end = (end or datetime.now(IST)).astimezone(IST)
    d, out = end.date(), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(datetime.combine(d, dtime(9, 15), tzinfo=IST))
        d -= timedelta(days=1)
    return out[::-1]


def regime_path(days: int, rng) -> list[str]:
    cur, path = "bull" if rng.random() < .5 else "sideways", []
    for _ in range(days):
        path.append(cur)
        names, probs = zip(*_TRANS[cur].items())
        cur = str(rng.choice(names, p=np.array(probs) / sum(probs)))
    return path


def generate_universe(days: int = 750, seed: int = 11, end: datetime | None = None,
                      symbols: list | None = None, edge: float = 0.0) -> dict[str, pd.DataFrame]:
    """Correlated multi-symbol history sharing one market-regime path.

    edge > 0 injects a persistent hidden "order-flow" factor that makes returns weakly
    predictable from recent returns (momentum). It exists ONLY so the pipeline and the
    learning loop can be tested against data with a KNOWN edge (does the optimiser find it?
    does it avoid overfitting when edge=0?). Real markets give no such guarantee.
    """
    rng = np.random.default_rng(seed)
    dts = business_days(days, end)
    regimes = regime_path(days, rng)
    n = days * BARS_PER_DAY
    mkt_z = rng.normal(size=n)
    out = {}
    uni = [u for u in UNIVERSE if symbols is None or u[0] in symbols]
    for sym, _, _, px0, vol, _ in uni:
        beta = float(rng.uniform(0.7, 1.3))
        idio = float(vol)
        mu = np.repeat([REGIMES[r][0] for r in regimes], BARS_PER_DAY) / (252 * BARS_PER_DAY)
        sg = np.repeat([REGIMES[r][1] for r in regimes], BARS_PER_DAY) / np.sqrt(252 * BARS_PER_DAY)
        vm = np.repeat([REGIMES[r][2] for r in regimes], BARS_PER_DAY)
        u = np.tile(_U, days)
        z_i = rng.normal(size=n)
        flow = np.zeros(n)
        if edge:
            phi, eps = 0.97, rng.normal(size=n) * np.sqrt(1 - 0.97 ** 2)
            for k in range(1, n):
                flow[k] = phi * flow[k - 1] + eps[k]
        ret = edge * flow * (idio / np.sqrt(252 * BARS_PER_DAY)) * 0.6 + beta * (mu + sg * u * mkt_z * 0.8) + (idio / np.sqrt(252 * BARS_PER_DAY)) * u * z_i * 0.6 * (sg / (0.15 / np.sqrt(252 * BARS_PER_DAY)))
        gap = np.zeros(n)
        first = np.arange(days) * BARS_PER_DAY
        day_sig = np.array([REGIMES[r][1] for r in regimes]) / np.sqrt(252)
        gaps = rng.normal(0, day_sig * 0.35)
        big = rng.random(days) < 0.03
        gaps[big] += rng.choice([-1, 1], big.sum()) * rng.uniform(0.025, 0.06, big.sum())   # gap-up / gap-down days
        gap[first] = gaps
        logc = np.log(px0) + np.cumsum(ret + gap)
        logo = np.concatenate([[np.log(px0)], logc[:-1]]) + gap
        c, o = np.exp(logc), np.exp(logo)
        wick = np.abs(rng.normal(0, 1, n)) * (idio / np.sqrt(252 * BARS_PER_DAY)) * u * 0.5
        h = np.maximum(o, c) * (1 + wick)
        l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 1, n)) * (idio / np.sqrt(252 * BARS_PER_DAY)) * u * 0.5)
        index = sym in ("NIFTY 50", "BANKNIFTY", "SENSEX")
        base = 0 if index else 150_000 * (1000 / px0) ** 0.3
        v = (base * vm * u * rng.lognormal(0, 0.45, n) * (1 + 40 * np.abs(ret) / (sg + 1e-9) * 0.02)).astype(np.int64)
        t = np.array([int((d + timedelta(minutes=BAR_MIN * k)).timestamp()) for d in dts for k in range(BARS_PER_DAY)])
        df = pd.DataFrame({"t": t, "o": o.round(2), "h": h.round(2), "l": l.round(2), "c": c.round(2), "v": v})
        df["h"] = df[["h", "o", "c"]].max(axis=1)
        df["l"] = df[["l", "o", "c"]].min(axis=1)
        out[sym] = add_day(df)
    return out


def add_day(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["day"] = pd.to_datetime(df["t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%d")
    return df


# ---------------------------------------------------------------- import + validation
_ALIASES = {"t": ["datetime", "timestamp", "date", "time"], "o": ["open"], "h": ["high"], "l": ["low"],
            "c": ["close", "ltp", "last"], "v": ["volume", "vol", "qty"]}


def load_csv(path: str) -> pd.DataFrame:
    """Import OHLCV from a CSV (broker/NSE export). Needs a date/time column
    plus open, high, low, close, volume. Naive timestamps are treated as IST."""
    raw = pd.read_csv(path)
    low = {c.strip().lower(): c for c in raw.columns}
    pick = {}
    for k, names in _ALIASES.items():
        hit = next((low[n] for n in names if n in low), None)
        if hit is None and k != "v":
            raise ValueError(f"CSV is missing a '{names[0]}' column")
        pick[k] = hit
    ts = pd.to_datetime(raw[pick["t"]])
    ts = ts.dt.tz_localize("Asia/Kolkata") if ts.dt.tz is None else ts.dt.tz_convert("Asia/Kolkata")
    ts_utc = ts.dt.tz_convert("UTC")
    epoch = pd.Timestamp("1970-01-01", tz="UTC")
    df = pd.DataFrame({"t": ((ts_utc - epoch).dt.total_seconds()).astype("int64").values, "o": raw[pick["o"]].astype(float).values,
                       "h": raw[pick["h"]].astype(float).values, "l": raw[pick["l"]].astype(float).values,
                       "c": raw[pick["c"]].astype(float).values,
                       "v": (raw[pick["v"]].fillna(0).astype(np.int64).values if pick["v"] else 0)})
    df = df.drop_duplicates("t").sort_values("t").reset_index(drop=True)
    return add_day(df)


def validate_bars(df: pd.DataFrame) -> list[str]:
    """Return a list of data problems (empty list = clean)."""
    issues = []
    if df.empty:
        return ["no data"]
    if df["t"].duplicated().any():
        issues.append(f"{int(df['t'].duplicated().sum())} duplicate timestamps")
    if not df["t"].is_monotonic_increasing:
        issues.append("timestamps not sorted")
    bad = ((df["h"] < df[["o", "c"]].max(axis=1) - 1e-9) | (df["l"] > df[["o", "c"]].min(axis=1) + 1e-9) | (df["l"] <= 0))
    if bad.any():
        issues.append(f"{int(bad.sum())} bars with invalid OHLC")
    if df[["o", "h", "l", "c"]].isna().any().any():
        issues.append("missing prices")
    per_day = df.groupby("day").size()
    full = per_day.median()
    short = per_day[per_day < 0.9 * full]
    if len(short) and full >= 20:
        issues.append(f"{len(short)} days with missing intraday bars")
    return issues


def data_freshness(df: pd.DataFrame, now: datetime | None = None, max_age_s: int = 15 * 60) -> dict:
    now = now or datetime.now(IST)
    age = now.timestamp() - float(df["t"].iloc[-1])
    return {"last_bar": datetime.fromtimestamp(float(df["t"].iloc[-1]), IST).isoformat(), "age_seconds": int(age),
            "fresh": age <= max_age_s}


# ---------------------------------------------------------------- regimes
def daily_frame(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("day")
    d = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last(), "v": g["v"].sum()})
    d["gap"] = d["o"] / d["c"].shift() - 1
    return d


def tag_regimes(df: pd.DataFrame) -> pd.Series:
    """Per-day market regime computed ONLY from past data (no look-ahead):
    crash / volatile / bull / bear / sideways, plus a gap flag in `gap_days`."""
    d = daily_frame(df)
    r1 = d["c"].pct_change()
    r20 = d["c"].pct_change(20)
    vol20 = r1.rolling(20).std() * np.sqrt(252)
    vol_hi = vol20.expanding(60).quantile(0.8)
    r5 = d["c"].pct_change(5)
    out = pd.Series("sideways", index=d.index)
    out[(r20 > 0.04)] = "bull"
    out[(r20 < -0.04)] = "bear"
    out[(vol20 > vol_hi) & vol_hi.notna()] = "volatile"
    out[(r5 < -0.08) | (r1 < -0.04)] = "crash"
    return out.shift(1).fillna("sideways")      # yesterday's information only


def gap_days(df: pd.DataFrame, thr: float = 0.02) -> pd.Series:
    d = daily_frame(df)
    return d["gap"].abs() > thr


# ---------------------------------------------------------------- fundamentals
FUND_FIELDS = ["revenue_growth_yoy", "profit_growth_yoy", "eps", "pe", "pb", "debt_to_equity", "roe", "roce",
               "operating_cash_flow_positive", "promoter_holding", "promoter_holding_change_qoq",
               "institutional_holding", "sector_pe"]


class FundamentalsStore:
    """symbol -> metrics + events. `source` must be real for the Fundamental
    engine to treat the data as evidence (see engine/analysis.py)."""

    def __init__(self, path: str | None = None):
        self.path = path
        self.data: dict = {}
        if path and os.path.exists(path):
            with open(path) as f:
                self.data = json.load(f)

    def get(self, symbol: str) -> dict | None:
        return self.data.get(symbol)

    def save(self):
        if self.path:
            with open(self.path, "w") as f:
                json.dump(self.data, f, indent=1)

    def import_csv(self, path: str, source: str):
        """CSV with a `symbol` column plus any FUND_FIELDS columns (e.g. exported
        from a screener). `source` names where the data came from."""
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            rec = {k: (None if pd.isna(row[k]) else row[k]) for k in FUND_FIELDS if k in df.columns}
            rec = {k: (v.item() if hasattr(v, "item") else v) for k, v in rec.items()}
            rec.update({"source": source, "as_of": datetime.now(IST).date().isoformat(), "events": []})
            self.data[str(row["symbol"])] = rec
        self.save()

    @staticmethod
    def placeholder(universe=UNIVERSE, seed: int = 5) -> dict:
        """Clearly-labelled PLACEHOLDER numbers so the pipeline can run in demo mode.
        They are random and describe no real company."""
        rng = np.random.default_rng(seed)
        out = {}
        for sym, _, sector, *_ in universe:
            if sym in ("NIFTY 50", "BANKNIFTY", "SENSEX"):
                continue
            out[sym] = {"source": "SAMPLE_PLACEHOLDER", "as_of": "n/a",
                        "revenue_growth_yoy": round(float(rng.normal(10, 8)), 1), "profit_growth_yoy": round(float(rng.normal(12, 15)), 1),
                        "eps": round(float(rng.uniform(20, 120)), 1), "pe": round(float(rng.uniform(12, 40)), 1),
                        "pb": round(float(rng.uniform(1.5, 7)), 1), "debt_to_equity": round(float(rng.uniform(0.0, 1.6)), 2),
                        "roe": round(float(rng.uniform(8, 26)), 1), "roce": round(float(rng.uniform(9, 28)), 1),
                        "operating_cash_flow_positive": bool(rng.random() > 0.15),
                        "promoter_holding": round(float(rng.uniform(20, 70)), 1),
                        "promoter_holding_change_qoq": round(float(rng.normal(0, 0.8)), 2),
                        "institutional_holding": round(float(rng.uniform(15, 45)), 1), "sector_pe": round(float(rng.uniform(15, 32)), 1),
                        "events": []}
        return out
