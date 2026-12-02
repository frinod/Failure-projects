"""Market status detection (NSE/BSE) and a SIMULATED data feed.

IMPORTANT: SimFeed generates synthetic prices so the UI and paper engine can
be developed and tested without a data licence. It is NOT market data. The
`DataFeed` interface at the bottom is where a licensed provider (broker API,
TrueData, etc.) plugs in later.
"""
from __future__ import annotations
import json
import os
from datetime import datetime, time as dtime, timedelta, timezone

import numpy as np

IST = timezone(timedelta(hours=5, minutes=30))
HOLIDAY_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "holidays.json")


def load_calendar(path: str = HOLIDAY_FILE) -> dict:
    """holidays.json: {"holidays": ["YYYY-MM-DD", ...],
                       "special_sessions": [{"date": "YYYY-MM-DD", "start": "HH:MM", "end": "HH:MM"}]}
    Maintain this file from the official NSE/BSE holiday circular."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"holidays": [], "special_sessions": []}


def _hm(s: str) -> dtime:
    h, m = s.split(":")
    return dtime(int(h), int(m))


def market_status(now: datetime | None = None, calendar: dict | None = None) -> dict:
    """Return the current NSE/BSE cash-market session.

    state: PRE_OPEN | OPEN | POST_CLOSE | CLOSED
    """
    now = (now or datetime.now(IST)).astimezone(IST)
    cal = calendar if calendar is not None else load_calendar()
    today = now.date().isoformat()
    t = now.time()

    for s in cal.get("special_sessions", []):
        if s["date"] == today and _hm(s["start"]) <= t < _hm(s["end"]):
            return {"state": "OPEN", "reason": "Special trading session", "is_live": True,
                    "now": now.isoformat(), "next_open": None}

    if now.weekday() >= 5:
        reason = "Weekend"
    elif today in cal.get("holidays", []):
        reason = "Exchange holiday"
    else:
        reason = ""
        if dtime(9, 0) <= t < dtime(9, 15):
            return _st("PRE_OPEN", "Pre-open session", False, now, cal)
        if dtime(9, 15) <= t < dtime(15, 30):
            return _st("OPEN", "Regular session", True, now, cal)
        if dtime(15, 30) <= t < dtime(16, 0):
            return _st("POST_CLOSE", "Post-close session", False, now, cal)
        reason = "Outside market hours"
    return _st("CLOSED", reason, False, now, cal)


def _st(state, reason, live, now, cal):
    return {"state": state, "reason": reason, "is_live": live, "now": now.isoformat(),
            "next_open": next_open(now, cal).isoformat() if state != "OPEN" else None}


def next_open(now: datetime, cal: dict) -> datetime:
    """Next 09:15 IST on a weekday that is not a listed holiday."""
    d = now.date()
    candidate = datetime.combine(d, dtime(9, 15), tzinfo=IST)
    if candidate <= now:
        d += timedelta(days=1)
    for _ in range(30):
        if d.weekday() < 5 and d.isoformat() not in cal.get("holidays", []):
            return datetime.combine(d, dtime(9, 15), tzinfo=IST)
        d += timedelta(days=1)
    return datetime.combine(d, dtime(9, 15), tzinfo=IST)


# ---------------------------------------------------------------- simulated feed
# Starting levels are ILLUSTRATIVE round numbers, not real quotes.
UNIVERSE = [
    # symbol, name, sector, start price, annual-ish vol, tradable
    ("RELIANCE", "Reliance Industries", "Energy", 1450.0, 0.22, True),
    ("TCS", "Tata Consultancy Services", "IT", 3300.0, 0.20, True),
    ("HDFCBANK", "HDFC Bank", "Banks", 1000.0, 0.18, True),
    ("INFY", "Infosys", "IT", 1550.0, 0.24, True),
    ("ICICIBANK", "ICICI Bank", "Banks", 1350.0, 0.20, True),
    ("SBIN", "State Bank of India", "Banks", 850.0, 0.26, True),
    ("BHARTIARTL", "Bharti Airtel", "Telecom", 1900.0, 0.20, True),
    ("ITC", "ITC", "FMCG", 420.0, 0.17, True),
    ("TATAMOTORS", "Tata Motors", "Auto", 700.0, 0.30, True),
    ("LT", "Larsen & Toubro", "Infra", 3600.0, 0.22, True),
    ("NIFTY 50", "Nifty 50 (index)", "Index", 25000.0, 0.12, False),
    ("BANKNIFTY", "Bank Nifty (index)", "Index", 54000.0, 0.15, False),
    ("SENSEX", "Sensex (index)", "Index", 82000.0, 0.12, False),
]
META = {s[0]: {"name": s[1], "sector": s[2], "tradable": s[5]} for s in UNIVERSE}


def _in_session(dt: datetime) -> bool:
    return dt.weekday() < 5 and dtime(9, 15) <= dt.time() < dtime(15, 30)


def session_floor(dt: datetime) -> int:
    """Epoch seconds of the latest session minute at or before dt (IST)."""
    dt = dt.astimezone(IST).replace(second=0, microsecond=0)
    while not _in_session(dt):
        if dt.weekday() < 5 and dt.time() >= dtime(15, 30):
            dt = dt.replace(hour=15, minute=29)
        elif dt.time() < dtime(9, 15) or dt.weekday() >= 5:
            dt = (dt - timedelta(days=1)).replace(hour=15, minute=29)
    return int(dt.timestamp())


def prev_session_minute(t: int) -> int:
    return session_floor(datetime.fromtimestamp(t - 60, IST))


def next_session_minute(t: int) -> int:
    dt = datetime.fromtimestamp(t + 60, IST)
    while not _in_session(dt):
        dt = dt + timedelta(minutes=1) if dt.time() < dtime(15, 30) and dt.weekday() < 5 and dt.time() >= dtime(9, 15) else \
            (dt.replace(hour=9, minute=15) + (timedelta(days=1) if dt.time() >= dtime(9, 15) else timedelta(0)))
    return int(dt.timestamp())


class SimFeed:
    """Synthetic 1-minute bars from a seeded geometric random walk with
    volatility clustering. Clearly labelled SIMULATED everywhere it is shown."""
    source = "SIMULATED"

    def __init__(self, seed: int = 7, history: int = 600, minutes_per_step: int = 1):
        self.rng = np.random.default_rng(seed)
        self.bars: dict[str, list[dict]] = {}
        self._vol_state: dict[str, float] = {}
        self._avg_vol: dict[str, float] = {}
        self.minutes_per_step = minutes_per_step
        # Session-structured timestamps: only 09:15-15:29 IST on weekdays, so "a day" is one real session
        # (375 bars) and 5-minute bars line up with the analysis engines (75 per session).
        times = [session_floor(datetime.now(IST))]
        for _ in range(history - 1):
            times.append(prev_session_minute(times[-1]))
        times.reverse()
        for sym, _, _, px, vol, _ in UNIVERSE:
            self.bars[sym] = []
            self._vol_state[sym] = 1.0
            self._avg_vol[sym] = (200_000 if sym not in ("NIFTY 50", "BANKNIFTY", "SENSEX") else 0) * (px / 1000) ** -0.3
            price = px
            for i in range(history):
                bar = self._make_bar(sym, price, times[i], vol)
                self.bars[sym].append(bar)
                price = bar["c"]
        self.vols = {s[0]: s[4] for s in UNIVERSE}

    def _make_bar(self, sym, prev_close, t, annual_vol):
        # volatility clustering: slowly drifting multiplier
        self._vol_state[sym] = float(np.clip(0.97 * self._vol_state[sym] + 0.03 * abs(self.rng.normal(1, 0.6)), 0.4, 3.0))
        sigma = annual_vol / np.sqrt(252 * 375) * self._vol_state[sym]
        o = prev_close * (1 + self.rng.normal(0, sigma * 0.3))
        path = o * np.exp(np.cumsum(self.rng.normal(0, sigma / 2, 4)))
        c = float(path[-1])
        h = float(max(o, path.max()) * (1 + abs(self.rng.normal(0, sigma * 0.3))))
        l = float(min(o, path.min()) * (1 - abs(self.rng.normal(0, sigma * 0.3))))
        vol = int(self._avg_vol[sym] * self._vol_state[sym] * self.rng.lognormal(0, 0.4) / 10)
        return {"t": int(t), "o": round(o, 2), "h": round(h, 2), "l": round(l, 2), "c": round(c, 2), "v": vol}

    def step(self) -> dict[str, dict]:
        """Append one new bar per symbol and return them."""
        out = {}
        for sym in self.bars:
            last = self.bars[sym][-1]
            bar = self._make_bar(sym, last["c"], next_session_minute(last["t"]), self.vols[sym])
            self.bars[sym].append(bar)
            if len(self.bars[sym]) > 9000:
                del self.bars[sym][:1500]
            out[sym] = bar
        return out

    def quote(self, sym: str) -> dict:
        bars = self.bars[sym]
        last, first = bars[-1], bars[0]
        day = bars[-375:]
        prev_close = bars[-376]["c"] if len(bars) > 376 else first["o"]
        ltp = last["c"]
        spread = max(0.05, round(ltp * 0.0002, 2))
        return {
            "symbol": sym, **META[sym], "ltp": ltp,
            "change": round(ltp - prev_close, 2),
            "change_pct": round((ltp - prev_close) / prev_close * 100, 2),
            "open": day[0]["o"], "high": max(b["h"] for b in day), "low": min(b["l"] for b in day),
            "volume": sum(b["v"] for b in day),
            "bid": round(ltp - spread / 2, 2), "ask": round(ltp + spread / 2, 2),
            "hi52": round(max(b["h"] for b in bars), 2), "lo52": round(min(b["l"] for b in bars), 2),
        }


class DataFeed:
    """Interface a licensed provider must implement."""
    source = "LIVE"

    def step(self): ...
    def quote(self, sym): ...
