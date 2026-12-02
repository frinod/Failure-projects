"""Application service: owns the market (real Angel One, or the developer simulator), the AI trader and the learning brain, and exposes everything the website needs.
All state changes happen under one lock; the market clock runs in a background thread."""
from __future__ import annotations
import json
import math
import os
import threading
import time
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from engine import indicators as ind
from engine.learning import Journal
from . import audit as AU
from . import budget as B
from . import market_clock as MC
from . import patterns as P
from . import realworld as RW
from . import universe as UN
from .angel import AngelData
from .assistant import Assistant
from .autotrader import AutoTrader
from .brain import Brain
from .screener import Screener, measure_pattern_edge
from .simworld import World, BARS, bar_epoch

SIDE_BAND = 1.5          # |net score| below this is shown as NEUTRAL
REAL_LOCKED = "Real Account is locked. No real money can be traded until you confirm you are satisfied with paper trading."
GLOSSARY = {
    "PE": "Price / EPS - how many rupees investors pay for Rs 1 of yearly profit. Compare within a sector.",
    "PB": "Price / book value per share.", "EPS": "Earnings per share (yearly profit / shares).",
    "Market cap": "Share price x shares outstanding, in Rs crore. Large cap >= Rs 20,000 Cr; mid cap Rs 5,000-20,000 Cr; small cap below.",
    "ROE": "Return on equity - profit as % of shareholders' money.", "ROCE": "Return on capital employed.",
    "D/E": "Debt to equity - above ~1.5 means heavy borrowing.", "ATR": "Average true range - typical daily move; used for stops and sizing.",
    "RSI": "Momentum 0-100; >70 stretched up, <30 stretched down.", "VWAP": "Volume-weighted average price - the day's 'fair' price.",
    "Circuit": "Daily price band; trading halts for the day at the limit.", "Order Block": "The AI's candidate list with every reason it accepted or rejected each stock.",
}


def _clock_label(b: int) -> str:
    m = 9 * 60 + 15 + 5 * b
    return f"{m // 60:02d}:{m % 60:02d}"


def _f(x, nd=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


class Service:
    def __init__(self, seed: int = 1, edge: float = 0.0, interval: float = 1.5, amount: float = 10000.0, autoplay: bool = True, journal_path: str = ":memory:",
                 universe=None, dataset_symbols: int = 36, real: bool = False, feed=None, ledger_path: str | None = None, clock=None):
        self.lock = threading.RLock()
        self.uni = universe or UN.load_universe()
        self.is_real, self.amount, self.journal_path, self.ledger_path = real, amount, journal_path, ledger_path
        self.dataset_symbols = 216 if real else dataset_symbols      # research samples 1/6 of this per size tier, and the real watchlist is one tier
        self.clock = clock or (lambda: datetime.now(MC.IST))
        self.boot = {"phase": "waiting", "done": 0, "total": 0, "error": None, "dropped": []}
        self.w = self.scr = self.trader = self.brain = None
        self.interval = interval
        self.running = autoplay
        self.learning_busy = False
        self.day_no = 0
        self.eval_cache = None
        self._scan_key = None
        self._stop = threading.Event()
        self._thread = None
        self._pending_days = 0
        self.last_error = None
        self.real = feed or AngelData({u["symbol"]: u["name"] for u in self.uni if u["curated"]})
        self.jarvis = Assistant(self)
        if not real:
            self._build(World(self.uni, seed=seed, edge=edge))

    def _build(self, world):
        with self.lock:
            self.w, self.scr = world, Screener(world)
            self.trader = AutoTrader(world, self.scr, amount=self.amount)
            self.brain = Brain(self.trader, Journal(self.journal_path), dataset_symbols=self.dataset_symbols)
            self._load_ledger()
            self.trader.trade_listeners += [self.jarvis.on_trade, self._record_trade]
            self.scr.pattern_stats = measure_pattern_edge(world, sample=world.N)
            self._scan()

    # ------------------------------------------------------------------ paper record: real sessions are too valuable to lose on a restart
    def _load_ledger(self):
        if not self.ledger_path or not os.path.exists(self.ledger_path):
            return
        with open(self.ledger_path, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        self.trader.archive = [r["data"] for r in records if r["kind"] == "trade"]
        self.trader.day_log = [r["data"] for r in records if r["kind"] == "day"]
        session_start = bar_epoch(self.w.today, 0)
        self.trader.realised_today = sum(t["net_pnl"] for t in self.trader.archive if t["closed_at"] >= session_start)

    def _append_ledger(self, kind: str, data: dict):
        if self.ledger_path:
            with open(self.ledger_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"kind": kind, "data": data}, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")

    def _record_trade(self, trade: dict):
        self._append_ledger("trade", trade)

    # ------------------------------------------------------------------ real market start-up
    def connect_real(self) -> dict:
        self.real.connect()
        if self.is_real and self.real.connected and self.w is None and self.boot["phase"] != "loading":
            self.boot.update(phase="loading", done=0, total=0, error=None)
            threading.Thread(target=self._boot_real, daemon=True, name="real-history").start()
        return self.real_view()

    def _boot_real(self):
        try:
            companies = {u["symbol"]: u for u in self.uni if u["curated"]}
            world = RW.load(self.real, companies, self.clock, lambda done, total: self.boot.update(done=done, total=total))
            self._build(world)
            self.real.on_quotes = self._on_quotes
            self.boot.update(phase="ready", dropped=world.dropped)
            self.start()
        except Exception as e:                                   # noqa: BLE001 - shown on the Real Prices tab
            self.boot.update(phase="failed", error=str(e) if isinstance(e, RuntimeError) else f"Could not load real history ({type(e).__name__})")

    def _on_quotes(self, quotes: list):
        with self.lock:
            self.w.ingest(quotes)

    # ------------------------------------------------------------------ clock
    def start(self):
        if self.w is None or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="market-clock")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def prepare(self):
        """Pre-market: study all company history before the first bar. After that, each close does the same before the next session can start."""
        self._learn(self.brain.study_history, self.lock)

    def _learn(self, fn, *args, **kwargs):
        self.learning_busy = True
        try:
            fn(*args, **kwargs)
        finally:
            self.learning_busy = False
            with self.lock:
                self._scan_key = None
                self._scan()

    def _loop(self):
        self.prepare()
        while not self._stop.is_set():
            if self._bar_due():
                try:
                    self.tick()
                except Exception as e:                       # noqa: BLE001 - the clock must never die
                    self.last_error = repr(e)
                    self.trader.inc.add("exception", "clock", repr(e), "error")
                    time.sleep(1)
                self._stop.wait(0.0 if self._pending_days or self.is_real else self.interval)
            else:
                self._stop.wait(0.2)

    def _bar_due(self) -> bool:
        if self.is_real:
            return self.w.bars_due() > self.w.b
        return bool(self.running or self._pending_days)

    def tick(self):
        """Advance one 5-minute bar; at the close, settle the day and run the learning step."""
        learn_day = None
        with self.lock:
            if self.w.step():
                self.trader.on_bar()
            if self.w.session_over:
                day = self.trader.finish_day()
                self.day_no += 1
                self._scan_key = None
                learn_day = day
                if self._pending_days:
                    self._pending_days -= 1
        if learn_day is not None:
            self._append_ledger("day", learn_day)
            self._learn(self.brain.end_of_day, learn_day, lock=self.lock)
            self.jarvis.on_day(learn_day)
        self.jarvis.watch()

    def control(self, action: str, n: int = 1, interval: float | None = None) -> dict:
        if self.is_real:
            raise ValueError("The real market runs on the exchange's clock, so it cannot be paused or fast-forwarded.")
        if action == "play":
            self.running = True
        elif action == "pause":
            self.running = False
        elif action == "step":
            self.running = False
            self.tick()
        elif action in ("day", "days"):
            # fast-forward in the background clock thread (no long HTTP request); the AI trades every bar exactly as it would live
            self._pending_days = 1 if action == "day" else max(1, min(int(n), 20))
        elif action == "speed" and interval is not None:
            self.interval = max(0.05, min(float(interval), 30.0))
        else:
            raise ValueError("unknown action")
        return self.state()

    def run_days_sync(self, n: int):
        """Fast-forward whole sessions synchronously (the AI trades every bar exactly as it would live)."""
        was = self.running
        self.running = False
        for _ in range(n):
            while True:
                with self.lock:
                    before = self.day_no
                self.tick()
                if self.day_no != before:
                    break
        self.running = was

    # ------------------------------------------------------------------ scan cache
    def _scan(self):
        key = (self.w.today, self.w.b)
        if self._scan_key != key:
            self.scr.scan()
            self._scan_key = key
        return self.scr.last_scan

    def state(self) -> dict:
        if self.w is None:
            return {"needs_connect": True, "boot": self.boot, "platform": "paper", "data_mode": "real", "market_clock": MC.status()}
        with self.lock:
            w, t = self.w, self.trader
            b = w.b
            study = self.brain.last_study
            live = {"time": w.clock().strftime("%H:%M"), "session": MC.status(w.clock())["state"]} if self.is_real else {}
            notice = "REAL NSE prices from Angel One - paper trading only, no real money." if self.is_real else "SIMULATED market data and fundamentals - paper trading only, no real money."
            return {"data_mode": "real" if self.is_real else "simulated", "platform": "paper", "market_clock": MC.status(), "ai_ready": bool(study) and study["next_session"] == w.today.isoformat() and not self.learning_busy,
                    "study_companies": study["companies"] if study else None, "date": w.today.isoformat(), "weekday": w.today.strftime("%A"), "bar": b, "bars": BARS, "time": _clock_label(min(b, BARS)),
                    "session": "OPEN" if 0 < b < BARS else ("PRE-OPEN" if b == 0 else "CLOSED"), "regime": str(w.regime), "running": self.running,
                    "interval": self.interval, "day_no": self.day_no, "learning_busy": self.learning_busy, "pending_days": self._pending_days,
                    "budget": t.plan.amount, "pending_budget": t.pending_budget, "plan": t.plan.as_dict(), "equity": _f(t.broker.equity()),
                    "pnl": _f(t.broker.equity() - t.plan.amount), "open_positions": len(t.broker.positions), "halted": t.broker.halted,
                    "halt_reason": t.halt_reason, "strategy": t.strategy_label, "universe": len(self.uni), "open_incidents": len(t.inc.open()),
                    "data_notice": notice, **live}

    # ------------------------------------------------------------------ real market data and platform
    def real_view(self) -> dict:
        return {**self.real.snapshot(), "clock": MC.status(), "platform": "paper", "real_trading_locked": True, "boot": self.boot, "data_mode": "real" if self.is_real else "simulated"}

    def set_platform(self, platform: str) -> dict:
        """Paper only. There is no real-order code in this project: it gets added only after the owner confirms they are satisfied with paper trading."""
        if platform != "paper":
            raise ValueError(REAL_LOCKED)
        return {"platform": "paper"}

    def set_budget(self, amount) -> dict:
        with self.lock:
            r = self.trader.set_budget(float(amount))
        r["viability"] = B.viability(float(amount))
        return r

    # ------------------------------------------------------------------ market overview
    def market(self) -> dict:
        with self.lock:
            w = self.w
            scan = self._scan()
            chg = (w.last / w.pc - 1) * 100
            big = w.tier == 0
            idx = float(np.mean(w.last[big] / w.pc[big]) * 100) if big.any() else 100.0
            adv, dec = int((chg > 0.05).sum()), int((chg < -0.05).sum())
            sect = []
            for si, name in enumerate(UN.SECTORS):
                m = w.sector == si
                if m.sum():
                    sect.append({"sector": name, "companies": int(m.sum()), "change_pct": _f(chg[m].mean())})
            sect.sort(key=lambda x: -x["change_pct"])
            ok = scan["ok"]
            order = np.argsort(np.where(ok, chg, np.nan))
            order = order[np.isfinite(np.where(ok, chg, np.nan)[order])]
            row = lambda i: {"symbol": w.symbols[i], "name": w.u[i]["name"], "ltp": _f(w.last[i]), "change_pct": _f(chg[i]), "tier": w.u[i]["tier"]}
            tiers = {}
            for k, name in enumerate(UN.TIERS):
                m = w.tier == k
                tiers[name] = {"companies": int(m.sum()), "change_pct": _f(chg[m].mean()) if m.any() else None}
            return {"index": {"name": "FREDASL Large-Cap 100 (equal weight)", "value": _f(idx), "change_pct": _f(idx - 100)},
                    "breadth": {"advancing": adv, "declining": dec, "unchanged": int(w.N - adv - dec)}, "sectors": sect, "tiers": tiers,
                    "gainers": [row(int(i)) for i in order[::-1][:8]], "losers": [row(int(i)) for i in order[:8]], "regime": str(w.regime),
                    "bull_count": int(((scan["net"] > SIDE_BAND) & ok).sum()), "bear_count": int(((scan["net"] < -SIDE_BAND) & ok).sum()),
                    "locked_upper": int((w.locked == 1).sum()), "locked_lower": int((w.locked == -1).sum())}

    # ------------------------------------------------------------------ company list
    SORTS = {"symbol": None, "name": None, "ltp": "ltp", "change_pct": "chg", "mcap_cr": "mcap", "pe": "pe", "volume": "vol", "score": "net", "turnover_cr": "turn"}

    def companies(self, q: str = "", tier: str = "", sector: str = "", sort: str = "mcap_cr", order: str = "desc", page: int = 1, size: int = 40,
                  side: str = "", eligible: bool = False) -> dict:
        with self.lock:
            w, scan = self.w, self._scan()
            chg = (w.last / w.pc - 1) * 100
            net = scan["net"]
            m = np.ones(w.N, bool)
            if tier:
                m &= w.tier == UN.TIERS.index(tier) if tier in UN.TIERS else np.zeros(w.N, bool)
            if sector:
                m &= w.sector == UN.SECTORS.index(sector) if sector in UN.SECTORS else np.zeros(w.N, bool)
            if side == "bull":
                m &= (net > SIDE_BAND)
            elif side == "bear":
                m &= (net < -SIDE_BAND)
            if eligible:
                m &= scan["ok"]
            q = q.strip().lower()
            if q:
                m &= np.array([q in s.lower() or q in x["name"].lower() for s, x in zip(w.symbols, w.u)])
            ix = np.flatnonzero(m)
            mcap = np.array([x["mcap_cr"] for x in w.u], float)
            pe = np.array([x["pe"] if x["pe"] is not None else np.nan for x in w.u], float)
            keys = {"ltp": w.last, "chg": chg, "mcap": mcap, "pe": pe, "vol": w.vol_cum, "net": net, "turn": self.scr.d.turnover_cr}
            if sort in ("symbol", "name"):
                ix = sorted(ix, key=lambda i: (w.symbols[i] if sort == "symbol" else w.u[i]["name"].lower()), reverse=(order == "desc"))
                ix = np.array(ix, dtype=int)
            else:
                k = np.asarray(keys[self.SORTS.get(sort) or "mcap"], float)[ix]
                k = np.where(np.isfinite(k), k, -np.inf if order == "desc" else np.inf)
                ix = ix[np.argsort(-k if order == "desc" else k, kind="stable")]
            size = max(5, min(int(size), 200))
            pages = max(1, math.ceil(len(ix) / size))
            page = max(1, min(int(page), pages))
            sl = ix[(page - 1) * size: page * size]
            rows = [self._list_row(int(i), chg, net, scan) for i in sl]
            return {"total": int(len(ix)), "page": page, "pages": pages, "size": size, "rows": rows}

    def _list_row(self, i, chg, net, scan):
        w, u = self.w, self.w.u[i]
        spark = [_f(x) for x in w.C[i, -29:]] + [_f(w.last[i])]
        n = float(net[i])
        return {"symbol": w.symbols[i], "name": u["name"], "sector": u["sector"], "tier": u["tier"], "ltp": _f(w.last[i]), "change_pct": _f(chg[i]),
                "volume": int(w.vol_cum[i]), "mcap_cr": u["mcap_cr"], "pe": u["pe"], "score": _f(n), "eligible": bool(scan["ok"][i]),
                "side": "BULL" if n > SIDE_BAND else "BEAR" if n < -SIDE_BAND else "NEUTRAL", "locked": int(w.locked[i]), "spark": spark,
                "turnover_cr": _f(self.scr.d.turnover_cr[i])}

    # ------------------------------------------------------------------ company detail
    def company(self, symbol: str) -> dict:
        with self.lock:
            w = self.w
            if symbol not in w.idx:
                raise KeyError(symbol)
            i = w.idx[symbol]
            scan = self._scan()
            u = w.u[i]
            n = 120
            d = w.daily_df(i, n)
            o, h, l, c, v = (d[k].values for k in "ohlcv")
            ema20, ema50 = ind.ema(d["c"], 20).values, ind.ema(d["c"], 50).values
            rsi = ind.rsi(d["c"], 14).values
            candles = [{"d": r.day, "o": _f(r.o), "h": _f(r.h), "l": _f(r.l), "c": _f(r.c), "v": int(r.v)} for r in d.itertuples()]
            if w.b > 0:                                           # today's forming candle, like a live chart
                candles.append({"d": w.today.isoformat(), "o": _f(w.day_open[i]), "h": _f(w.day_hi[i]), "l": _f(w.day_lo[i]), "c": _f(w.last[i]),
                                "v": int(w.vol_cum[i]), "live": True})
            today = w.today_df(i)
            intraday = [{"t": _clock_label(k), "o": _f(r.o), "h": _f(r.h), "l": _f(r.l), "c": _f(r.c), "v": int(r.v)} for k, r in enumerate(today.itertuples())]
            lv = P.sr_levels(w.H[i], w.L[i], w.C[i])
            sup, res = P.nearest_levels(lv, float(w.last[i]))
            ph, pl, pc_ = float(w.H[i, -1]), float(w.L[i, -1]), float(w.C[i, -1])
            pats_all = P.scan_series(o[-60:], h[-60:], l[-60:], c[-60:])
            for p_ in pats_all:
                p_["i"] += n - 60
            hi52, lo52 = float(w.H[i].max()), float(w.L[i].min())
            peers = [j for j in np.flatnonzero((w.sector == w.sector[i]) & (np.arange(w.N) != i))]
            peers = sorted(peers, key=lambda j: -(w.u[j]["mcap_cr"] or w.u[j]["turnover_cr"]))[:6]
            q = w.quote(i)
            fund = {k: u[k] for k in ("pe", "eps", "pb", "book_value", "roe", "roce", "debt_equity", "div_yield", "promoter_pct", "sales_growth_pct",
                                      "profit_growth_pct", "face_value", "beta", "mcap_cr", "shares")}
            fund["market_cap_class"] = u["tier"]
            fund["source"] = u["data_source"]
            ob = [r for r in (self.trader.order_block + self.trader.ob_archive)[::-1] if r["symbol"] == symbol][:1]
            held = self.trader.broker.positions.get(symbol)
            return {"symbol": symbol, "name": u["name"], "exchange": u["exchange"], "bse_code": u["bse_code"], "sector": u["sector"],
                    "sector_verified": u["sector_verified"], "tier": u["tier"], "quote": q, "fundamentals": fund,
                    "range52": {"high": _f(hi52), "low": _f(lo52), "pct_from_high": _f((w.last[i] / hi52 - 1) * 100), "pct_from_low": _f((w.last[i] / lo52 - 1) * 100)},
                    "stats": {"avg_volume_20d": int(self.scr.d.avg_vol[i]), "turnover_cr_20d": _f(self.scr.d.turnover_cr[i]), "atr_pct": _f(self.scr.d.atr_pct[i] * 100),
                              "rsi14": _f(self.scr.d.rsi[i], 1), "ema20": _f(self.scr.d.ema20[i]), "ema50": _f(self.scr.d.ema50[i]),
                              "ret_5d_pct": _f(self.scr.d.ret5[i] * 100), "ret_20d_pct": _f(self.scr.d.ret20[i] * 100)},
                    "candles": candles, "ema20": [_f(x) for x in ema20] + ([None] if w.b > 0 else []), "ema50": [_f(x) for x in ema50] + ([None] if w.b > 0 else []),
                    "rsi": [_f(x, 1) for x in rsi], "intraday": intraday,
                    "patterns_recent": pats_all[-12:], "patterns_now": P.detect_last(o, h, l, c),
                    "chart_patterns": P.chart_patterns(o, h, l, c, v), "levels": lv,
                    "nearest": {"support": sup, "resistance": res}, "fibonacci": P.fibonacci(w.H[i], w.L[i]),
                    "pivots": {k: _f(x) for k, x in P.pivots_classic(ph, pl, pc_).items()}, "camarilla": {k: _f(x) for k, x in P.pivots_camarilla(ph, pl, pc_).items()},
                    "screen": {"score": _f(scan["net"][i]), "side": "BULL" if scan["net"][i] > SIDE_BAND else "BEAR" if scan["net"][i] < -SIDE_BAND else "NEUTRAL",
                               "eligible": bool(scan["ok"][i]), "factors": self.scr.explain(i)},
                    "peers": [{"symbol": w.symbols[j], "name": w.u[j]["name"], "pe": w.u[j]["pe"], "mcap_cr": w.u[j]["mcap_cr"], "change_pct": _f((w.last[j] / w.pc[j] - 1) * 100)} for j in peers],
                    "last_decision": ob[0] if ob else None,
                    "position": None if held is None else {"side": held.side, "qty": held.qty, "avg_price": _f(held.avg_price), "stop": held.stop_loss, "target": held.target}}

    def analyze(self, symbol: str) -> dict:
        with self.lock:
            if symbol not in self.w.idx:
                raise KeyError(symbol)
            if self.w.b < 1:
                raise ValueError("market has not opened yet - step the clock first")
            self._scan()
            return self.trader.analyze_only(symbol)

    # ------------------------------------------------------------------ screener / order block
    def screener(self, side: str = "bull", k: int = 25) -> dict:
        with self.lock:
            scan = self._scan()
            rows = self.scr.top(max(1, min(int(k), 100)), side, scan=scan)
            return {"side": side, "rows": rows, "bar": self.w.b, "time": _clock_label(self.w.b)}

    def order_block(self, status: str = "", history: bool = False) -> dict:
        with self.lock:
            recs = list(self.trader.order_block) + (list(self.trader.ob_archive) if history else [])
            if status:
                recs = [r for r in recs if r["status"] == status]
            recs = recs[::-1][:200]
            allr = self.trader.order_block
            why = {}
            for r in allr:
                if r["status"] == "REJECTED" and r["reasons"]:
                    k = r["reasons"][0].split(":")[0] if r["reasons"][0].startswith("side") else r["reasons"][0][:70]
                    why[k] = why.get(k, 0) + 1
            return {"by_reason": sorted(({"reason": k, "n": v} for k, v in why.items()), key=lambda x: -x["n"])[:6], "records": recs, "counts": {"analysed": len(allr), "executed": sum(r["status"] == "EXECUTED" for r in allr),
                                                "rejected": sum(r["status"] == "REJECTED" for r in allr)},
                    "scan_every_bars": 3, "note": "Every shortlisted company is analysed by the Technical, Fundamental and Quant engines (each with a Bull and Bear agent) "
                                                  "and a Master Judge. A trade needs every gate to pass AND the committee to agree with the screener's side."}

    # ------------------------------------------------------------------ portfolio
    def portfolio(self) -> dict:
        with self.lock:
            t = self.trader
            p = t.portfolio()
            trades = t.all_trades()[-150:][::-1]
            w = self.w
            for pos in p["positions"]:
                pos["name"] = w.u[w.idx[pos["symbol"]]]["name"]
                pos["notional"] = _f(pos["qty"] * pos["avg_price"])
            tr = [{"id": x["id"], "symbol": x["symbol"], "side": x["side"], "qty": x["qty"], "entry": x["entry_price"], "exit": x["exit_price"],
                   "net_pnl": x["net_pnl"], "costs": x["costs"], "reason": x["exit_reason"], "bars": x["bars_held"],
                   "strategy": (x.get("meta") or {}).get("strategy_version"), "closed_at": x["closed_at"]} for x in trades]
            curve = [{"t": a, "equity": b} for a, b in t.broker.equity_curve[-600:]]
            return {**p, "trades": tr, "equity_curve": curve, "days": t.day_log[-30:], "total_trades": len(t.all_trades()),
                    "invested": _f(sum(q.qty * q.avg_price for q in t.broker.positions.values())), "deployable": _f(t.deployable())}

    def trade(self, trade_id: str) -> dict:
        with self.lock:
            for x in self.trader.all_trades():
                if x["id"] == trade_id:
                    from engine.learning import analyze_failure
                    out = {k: x[k] for k in x if k != "meta"}
                    out["meta"] = x.get("meta")
                    out["investigation"] = analyze_failure(x) if x["net_pnl"] <= 0 else None
                    return out
        raise KeyError(trade_id)

    # ------------------------------------------------------------------ learning / audit / knowledge
    def learning(self) -> dict:
        with self.lock:
            st = self.brain.status()
            inc = self.trader.inc
            return {**st, "incidents": inc.items[-60:][::-1], "quarantined": {k: v["diagnosis"] for k, v in self.trader.guard.quarantined.items()},
                    "learning_busy": self.learning_busy, "reports": self.brain.reports[-10:][::-1],
                    "rules": {"allowed": "parameters and safe-expression rules, only after train/validation/unseen-test evidence; automatic rollback",
                              "forbidden": "editing Python source automatically (script bugs become incidents with a patch proposal for a human)"}}

    def release_stage(self, stage: str) -> dict:
        with self.lock:
            self.trader.guard.release(stage)
            for i in self.trader.inc.items:
                if i["stage"] == stage and not i["resolved"]:
                    i["resolved"] = True
            return {"released": stage}

    def resume_trading(self) -> dict:
        """Human acknowledgement after a kill-switch: only allowed when the audit is clean."""
        with self.lock:
            rep = AU.run_audit(self.trader, self.brain)
            if not rep["ok"]:
                return {"resumed": False, "reason": "audit still failing", "audit": rep}
            self.trader.broker.halted, self.trader.broker.halt_reason, self.trader.halt_reason = False, "", ""
            for i in self.trader.inc.items:
                if i["kind"] == "kill_switch":
                    i["resolved"] = True
            return {"resumed": True}

    def evaluation(self, refresh: bool = False) -> dict:
        if self.eval_cache is None or refresh:
            with self.lock:
                self.eval_cache = {**self.brain.evaluation(), "as_of": f"{self.w.today.isoformat()} bar {self.w.b}"}
        return self.eval_cache

    def audit(self) -> dict:
        with self.lock:
            return AU.run_audit(self.trader, self.brain)

    def knowledge(self) -> dict:
        ps = self.scr.pattern_stats
        pats = [{"name": k, "bias": v[0], "kind": v[1], "prior": v[2], "description": v[3], "measured": ps.get(k)} for k, v in P.KNOWLEDGE.items()]
        return {"candlestick_patterns": pats, "chart_patterns": [{"name": k, "bias": v[0], "description": v[1]} for k, v in P.CHART_KNOWLEDGE.items()], "glossary": GLOSSARY,
                "honesty": "Textbook patterns are only trusted as far as they are MEASURED. Each pattern's forward return is tested on this market's data with a strict "
                           "significance bar (Bonferroni-style); unproven patterns get a small weight. Re-measured on all companies after every session.",
                "pipeline": ["Screener scores all companies (trend, RSI, 20-day breakout, patterns, gap, VWAP, volume, momentum)",
                             "Eligibility: turnover, price, not circuit-locked, sane volatility", "Technical / Fundamental / Quant engines each argue Bull vs Bear",
                             "Master Judge applies hard gates (risk, R:R, costs, session, data freshness)", "Side must agree with screener; reward must be >= 3x costs",
                             "Budget sizing: cash only, never above the amount you set", "Paper order with mandatory stop-loss; all positions closed by 15:15",
                             "Every loss is investigated; fixes are tested on unseen data before use; live results can trigger rollback",
                             "After every close, all company history is re-studied and new factor weights are used only if they raise accuracy on unseen days"]}

    def reports(self) -> dict:
        with self.lock:
            return {"days": self.trader.day_log[::-1][:60], "by_regime": self._by_regime(), "summary": self.trader.summary()}

    def _by_regime(self):
        out = {}
        for t in self.trader.all_trades():
            k = str((t.get("meta") or {}).get("regime") or "unknown")
            o = out.setdefault(k, {"trades": 0, "net_pnl": 0.0, "wins": 0})
            o["trades"] += 1
            o["net_pnl"] = round(o["net_pnl"] + t["net_pnl"], 2)
            o["wins"] += t["net_pnl"] > 0
        return out
