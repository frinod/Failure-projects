"""A stand-in for the Angel One feed: deterministic candles and quotes in Angel One's formats. Used only by tests."""
from datetime import datetime, timedelta

import numpy as np

from fredasl import market_clock as MC
from fredasl.universe import seed_of


class Clock:
    def __init__(self, *args):
        self.now = datetime(*args, tzinfo=MC.IST)

    def __call__(self):
        return self.now

    def advance(self, minutes):
        self.now += timedelta(minutes=minutes)


class FakeFeed:
    def __init__(self, names, short=()):
        self.names, self.short = names, set(short)
        self.token_of = {s: str(i) for i, s in enumerate(names)}
        self.connected, self.on_quotes, self.volume = False, None, {}

    def connect(self):
        self.connected = True
        return self.snapshot()

    def snapshot(self):
        return {"connected": self.connected, "connecting": False, "error": None, "connected_at": None, "watching": len(self.names), "unmapped": [], "quotes": []}

    def _ohlc(self, sym, d):
        r = np.random.default_rng(seed_of(sym, d.isoformat()))
        base = 200 + seed_of(sym) % 700 + (d.toordinal() % 50)
        o, c = base * (1 + r.normal(0, .005)), base * (1 + r.normal(0, .012))
        return o, max(o, c) * 1.006, min(o, c) * .994, c, float(r.integers(200000, 900000))

    def candles(self, sym, interval, start, end):
        days, d = [], start.date()
        while d <= end.date():
            if MC.is_trading_day(d):
                days.append(d)
            d += timedelta(days=1)
        if sym in self.short:
            days = days[-5:]
        if interval == "ONE_DAY":
            return [[f"{d}T00:00:00+05:30", *self._ohlc(sym, d)] for d in days if d < end.date() or end.time() >= MC.MARKET_CLOSE]
        rows = []
        for d in days:
            o, h, l, c, v = self._ohlc(sym, d)
            for k in range(75):
                t = datetime.combine(d, MC.MARKET_OPEN, MC.IST) + timedelta(minutes=5 * k)
                if t >= end:
                    break
                p0, p1 = o + (c - o) * k / 75, o + (c - o) * (k + 1) / 75
                rows.append([t.strftime("%Y-%m-%dT%H:%M:%S+05:30"), p0, max(p0, p1) * 1.001, min(p0, p1) * .999, p1, v / 75])
        return rows

    def quotes(self, world, move=0.002):
        out = []
        for i, s in enumerate(world.symbols):
            r = np.random.default_rng(seed_of(s, f"{world.today}{world.b}"))
            ltp = float(world.pc[i]) * (1 + r.normal(0, .004) + move * world.b / 75)
            self.volume[s] = self.volume.get(s, 0) + 5000
            out.append({"symbol": s, "ltp": round(ltp, 2), "open": float(world.pc[i]), "high": ltp * 1.01, "low": ltp * .99, "volume": self.volume[s], "avg_price": ltp,
                        "upper_circuit": float(world.pc[i]) * 1.2, "lower_circuit": float(world.pc[i]) * .8})
        return out
