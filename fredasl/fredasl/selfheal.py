"""Self-diagnosis and self-healing.

What it CAN do automatically
  * catch any exception inside a pipeline stage, keep trading safe, and diagnose it (type, location, likely cause, remedy)
  * quarantine a stage that keeps failing (it is skipped, never retried blindly) and report it
  * detect broken invariants (cash < 0, budget exceeded, accounting mismatch, missing stop, NaN prices) -> halt trading
  * revert a broken *rule script* (strategy expression / parameter set) to the last known good version
What it will NOT do: silently rewrite its own Python source. A source-code bug is reported with its diagnosis and a ready-made
patch proposal for a human, because an unreviewed self-edit of trading code is itself a risk.
"""
from __future__ import annotations
import math
import time
import traceback

HYPOTHESES = {
    "ZeroDivisionError": ("unguarded division", "add an epsilon / zero check before dividing"),
    "KeyError": ("missing field in a record", "validate the record has the field or use .get() with a safe default"),
    "IndexError": ("history shorter than expected", "check the series length before indexing"),
    "ValueError": ("bad or NaN input value", "sanitise inputs (np.nan_to_num / isfinite) before use"),
    "TypeError": ("None or wrong type reached a calculation", "guard against None values from missing data"),
    "FloatingPointError": ("overflow / invalid float operation", "clip inputs and use stable formulas"),
    "ExprError": ("invalid strategy rule expression", "revert to the last validated rule version"),
    "RejectedOrder": ("order broke a risk rule", "size the order down or skip - the rule is correct"),
}


def diagnose(exc: BaseException) -> dict:
    tb = traceback.extract_tb(exc.__traceback__)
    where = f"{tb[-1].filename.split('/')[-1]}:{tb[-1].lineno} in {tb[-1].name}" if tb else "unknown"
    cause, remedy = HYPOTHESES.get(type(exc).__name__, ("unexpected error", "inspect the traceback"))
    return {"type": type(exc).__name__, "message": str(exc)[:300], "where": where, "likely_cause": cause, "remedy": remedy,
            "line": tb[-1].line if tb else None}


class Incidents:
    def __init__(self, cap: int = 300):
        self.items: list[dict] = []
        self.cap = cap
        self._id = 0

    def add(self, kind: str, stage: str, message: str, severity: str = "warning", **extra) -> dict:
        self._id += 1
        rec = {"id": self._id, "ts": time.time(), "kind": kind, "stage": stage, "message": message, "severity": severity, "resolved": False, **extra}
        self.items.append(rec)
        del self.items[:-self.cap]
        return rec

    def open(self):
        return [i for i in self.items if not i["resolved"]]

    def resolve(self, iid: int, how: str = ""):
        for i in self.items:
            if i["id"] == iid:
                i["resolved"], i["resolution"] = True, how


class Guard:
    """Wrap a pipeline stage. Failures never propagate to the trading loop."""

    def __init__(self, incidents: Incidents, quarantine_after: int = 3):
        self.inc = incidents
        self.q_after = quarantine_after
        self.counts: dict[tuple, int] = {}
        self.quarantined: dict[str, dict] = {}

    def run(self, stage: str, fn, default=None):
        if stage in self.quarantined:
            return default
        try:
            return fn()
        except Exception as e:                       # noqa: BLE001 - the whole point is to contain any failure
            d = diagnose(e)
            sig = (stage, d["type"], d["where"])
            self.counts[sig] = self.counts.get(sig, 0) + 1
            n = self.counts[sig]
            patch = (f"# {d['where']}\n# Suspected: {d['likely_cause']}\n# Remedy: {d['remedy']}\n# Offending line: {d['line']}")
            self.inc.add("exception", stage, f"{d['type']}: {d['message']}", "error", diagnosis=d, occurrences=n, patch_proposal=patch)
            if n >= self.q_after:
                self.quarantined[stage] = {"since": time.time(), "diagnosis": d}
                self.inc.add("quarantine", stage, f"stage '{stage}' disabled after {n} identical failures", "critical", diagnosis=d)
            return default

    def release(self, stage: str):
        self.quarantined.pop(stage, None)
        for k in [k for k in self.counts if k[0] == stage]:
            self.counts.pop(k)


def check_invariants(broker, plan_amount: float, tol: float = 0.5) -> list[str]:
    """Hard truths that must hold at every moment. Any violation halts trading."""
    bad = []
    if broker.cash < -tol:
        bad.append(f"negative cash {broker.cash:.2f}")
    for p in broker.positions.values():
        if p.stop_loss is None:
            bad.append(f"{p.symbol}: open position without a stop-loss")
        if p.qty <= 0 or not math.isfinite(p.avg_price) or p.avg_price <= 0:
            bad.append(f"{p.symbol}: invalid position qty/price")
        if p.qty * p.avg_price > plan_amount * 1.02:
            bad.append(f"{p.symbol}: position notional {p.qty * p.avg_price:,.0f} exceeds budget {plan_amount:,.0f}")
    gross = sum(p.qty * p.avg_price for p in broker.positions.values())
    if gross > plan_amount * 1.02:
        bad.append(f"total exposure {gross:,.0f} exceeds budget {plan_amount:,.0f}")
    for t in broker.trades[-50:]:
        if abs(t["net_pnl"] - (t["gross_pnl"] - t["costs"])) > tol:
            bad.append(f"trade {t['id']}: net != gross - costs")
        if not all(math.isfinite(t[k]) and t[k] > 0 for k in ("entry_price", "exit_price")):
            bad.append(f"trade {t['id']}: non-finite or non-positive price")
    eq = broker.equity()
    if not math.isfinite(eq):
        bad.append("equity is not finite")
    return bad
