"""SIMULATED market for every company in the universe (vectorised numpy, ~13k stocks).

Daily history is generated once; "today" then unfolds bar by bar (5-minute bars, 75 per session) so no future data
exists anywhere before it is revealed. Parameters: market regimes (bull/bear/sideways/volatile/crash), sector factors,
gaps, circuit bands (stocks can lock at +/- band), U-shaped intraday volume, tier-dependent volatility and slippage.

edge=0 (default) is a pure random walk: NO strategy can have a real edge before costs. edge>0 injects a hidden
persistent momentum factor, ONLY to demonstrate that the learning pipeline can detect a real edge when one exists.
"""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from .universe import SECTORS, TIERS, seed_of

IST = timezone(timedelta(hours=5, minutes=30))
BARS = 75
BAR_MIN = 5
REGIMES = {"bull": (0.0008, 0.9), "bear": (-0.0008, 1.1), "sideways": (0.0, 0.8), "volatile": (0.0, 1.6), "crash": (-0.006, 2.4)}
_TRANS = {"bull": [("bull", .90), ("sideways", .06), ("volatile", .03), ("bear", .01)],
          "bear": [("bear", .88), ("sideways", .07), ("volatile", .03), ("bull", .015), ("crash", .005)],
          "sideways": [("sideways", .88), ("bull", .05), ("bear", .05), ("volatile", .02)],
          "volatile": [("volatile", .80), ("sideways", .10), ("bear", .05), ("bull", .04), ("crash", .01)],
          "crash": [("crash", .55), ("volatile", .35), ("bear", .10)]}
U_SHAPE = np.array([np.exp(-i / 6) * 2.2 + np.exp(-(BARS - 1 - i) / 7) * 1.6 + 1.0 for i in range(BARS)])
U_SHAPE = (U_SHAPE / U_SHAPE.sum()).astype(np.float32)


def business_days(n: int, end: date) -> list[date]:
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def next_business_day(d: date) -> date:
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def bar_epoch(d: date, k: int) -> int:
    return int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp()) + k * BAR_MIN * 60


class World:
    market_live, data_fresh = True, True

    def __init__(self, universe: list[dict], seed: int = 1, days: int = 260, edge: float = 0.0, today: date | None = None):
        self.u = universe
        self.N = len(universe)
        self.symbols = [x["symbol"] for x in universe]
        self.idx = {s: i for i, s in enumerate(self.symbols)}
        self.seed, self.D, self.edge = seed, days, float(edge)
        self.rng = np.random.default_rng(seed)
        f = lambda k, dt=np.float32: np.array([x[k] for x in universe], dtype=dt)
        self.price0, self.vol_a = f("price0"), f("annual_vol")
        self.vol_d = (self.vol_a / np.sqrt(252)).astype(np.float32)
        self.beta, self.turnover = f("beta"), f("turnover_cr")
        self.slip_bps = f("slippage_bps")
        self.tier = np.array([TIERS.index(x["tier"]) for x in universe])
        self.sector = np.array([SECTORS.index(x["sector"]) for x in universe])
        brng = np.random.default_rng(seed + 99)
        self.band = np.where(self.tier == 0, 0.20, brng.choice([0.05, 0.10, 0.20], size=self.N, p=[.25, .35, .4])).astype(np.float32)
        self.base_vol = (self.turnover * 1e7 / self.price0).astype(np.float32)             # shares per day
        self.today = today or datetime.now(IST).date()
        if self.today.weekday() >= 5:
            self.today = next_business_day(self.today)
        self.dates = business_days(days, self.today - timedelta(days=1))
        self.regime = "sideways"
        self.regimes_hist: list[str] = []
        self.lat = np.zeros(self.N, np.float32)
        self._gen_history()
        self._start_day()

    # ------------------------------------------------------------ history
    def _next_regime(self):
        opts = _TRANS[self.regime]
        self.regime = self.rng.choice([o[0] for o in opts], p=[o[1] for o in opts])
        return self.regime

    def _gen_history(self):
        N, D, rng = self.N, self.D, self.rng
        O, H, L, C, V = (np.zeros((N, D), np.float32) for _ in range(5))
        r_all = np.zeros((N, D), np.float32)
        nsec = len(SECTORS)
        for d in range(D):
            mu, mul = REGIMES[self._next_regime()]
            self.regimes_hist.append(self.regime)
            zm = rng.normal()
            m = mu + 0.008 * mul * zm
            zs = rng.normal(size=nsec)[self.sector]
            zi = rng.normal(size=N).astype(np.float32)
            self.lat = (0.9 * self.lat + np.sqrt(1 - .81) * rng.normal(size=N)).astype(np.float32)
            r = self.beta * m + self.vol_d * min(mul, 1.5) * (0.3 * zs + 0.9 * zi) + self.edge * self.vol_d * 0.15 * self.lat
            r_all[:, d] = np.clip(r, -self.band, self.band)
            V[:, d] = self.base_vol * np.exp(rng.normal(0, .35, N)) * (1 + 2 * np.abs(zi) * .5) * (1.3 if mul > 1.4 else 1)
        lc = np.exp(np.cumsum(r_all, axis=1))
        C[:] = self.price0[:, None] * lc / lc[:, -1:]
        pc = np.concatenate([self.price0[:, None] * lc[:, :1] / lc[:, -1:] / np.exp(r_all[:, :1]), C[:, :-1]], axis=1)
        gap = np.clip(rng.normal(0, .3, (N, D)) * self.vol_d[:, None], -self.band[:, None] * .8, self.band[:, None] * .8).astype(np.float32)
        O[:] = pc * (1 + gap)
        wick = lambda: (np.abs(rng.normal(0, .4, (N, D))) * self.vol_d[:, None]).astype(np.float32)
        H[:] = np.maximum(O, C) * (1 + wick())
        L[:] = np.minimum(O, C) * (1 - wick())
        self.O, self.H, self.L, self.C, self.V = O, H, L, C, V

    # ------------------------------------------------------------ live session
    def _start_day(self):
        N = self.N
        self.b = 0
        self.mu_m, self.mul = REGIMES[self._next_regime()]
        self.pc = self.C[:, -1].copy()
        gm = self.rng.normal(0, .004) * self.mul
        g = self.beta * gm + self.vol_d * 0.3 * self.rng.normal(size=N).astype(np.float32)
        self.lo_band, self.hi_band = self.pc * (1 - self.band), self.pc * (1 + self.band)
        self.day_open = np.clip(self.pc * (1 + g), self.lo_band, self.hi_band).astype(np.float32)
        self.last = self.day_open.copy()
        self.day_hi, self.day_lo = self.last.copy(), self.last.copy()
        self.vol_cum = np.zeros(N, np.float32)
        self.pv_cum = np.zeros(N, np.float32)
        self.bc = np.zeros((N, BARS), np.float32)
        self.bh, self.bl, self.bo = np.zeros_like(self.bc), np.zeros_like(self.bc), np.zeros_like(self.bc)
        self.bv = np.zeros_like(self.bc)
        self.locked = np.zeros(N, np.int8)         # +1 upper circuit, -1 lower circuit at last bar
        self.zs_day = self.rng.normal(size=len(SECTORS))
        self.regimes_hist.append(self.regime)

    @property
    def session_over(self):
        return self.b >= BARS

    def step(self) -> bool:
        """Reveal the next 5-minute bar for every stock. Returns False when the session is complete."""
        if self.b >= BARS:
            return False
        N, b, rng = self.N, self.b, self.rng
        vb = self.vol_d / np.sqrt(BARS)
        zm = rng.normal()
        zs = (0.7 * self.zs_day + 0.7 * rng.normal(size=len(SECTORS)))[self.sector]
        zi = rng.normal(size=N).astype(np.float32)
        self.lat = (0.98 * self.lat + np.sqrt(1 - .98 ** 2) * rng.normal(size=N)).astype(np.float32)
        ret = (self.beta * (self.mu_m / BARS + 0.008 / np.sqrt(BARS) * self.mul * zm)
               + vb * min(self.mul, 1.5) * (0.3 * zs + 0.9 * zi) + self.edge * vb * 0.35 * self.lat)
        prev = self.last
        new = np.clip(prev * (1 + ret), self.lo_band, self.hi_band).astype(np.float32)
        locked_now = np.where(new >= self.hi_band * 0.9999, 1, np.where(new <= self.lo_band * 1.0001, -1, 0)).astype(np.int8)
        wk = (np.abs(rng.normal(0, .35, N)) * vb).astype(np.float32)
        hi = np.minimum(np.maximum(prev, new) * (1 + wk), self.hi_band)
        lo = np.maximum(np.minimum(prev, new) * (1 - wk), self.lo_band)
        vol = (self.base_vol * U_SHAPE[b] * np.exp(rng.normal(0, .4, N)) * (1 + 1.5 * np.abs(zi)) * 0.45).astype(np.float32)
        vol = np.where(locked_now != 0, vol * 0.15, vol)                  # locked at circuit: little volume
        self.bo[:, b], self.bc[:, b], self.bh[:, b], self.bl[:, b], self.bv[:, b] = prev, new, hi, lo, vol
        self.day_hi, self.day_lo = np.maximum(self.day_hi, hi), np.minimum(self.day_lo, lo)
        self.vol_cum += vol
        self.pv_cum += vol * (hi + lo + new) / 3
        self.last, self.locked = new, locked_now
        self.b += 1
        return True

    def end_day(self):
        """Append today's completed session to daily history, then open the next trading day."""
        while self.b < BARS:
            self.step()
        o, h, l, c, v = self.day_open, self.day_hi, self.day_lo, self.last, self.vol_cum
        for arr, new in ((self.O, o), (self.H, h), (self.L, l), (self.C, c), (self.V, v)):
            arr[:, :-1] = arr[:, 1:].copy()
            arr[:, -1] = new
        self.dates = self.dates[1:] + [self.today]
        self.today = next_business_day(self.today)
        self._start_day()

    # ------------------------------------------------------------ accessors
    def vwap(self):
        return np.where(self.vol_cum > 0, self.pv_cum / np.maximum(self.vol_cum, 1e-9), self.last)

    def daily_df(self, i: int, n: int | None = None) -> pd.DataFrame:
        n = n or self.D
        t = [int(datetime(d.year, d.month, d.day, 15, 30, tzinfo=IST).timestamp()) for d in self.dates[-n:]]
        df = pd.DataFrame({"t": t, "o": self.O[i, -n:], "h": self.H[i, -n:], "l": self.L[i, -n:], "c": self.C[i, -n:], "v": self.V[i, -n:]}).astype(
            {"o": float, "h": float, "l": float, "c": float, "v": float})
        df["day"] = [d.isoformat() for d in self.dates[-n:]]
        return df

    def today_df(self, i: int) -> pd.DataFrame:
        b = self.b
        d = self.today
        return pd.DataFrame({"t": [bar_epoch(d, k) for k in range(b)], "o": self.bo[i, :b], "h": self.bh[i, :b], "l": self.bl[i, :b],
                             "c": self.bc[i, :b], "v": self.bv[i, :b], "day": d.isoformat()}).astype({"o": float, "h": float, "l": float, "c": float, "v": float})

    def bridge_day(self, i: int, di: int) -> pd.DataFrame:
        """Deterministic 5-min path for a PAST day that starts at that day's open, ends at its close and touches its high/low."""
        o, h, l, c, v = (float(a[i, di]) for a in (self.O, self.H, self.L, self.C, self.V))
        rng = np.random.default_rng(seed_of(self.symbols[i], f"bridge{self.dates[di].isoformat()}"))
        T = BARS
        # A proper Brownian bridge: i.i.d. steps with the stock's own volatility, then the endpoint is pinned to the day's close.
        # (An earlier version used noise scaled to the day's range, which left far too little intraday noise relative to the daily drift
        #  and produced FAKE trend-following profits in research backtests. The test-suite now guards against that.)
        sig = float(self.vol_d[i]) * o / np.sqrt(T)
        path = np.concatenate([[0.0], np.cumsum(rng.normal(size=T) * sig)])
        p = o + path + (c - o - path[-1]) * np.linspace(0, 1, T + 1)
        # No non-linear reshaping of the path: it induced fake mean-reversion. Extremes are matched with wicks below.
        p = np.clip(p, l, h)
        p[0], p[-1] = o, c
        po, pc_ = p[:-1], p[1:]
        hi = np.minimum(np.maximum(po, pc_) * (1 + rng.uniform(0, .0015, T)), h)
        lo = np.maximum(np.minimum(po, pc_) * (1 - rng.uniform(0, .0015, T)), l)
        hi[int(np.argmax(hi))], lo[int(np.argmin(lo))] = h, l                # the day's extremes are touched exactly once
        vol = v * U_SHAPE * rng.lognormal(0, .25, T)
        d = self.dates[di]
        return pd.DataFrame({"t": [bar_epoch(d, k) for k in range(T)], "o": po, "h": hi, "l": lo, "c": pc_, "v": vol, "day": d.isoformat()})

    def frame_5m(self, i: int, past_days: int = 5) -> pd.DataFrame:
        parts = [self.bridge_day(i, di) for di in range(self.D - past_days, self.D)]
        if self.b:
            parts.append(self.today_df(i))
        return pd.concat(parts, ignore_index=True)

    def quote(self, i: int) -> dict:
        last = float(self.last[i])
        pc = float(self.pc[i])
        return {"symbol": self.symbols[i], "ltp": round(last, 2), "prev_close": round(pc, 2), "change": round(last - pc, 2),
                "change_pct": round((last / pc - 1) * 100, 2), "open": round(float(self.day_open[i]), 2), "high": round(float(self.day_hi[i]), 2),
                "low": round(float(self.day_lo[i]), 2), "volume": int(self.vol_cum[i]), "vwap": round(float(self.vwap()[i]), 2),
                "locked": int(self.locked[i]), "upper_circuit": round(float(self.hi_band[i]), 2), "lower_circuit": round(float(self.lo_band[i]), 2)}
