"""The learning brain: watches every closed paper trade, finds out WHY losses happened, and changes only what it is allowed to change.

Allowed automatically : strategy parameters and safe-expression confirmation rules, each gated by train / validation / untouched-test
                        evidence and a multiple-testing margin; automatic ROLLBACK when live results fall significantly below promise;
                        pattern-weight re-measurement from data.
Never automatic       : editing Python source. Script bugs are detected (exceptions, broken invariants, accounting mismatch), contained,
                        diagnosed and written up as incidents with a patch proposal for a human.
"""
from __future__ import annotations
import time
from contextlib import nullcontext

from engine import learning as L
from . import history as H, research as R, evaluation as E
from .screener import measure_pattern_edge


class Brain:
    def __init__(self, trader, journal=None, strategy: str = "vote", dataset_days: int = 30, dataset_symbols: int = 36):
        self.t = trader
        self.learner = L.Learner(journal)
        self.reg = self.learner.registry
        self.strategy = strategy
        self.reg.set_active_name(strategy)
        self.researcher = R.Researcher(self.learner.journal, self.reg)
        self.dataset_days, self.dataset_symbols = dataset_days, dataset_symbols
        self.reports: list[dict] = []
        self.rollbacks: list[dict] = []
        self.last_study: dict | None = None
        self.sync()
        trader.trade_listeners.append(self.on_trade)

    # ---------------------------------------------------------------- strategy sync
    def sync(self):
        cur = self.reg.current(self.strategy)
        self.t.strategy = (self.strategy, dict(cur["params"]))
        self.t.strategy_label = cur["label"]

    # ---------------------------------------------------------------- per trade: investigate every loss
    def on_trade(self, trade: dict):
        self.learner.on_trade(trade)
        if trade["net_pnl"] <= 0:
            fails = self.learner.journal.failures("live", 1)
            if fails and fails[0].get("primary") == "LOGIC_ERROR":
                self.t.inc.add("logic_error", "accounting", fails[0]["summary"], "critical", trade_id=trade["id"],
                               patch_proposal="Review PaperBroker._close / compute_costs: net_pnl != gross_pnl - costs for this trade.")
                self.t._halt("accounting mismatch detected by loss investigation")

    # ---------------------------------------------------------------- all-company history
    def study_history(self, lock=None) -> dict | None:
        """Learn from every company's history and auto-test the result on unseen days; screener weights change only if the test passes."""
        with (lock or nullcontext()):
            rep = self.t.guard.run("history_study", lambda: H.study(self.t.w))
            if rep:
                self.t.scr.factor_weights = rep["weights"]
                self.last_study = rep
        return rep

    # ---------------------------------------------------------------- end of day
    def end_of_day(self, day: dict | None = None, lock=None) -> dict:
        out = {"day": (day or {}).get("day"), "actions": []}
        guard = self.t.guard.run
        ps = guard("pattern_edge", lambda: measure_pattern_edge(self.t.w, sample=self.t.w.N))
        if ps:
            self.t.scr.pattern_stats = ps
            out["actions"].append({"type": "pattern_edge", "significant": [k for k, v in ps.items() if v["significant"]]})
        study = self.study_history(lock)
        if study:
            out["actions"].append({"type": "history_study", "outcome": study["outcome"], "accuracy": study["baseline"]["accuracy"]})
        mon = guard("monitor_live", lambda: L.monitor_live(self.reg, self.t.all_trades(), self.strategy))
        if mon and mon.get("action") == "rolled_back":
            self.rollbacks.append(mon)
            self.t.inc.add("rollback", "learning", mon["detail"], "warning")
            out["actions"].append({"type": "rollback", **mon})
            self.sync()
        if self.learner.improvement_due():
            rep = guard("self_improve", lambda: self.improve_now(lock))
            if rep:
                out["actions"].append({"type": "improve", "outcome": rep["outcome"]})
        self.reports.append(out)
        return out

    def improve_now(self, lock=None) -> dict:
        """Investigate accumulated failures, test fixes and new rules on research data, promote only what survives unseen data.
        `lock` (optional) guards only the steps that touch live state; the long backtests run without it."""
        w = self.t.w
        with (lock or nullcontext()):
            ds = R.build_dataset(w, self.dataset_symbols, self.dataset_days)
        agg = L.aggregate_failures(self.learner.journal.failures("live", 300))
        param_rep = L.improve(ds, self.learner.journal, self.reg, self.strategy, seeds=self.learner.seeds(), n_random=12, min_trades=30)
        rule_rep = self.researcher.cycle(ds, self.strategy, agg["by_primary"])
        self.learner.journal.set("losses_since_improve", 0)
        with (lock or nullcontext()):
            self.sync()
        return {"outcome": f"params:{param_rep['outcome']} rules:{rule_rep['outcome']}", "params": param_rep, "rules": rule_rep, "causes": agg["by_primary"]}

    def evaluation(self, symbols=None) -> dict:
        ds = R.build_dataset(self.t.w, self.dataset_symbols, self.dataset_days)
        cur = self.reg.current(self.strategy)
        sp = ds.split()
        return {"strategy": cur["label"], "heatmap": E.sensitivity_heatmap(ds, self.strategy, cur["params"], sp["test"], symbols),
                "weaknesses": E.detect_weaknesses(self.t.all_trades())}

    def run_day(self) -> dict:
        day = self.t.run_day()
        day["learning"] = self.end_of_day(day)
        return day

    def status(self) -> dict:
        return {"dashboard": self.learner.dashboard(self.t.all_trades()), "research": self.researcher.log[-5:], "rollbacks": self.rollbacks[-5:], "study": self.last_study}
