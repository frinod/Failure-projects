"""The real NSE market, with the same interface as the simulator so the screener, committee, broker, learning and UI do not change.

History is real Angel One candles. Each 5-minute bar is finished on the India clock from live quotes polled during that bar. Fundamentals are absent because Angel One does
not provide them, so they are marked unavailable and the fundamental engine abstains. Nothing here generates a price.
"""
from __future__ import annotations
import time
from collections import Counter
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from . import market_clock as MC
from .simworld import BARS, BAR_MIN, World, bar_epoch

HISTORY_DAYS = 260
INTRADAY_DAYS = 30               # sessions of real 5-minute bars, enough for the AI's analysis and research
MIN_COMPANIES = 20
FRESH_S = 30                     # quotes older than this block new entries
UNAVAILABLE = "NOT AVAILABLE"
FUNDAMENTAL_KEYS = ("mcap_cr", "shares", "pe", "eps", "pb", "book_value", "roe", "roce", "debt_equity", "div_yield", "promoter_pct", "sales_growth_pct", "profit_growth_pct", "face_value")


def session_date(now: datetime):
    """The session in progress, or the next one if today's has finished."""
    d = now.date()
    return d if MC.is_trading_day(d) and now.time() < MC.MARKET_CLOSE else MC.next_trading_day(d)


def _frame(day: str, rows: list) -> pd.DataFrame:
    d = datetime.strptime(day, "%Y-%m-%d").date()
    rec = [(bar_index(r[0]), r) for r in rows]
    return pd.DataFrame({"t": [bar_epoch(d, k) for k, _ in rec], "o": [float(r[1]) for _, r in rec], "h": [float(r[2]) for _, r in rec], "l": [float(r[3]) for _, r in rec],
                         "c": [float(r[4]) for _, r in rec], "v": [float(r[5]) for _, r in rec], "day": day})


def bar_index(stamp: str) -> int:
    return (int(stamp[11:13]) * 60 + int(stamp[14:16]) - 555) // BAR_MIN        # 555 minutes = 09:15


def _company(base: dict, closes, highs, lows, volumes, index_ret) -> dict:
    rets = np.diff(np.log(closes))
    beta = float(np.cov(rets, index_ret)[0, 1] / max(np.var(index_ret, ddof=1), 1e-12))
    u = {k: base[k] for k in ("symbol", "name", "bse_code", "sector", "sector_verified")}
    u.update(exchange="NSE", tier="large_cap", curated=True, price0=float(closes[-1]), annual_vol=float(rets.std() * np.sqrt(252)), beta=beta, slippage_bps=3,
             turnover_cr=float(np.mean(volumes[-20:] * closes[-20:]) / 1e7), data_source=UNAVAILABLE, **{k: None for k in FUNDAMENTAL_KEYS})
    return u


def load(feed, companies: dict, clock, progress=lambda done, total: None) -> "RealWorld":
    """Fetch real history for every company and return the world for the current session. companies: {symbol: universe record}."""
    now = clock()
    today = session_date(now)
    symbols = [s for s in companies if s in feed.token_of]
    total, done = len(symbols) * 2, 0
    daily = {}
    for s in symbols:
        rows = [r for r in feed.candles(s, "ONE_DAY", now - timedelta(days=420), now) if r[0][:10] < today.isoformat()]
        if rows:
            daily[s] = {r[0][:10]: r for r in rows}
        done += 1
        progress(done, total)
    seen = Counter(d for rows in daily.values() for d in rows)
    dates = sorted(d for d, n in seen.items() if n >= 0.9 * len(daily))[-HISTORY_DAYS:] if daily else []
    if len(dates) < 120:
        raise RuntimeError(f"Angel One returned only {len(dates)} days of usable history.")
    keep = [s for s in daily if all(d in daily[s] for d in dates)]
    recent, bars, today_rows = dates[-INTRADAY_DAYS:], {}, {}
    for s in keep:
        by_day = {}
        for r in feed.candles(s, "FIVE_MINUTE", now - timedelta(days=60), now):
            by_day.setdefault(r[0][:10], []).append(r)
        if all(d in by_day for d in recent):
            bars[s] = {d: _frame(d, by_day[d]) for d in recent}
            today_rows[s] = by_day.get(today.isoformat(), [])
        done += 1
        progress(done, total)
    final = [s for s in keep if s in bars]
    if len(final) < MIN_COMPANIES:
        raise RuntimeError(f"Only {len(final)} companies had complete real history.")
    A = {k: np.array([[float(daily[s][d][j]) for d in dates] for s in final], np.float32) for j, k in enumerate("OHLCV", start=1)}
    index_ret = np.diff(np.log(A["C"] / A["C"][:, :1])).mean(0)
    universe = [_company(companies[s], A["C"][i], A["H"][i], A["L"][i], A["V"][i], index_ret) for i, s in enumerate(final)]
    w = RealWorld(universe, A, [datetime.strptime(d, "%Y-%m-%d").date() for d in dates], bars, today, clock)
    w.dropped = sorted(set(companies) - set(final))
    w.load_today(today_rows)
    return w


class RealWorld(World):
    def __init__(self, universe, arrays, dates, bars, today, clock=None):
        self._arrays, self._real_dates, self.bars, self.dropped = arrays, dates, bars, []
        self.clock = clock or (lambda: datetime.now(MC.IST))
        super().__init__(universe, seed=0, days=len(dates), today=today)

    def _gen_history(self):
        self.O, self.H, self.L, self.C, self.V = (self._arrays[k] for k in "OHLCV")
        self.dates = self._real_dates

    def _set_regime(self):
        move = float((self.C[:, -1] / self.C[:, -21] - 1).mean())
        self.regime = "bull" if move > 0.03 else "bear" if move < -0.03 else "sideways"

    def _start_day(self):
        N = self.N
        self.b = 0
        self._set_regime()
        self.pc = self.C[:, -1].copy()
        self.lo_band, self.hi_band = self.pc * 0.8, self.pc * 1.2           # replaced by the exchange's real limits with the first quote
        self.day_open, self.last, self.day_hi, self.day_lo = self.pc.copy(), self.pc.copy(), self.pc.copy(), self.pc.copy()
        self.vol_cum, self.pv_cum, self.vol_at_bar = (np.zeros(N, np.float32) for _ in range(3))
        self.bc, self.bh, self.bl, self.bo, self.bv = (np.zeros((N, BARS), np.float32) for _ in range(5))
        self.locked = np.zeros(N, np.int8)
        self.bar_hi, self.bar_lo = self.last.copy(), self.last.copy()
        self.last_quote_ts = 0.0

    # ------------------------------------------------------------ the real clock
    def bars_due(self) -> int:
        """How many 5-minute bars of the current session have finished."""
        now = self.clock()
        if now.date() != self.today:
            return BARS if now.date() > self.today else 0
        minutes = now.hour * 60 + now.minute - 555
        return max(0, min(BARS, minutes // BAR_MIN))

    @property
    def market_live(self) -> bool:
        return MC.status(self.clock())["state"] == "OPEN"

    @property
    def data_fresh(self) -> bool:
        return time.time() - self.last_quote_ts < FRESH_S

    # ------------------------------------------------------------ live data
    def load_today(self, rows_by_symbol: dict):
        """Started mid-session: fill the finished bars from real candles. The AI only acts on bars from now on."""
        n = self.bars_due()
        if not n:
            return
        for s, rows in rows_by_symbol.items():
            i, have = self.idx[s], {bar_index(r[0]): r for r in rows}
            if not any(k < n for k in have):
                continue
            prev = float(self.pc[i])
            for k in range(n):
                r = have.get(k)
                o, h, l, c, v = (float(x) for x in r[1:6]) if r else (prev, prev, prev, prev, 0.0)
                self.bo[i, k], self.bh[i, k], self.bl[i, k], self.bc[i, k], self.bv[i, k] = o, h, l, c, v
                prev = c
            self.day_open[i], self.last[i] = self.bo[i, min(have)], prev
            self.day_hi[i], self.day_lo[i] = self.bh[i, :n].max(), self.bl[i, :n].min()
            self.vol_cum[i] = self.bv[i, :n].sum()
            self.pv_cum[i] = float((self.bv[i, :n] * (self.bh[i, :n] + self.bl[i, :n] + self.bc[i, :n]) / 3).sum())
        self.b = n
        self.vol_at_bar, self.bar_hi, self.bar_lo = self.vol_cum.copy(), self.last.copy(), self.last.copy()

    def ingest(self, quotes: list):
        """Apply a sweep of live quotes. Outside the session the feed shows old prices, so they are ignored."""
        now = self.clock()
        if now.date() != self.today or not MC.MARKET_OPEN <= now.time() < MC.MARKET_CLOSE:
            return
        for q in quotes:
            i, ltp = self.idx.get(q["symbol"]), q.get("ltp") or 0
            if i is None or ltp <= 0:
                continue
            self.last[i] = ltp
            self.bar_hi[i], self.bar_lo[i] = max(self.bar_hi[i], ltp), min(self.bar_lo[i], ltp)
            if q.get("open"):
                self.day_open[i] = q["open"]
            self.day_hi[i], self.day_lo[i] = max(q.get("high") or ltp, ltp), min(q.get("low") or ltp, ltp)
            self.vol_cum[i] = q.get("volume") or 0
            self.pv_cum[i] = (q.get("avg_price") or ltp) * self.vol_cum[i]
            if q.get("upper_circuit") and q.get("lower_circuit"):
                self.hi_band[i], self.lo_band[i] = q["upper_circuit"], q["lower_circuit"]
            self.locked[i] = 1 if ltp >= self.hi_band[i] * 0.9999 else -1 if ltp <= self.lo_band[i] * 1.0001 else 0
        self.last_quote_ts = time.time()

    def step(self) -> bool:
        """Finish the current 5-minute bar from the quotes seen during it."""
        if self.b >= BARS:
            return False
        b = self.b
        self.bo[:, b] = self.bc[:, b - 1] if b else self.day_open
        self.bc[:, b] = self.last
        self.bh[:, b] = np.maximum.reduce([self.bar_hi, self.bo[:, b], self.bc[:, b]])
        self.bl[:, b] = np.minimum.reduce([self.bar_lo, self.bo[:, b], self.bc[:, b]])
        self.bv[:, b] = np.maximum(self.vol_cum - self.vol_at_bar, 0)
        self.vol_at_bar, self.bar_hi, self.bar_lo = self.vol_cum.copy(), self.last.copy(), self.last.copy()
        self.b += 1
        return True

    def end_day(self):
        while self.b < BARS:
            self.step()
        if self.last_quote_ts:                                    # a session the app never saw is left out rather than invented
            day = self.today.isoformat()
            for i, s in enumerate(self.symbols):
                self.bars[s][day] = self.today_df(i)
            for arr, new in ((self.O, self.day_open), (self.H, self.day_hi), (self.L, self.day_lo), (self.C, self.last), (self.V, self.vol_cum)):
                arr[:, :-1] = arr[:, 1:].copy()
                arr[:, -1] = new
            self.dates = self.dates[1:] + [self.today]
        self.today = MC.next_trading_day(self.today)
        self._start_day()

    def bridge_day(self, i: int, di: int) -> pd.DataFrame:
        """The real 5-minute candles for a past session."""
        day = self.dates[di].isoformat()
        return self.bars[self.symbols[i]].get(day, pd.DataFrame(columns=["t", "o", "h", "l", "c", "v", "day"]))
