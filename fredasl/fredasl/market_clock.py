"""The real NSE/BSE equity session, from the India clock and the exchange holiday list. Independent of the simulator's clock."""
from __future__ import annotations
from datetime import date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
PRE_OPEN, MARKET_OPEN, MARKET_CLOSE = time(9, 0), time(9, 15), time(15, 30)

# NSE equity segment, cross-checked against two published lists. Add each new year when NSE issues its circular.
HOLIDAYS = {date(2026, 1, 15): "Maharashtra municipal elections", date(2026, 1, 26): "Republic Day", date(2026, 3, 3): "Holi", date(2026, 3, 26): "Shri Ram Navami",
            date(2026, 3, 31): "Shri Mahavir Jayanti", date(2026, 4, 3): "Good Friday", date(2026, 4, 14): "Dr. Baba Saheb Ambedkar Jayanti", date(2026, 5, 1): "Maharashtra Day",
            date(2026, 5, 28): "Bakri Id", date(2026, 6, 26): "Muharram", date(2026, 9, 14): "Ganesh Chaturthi", date(2026, 10, 2): "Mahatma Gandhi Jayanti",
            date(2026, 10, 20): "Dussehra", date(2026, 11, 10): "Diwali-Balipratipada", date(2026, 11, 24): "Guru Nanak Jayanti", date(2026, 12, 25): "Christmas"}
HOLIDAY_YEARS = {d.year for d in HOLIDAYS}


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def next_trading_day(d: date) -> date:
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def next_open(now: datetime) -> datetime:
    d = now.date()
    if not (is_trading_day(d) and now.time() < MARKET_OPEN):
        d = next_trading_day(d)
    return datetime.combine(d, MARKET_OPEN, IST)


def status(now: datetime | None = None) -> dict:
    now = (now or datetime.now(IST)).astimezone(IST)
    d, t = now.date(), now.time()
    state = "CLOSED"
    if d in HOLIDAYS:
        detail = f"Holiday: {HOLIDAYS[d]}"
    elif d.weekday() >= 5:
        detail = "Weekend"
    elif t < PRE_OPEN:
        detail = "Before market hours"
    elif t < MARKET_OPEN:
        state, detail = "PRE-OPEN", "Pre-open session"
    elif t < MARKET_CLOSE:
        state, detail = "OPEN", "Regular session until 15:30 IST"
    else:
        detail = "Closed for the day at 15:30 IST"
    return {"state": state, "detail": detail, "ist": now.strftime("%a %d %b %Y %H:%M:%S IST"), "next_open": next_open(now).strftime("%a %d %b %Y %H:%M IST"),
            "holiday_list_known": d.year in HOLIDAY_YEARS}
