"""
app/market/clock.py
===================
MarketClock -- NSE/BSE session, weekend, and holiday detection (Phase 1).

Uses the stdlib zoneinfo (Python 3.9+) for IST -- no third-party dependency.
The holiday calendar is a pluggable set of dates; a built-in NSE list is
provided and can be overridden or swapped for pandas_market_calendars.

Honesty note
------------
  The built-in holiday list must be maintained annually. For production you
  would plug in an authoritative source (exchange API or
  pandas_market_calendars). set_holiday_provider() makes that a one-liner.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum
from typing import Any, Callable, Dict, Optional, Set
from zoneinfo import ZoneInfo

from app.core.config import get_settings


class MarketState(str, Enum):
    PRE_OPEN = "pre_open"     # pre-open session window
    OPEN = "open"             # regular trading session
    CLOSED = "closed"         # weekday, outside session hours
    WEEKEND = "weekend"       # Saturday / Sunday
    HOLIDAY = "holiday"       # exchange trading holiday

    @property
    def is_tradeable(self) -> bool:
        return self is MarketState.OPEN


# Built-in NSE trading holidays. MAINTAIN ANNUALLY or plug in a live provider.
# (Representative set; verify against the official NSE calendar for your year.)
_NSE_HOLIDAYS_2026: Set[str] = {
    "2026-01-26",  # Republic Day
    "2026-03-06",  # Holi
    "2026-03-21",  # Eid
    "2026-04-03",  # Good Friday
    "2026-04-14",  # Dr. Ambedkar Jayanti
    "2026-05-01",  # Maharashtra Day
    "2026-08-15",  # Independence Day
    "2026-10-02",  # Gandhi Jayanti
    "2026-11-09",  # Diwali (example)
    "2026-12-25",  # Christmas
}


_holiday_provider: Callable[[date], bool] = lambda d: d.isoformat() in _NSE_HOLIDAYS_2026


def set_holiday_provider(fn: Callable[[date], bool]) -> None:
    """Swap the holiday source (e.g. pandas_market_calendars or an exchange API)."""
    global _holiday_provider
    _holiday_provider = fn


def is_holiday(d: date) -> bool:
    try:
        return _holiday_provider(d)
    except Exception:
        return False


@dataclass
class MarketStatus:
    state: MarketState
    now_ist: str
    is_tradeable: bool
    session_open: str
    session_close: str
    reason: str = ""
    next_open_ist: Optional[str] = None
    seconds_to_next_open: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state.value, "now_ist": self.now_ist,
            "is_tradeable": self.is_tradeable, "reason": self.reason,
            "session_open": self.session_open, "session_close": self.session_close,
            "next_open_ist": self.next_open_ist,
            "seconds_to_next_open": self.seconds_to_next_open,
        }


def _parse_hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


class MarketClock:
    """Determines the market state at a given instant (IST)."""

    def __init__(self) -> None:
        s = get_settings()
        self.tz = ZoneInfo(s.market_timezone)
        self.open_t = _parse_hhmm(s.session_open)
        self.close_t = _parse_hhmm(s.session_close)
        self.preopen_t = _parse_hhmm(s.pre_open_start)

    def now(self) -> datetime:
        return datetime.now(self.tz)

    def status(self, at: Optional[datetime] = None) -> MarketStatus:
        """Return the market status at `at` (defaults to now, IST)."""
        dt = at.astimezone(self.tz) if at else self.now()
        d = dt.date()
        t = dt.time()

        state, reason = self._classify(dt, d, t)
        next_open = None if state is MarketState.OPEN else self._next_open(dt)
        secs = None
        if next_open is not None:
            secs = max(0, int((next_open - dt).total_seconds()))

        return MarketStatus(
            state=state, now_ist=dt.isoformat(timespec="seconds"),
            is_tradeable=state.is_tradeable, reason=reason,
            session_open=self.open_t.strftime("%H:%M"),
            session_close=self.close_t.strftime("%H:%M"),
            next_open_ist=next_open.isoformat(timespec="seconds") if next_open else None,
            seconds_to_next_open=secs,
        )

    def _classify(self, dt: datetime, d: date, t: time):
        if dt.weekday() >= 5:
            return MarketState.WEEKEND, "Saturday/Sunday"
        if is_holiday(d):
            return MarketState.HOLIDAY, "exchange trading holiday"
        if self.preopen_t <= t < self.open_t:
            return MarketState.PRE_OPEN, "pre-open session"
        if self.open_t <= t <= self.close_t:
            return MarketState.OPEN, "regular session"
        return MarketState.CLOSED, "outside session hours"

    def _next_open(self, dt: datetime) -> datetime:
        """The next datetime the regular session opens (skips weekends/holidays)."""
        # If today is a trading day and we're before open, next open is today.
        candidate_date = dt.date()
        today_open = datetime.combine(candidate_date, self.open_t, tzinfo=self.tz)
        if (dt < today_open and dt.weekday() < 5 and not is_holiday(candidate_date)):
            return today_open
        # Otherwise search forward up to 10 days.
        for add in range(1, 11):
            nd = candidate_date + timedelta(days=add)
            if nd.weekday() < 5 and not is_holiday(nd):
                return datetime.combine(nd, self.open_t, tzinfo=self.tz)
        return today_open  # fallback (should not happen within 10 days)


_clock: Optional[MarketClock] = None


def get_clock() -> MarketClock:
    global _clock
    if _clock is None:
        _clock = MarketClock()
    return _clock
