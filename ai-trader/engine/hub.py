"""Hub: wires feed + paper broker + committee + learner + time machine together.
Framework-free so it can be tested without Flask; server.py is a thin HTTP layer over it."""
import json
import os
import threading
import time

import pandas as pd

from . import backtest as bt
from . import indicators as ind
from . import learning as L
from . import timemachine as TM
from .data import FundamentalsStore, add_day, generate_universe
from .market import META, market_status
from .master import BUY, SELL, Orchestrator


class Hub:
    def __init__(self, feed, broker, data_dir: str, narrator=None, research_days: int = 250, sim_mode: bool = True, lock=None):
        os.makedirs(data_dir, exist_ok=True)
        self.feed, self.broker, self.sim_mode = feed, broker, sim_mode
        self.lock = lock or threading.RLock()      # shared with the HTTP layer: guards feed + broker
        self.journal = L.Journal(os.path.join(data_dir, "journal.db"))
        self.learner = L.Learner(self.journal)
        self.orch = Orchestrator(narrator, self.journal)
        self.fund = FundamentalsStore()
        self.auto = bool(self.journal.get("auto_trade", False))
        self.research_days = research_days
        self._ds = None
        self._ds_lock = threading.Lock()
        self.tm = TM.TimeMachine(self.learner, self.orch, self.dataset, lambda: list(self.broker.trades))
        self.last: dict = {}                 # symbol -> latest analysis
        self._last_bucket: dict = {}
        self.events: list = []
        self.jobs: dict = {}
        broker.listeners.append(self._on_trade)

    # ------------------------------------------------------------ plumbing
    def log(self, kind, text):
        self.events.append({"ts": time.time(), "kind": kind, "text": text})
        del self.events[:-200]

    def dataset(self):
        """Research history for backtests / replay. SIMULATED unless you load real CSVs into data/."""
        with self._ds_lock:
            if self._ds is None:
                syms = [s for s, m in META.items() if m["tradable"]]
                self._ds = bt.Dataset(generate_universe(days=self.research_days, seed=11, symbols=syms, edge=0.0))
            return self._ds

    def tradable(self):
        return [s for s, m in META.items() if m["tradable"] and s in self.feed.bars]

    def frame(self, sym, bars=None):
        bars = bars if bars is not None else self.feed.bars[sym]
        df = ind.resample(pd.DataFrame(bars), 5)
        return add_day(df)

    def _on_trade(self, trade):
        try:
            self.learner.on_trade(trade)
            mon = L.monitor_live(self.learner.registry, list(self.broker.trades))
            if mon["action"] == "rolled_back":
                self.log("rollback", mon["detail"])
        except Exception as e:                                  # learning must never break trading
            self.log("error", f"learner: {e!r}")

    # ------------------------------------------------------------ analysis / scanning
    def market_live(self):
        ms = market_status()
        return True if self.sim_mode else ms["is_live"]

    def analyze(self, sym, execute=False):
        with self.lock:
            return self._analyze(sym, execute)

    def _analyze(self, sym, execute=False):
        bars = list(self.feed.bars[sym])
        df = self.frame(sym, bars)
        idx = None
        try:
            idx = self.frame("NIFTY 50", list(self.feed.bars["NIFTY 50"]))
        except Exception:
            pass
        cur = self.learner.registry.current()
        a = self.orch.analyze(sym, df, fundamentals=self.fund.get(sym), broker=self.broker,
                              market_live=self.market_live(), data_fresh=True, index_df=idx,
                              strategy=(cur["strategy"], cur["params"]), strategy_version=cur["label"])
        self.last[sym] = a
        if execute and a["decision"] in (BUY, SELL):
            o, why = self.orch.execute(a, self.broker)
            a["execution"] = {"placed": o is not None, "reason": why}
            self.log("trade" if o else "skip", f"{sym}: {a['decision']} -> {why}")
        return a

    def scan(self):
        """Called by the ticker. Analyses each tradable symbol once per completed 5-minute bar. Orders only if auto-trading is ON."""
        n = 0
        for sym in self.tradable():
            t = self.feed.bars[sym][-1]["t"]
            if (t // 60 + 1) % 5 != 0 or self._last_bucket.get(sym) == t // 300:
                continue
            self._last_bucket[sym] = t // 300
            try:
                self.analyze(sym, execute=self.auto)
                n += 1
            except Exception as e:
                self.log("error", f"{sym}: {e!r}")
        return n

    def set_auto(self, on: bool):
        self.auto = bool(on)
        self.journal.set("auto_trade", self.auto)
        self.log("auto", "Auto paper-trading " + ("ENABLED" if on else "DISABLED"))

    # ------------------------------------------------------------ background jobs
    def start_job(self, name, fn):
        j = self.jobs.get(name)
        if j and j.get("running"):
            return False
        self.jobs[name] = {"running": True, "started": time.time(), "result": None, "error": None}

        def run():
            try:
                self.jobs[name]["result"] = fn()
            except Exception as e:
                self.jobs[name]["error"] = repr(e)
                self.log("error", f"{name}: {e!r}")
            finally:
                self.jobs[name]["running"] = False
                self.jobs[name]["finished"] = time.time()
        threading.Thread(target=run, daemon=True).start()
        return True

    def improve(self, strategy):
        seeds = self.learner.seeds("live") + self.learner.seeds("replay")
        syms = self.tradable()[:6]
        rep = L.improve(self.dataset(), self.journal, self.learner.registry, strategy, seeds=seeds, symbols=syms, n_random=16)
        self.journal.set("losses_since_improve", 0)
        self.log("improve", f"{strategy}: {rep['outcome']}")
        return rep

    def run_time_machine(self):
        return self.tm.run(symbols=self.tradable()[:6], improve_strategies=[self.learner.registry.active_name()])

    def maybe_autostart_time_machine(self):
        """Weekend/off-hours: kick the Time Machine off once per calendar day."""
        today = time.strftime("%Y-%m-%d")
        if self.tm.should_run() and self.journal.get("tm_last_day") != today and not self.jobs.get("timemachine", {}).get("running"):
            self.journal.set("tm_last_day", today)
            self.start_job("timemachine", self.run_time_machine)
            self.log("timemachine", "Market closed: Time Machine started")

    # ------------------------------------------------------------ payloads for the UI
    def agents_payload(self):
        with self.orch._lock:
            board = list(self.orch.board.values())
            hist = list(reversed(self.orch.history[-40:]))
        return {"board": board, "history": hist, "auto": self.auto, "events": list(reversed(self.events[-30:])),
                "sim_mode": self.sim_mode, "strategy": self.learner.registry.current()["label"]}

    def learning_payload(self):
        d = self.learner.dashboard(list(self.broker.trades))
        d["jobs"] = {k: {kk: vv for kk, vv in v.items() if kk != "result"} for k, v in self.jobs.items()}
        d["last_improvement"] = (self.jobs.get("improve") or {}).get("result")
        d["strategies"] = [{"name": n, "label": self.learner.registry.current(n)["label"]} for n in sorted({h["strategy"] for h in self.learner.registry.history()})]
        return d

    def flow_payload(self):
        """Per-symbol directional bias + committee verdict for the Market Flow view."""
        from . import analysis as A
        rows = []
        for sym in self.tradable():
            with self.lock:
                bars = list(self.feed.bars[sym][-3000:])
                q = self.feed.quote(sym)
            df = self.frame(sym, bars)
            b = A.bias_votes(df)
            if b is None:
                continue
            hi_l, lo_l = A._swing_levels(df["h"].values.astype(float), df["l"].values.astype(float))
            last = float(df["c"].iloc[-1])
            res = [x for x in hi_l if x > last]
            sup = [x for x in lo_l if x < last]
            a = self.last.get(sym)
            cand = (a or {}).get("candidate")
            rows.append({"symbol": sym, "name": q["name"], "ltp": q["ltp"], "change_pct": q["change_pct"], "vote": b["vote"], "score": b["vote"] / 6,
                         "parts": b["parts"], "closes": [round(float(x), 2) for x in df["c"].values[-75:]],
                         "support": round(max(sup), 2) if sup else None, "resistance": round(min(res), 2) if res else None,
                         "decision": (a or {}).get("decision"), "candidate": {k: cand[k] for k in ("side", "entry", "stop", "target", "rr")} if cand else None})
        rows.sort(key=lambda r: -r["score"])
        return {"rows": rows, "strategy": self.learner.registry.current()["label"], "auto": self.auto}
