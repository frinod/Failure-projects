"""Debate framework shared by the Technical, Fundamental and Quantitative
engines: Bull agent -> Bear agent -> Judge, with evidence rounds.

Design rules:
  * Agents only produce CLAIMS that cite numbers (`evidence`).
  * The Judge never trusts those numbers: it recomputes them from raw data
    through an independent code path (`recompute`) and marks each claim
    verified / incorrect / unverifiable.
  * Approval needs verified strength on the Bull side, no unrebutted critical
    risk from the Bear side, and every hard gate passing. A persuasive Bull
    alone can never produce APPROVED.
  * The optional LLM narrator may add prose; it never changes numbers or decisions.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field, asdict
from typing import Optional

APPROVED, REJECTED, NEED_MORE, IMPROVE = "APPROVED", "REJECTED", "NEED MORE EVIDENCE", "IMPROVEMENT REQUIRED"
DECISIONS = (APPROVED, REJECTED, NEED_MORE, IMPROVE)


@dataclass
class Claim:
    id: str
    text: str
    weight: float                       # importance 0..1
    evidence: dict = field(default_factory=dict)   # metric -> cited value
    rebuts: Optional[str] = None        # id of the opposing claim this answers
    status: str = "unchecked"           # verified | incorrect | unverifiable
    note: str = ""


@dataclass
class Argument:
    agent: str
    side: str                           # "bull" | "bear"
    claims: list = field(default_factory=list)
    probability: Optional[float] = None  # claimed probability of success (bull)
    summary: str = ""
    round: int = 1


@dataclass
class Verdict:
    decision: str
    confidence: float
    bull_strength: float
    bear_strength: float
    rationale: list = field(default_factory=list)
    requested_evidence: list = field(default_factory=list)
    incorrect: list = field(default_factory=list)
    gates: list = field(default_factory=list)


def close(a, b, rel=1e-3, ab=1e-6) -> bool:
    if isinstance(a, bool) or isinstance(b, bool) or isinstance(a, str) or isinstance(b, str):
        return a == b
    if a is None or b is None:
        return a is b
    try:
        return math.isclose(float(a), float(b), rel_tol=rel, abs_tol=ab)
    except (TypeError, ValueError):
        return False


class EngineBase:
    name = "base"
    max_rounds = 2
    approve_margin = 0.5        # bull - bear verified strength needed to approve
    min_bull_claims = 2

    # ---- to be implemented by engines
    def facts(self, df, ctx) -> dict: raise NotImplementedError
    def candidate(self, facts, ctx) -> Optional[dict]: return ctx.get("candidate")
    def bull(self, facts, cand, extra, rnd, prev_bear=None) -> Argument: raise NotImplementedError
    def bear(self, facts, cand, bull, extra, rnd) -> Argument: raise NotImplementedError
    def recompute(self, df, ctx, cand, facts) -> dict: return {}
    def gates(self, facts, cand, bull, bear, truth, ctx) -> list: return []
    def evidence_for(self, key, df, ctx, cand, facts) -> dict: return {}
    def initial_extra(self, df, ctx, cand, facts) -> dict: return {}

    # ---- common Judge
    def verify(self, arg: Argument, truth: dict):
        for cl in arg.claims:
            if not cl.evidence:
                cl.status, cl.note = "unverifiable", "no numeric evidence cited"
                continue
            checked = [k for k in cl.evidence if k in truth]
            bad = [k for k in checked if not close(cl.evidence[k], truth[k])]
            if bad:
                cl.status = "incorrect"
                cl.note = "; ".join(f"{k}: cited {cl.evidence[k]} vs recomputed {truth[k]}" for k in bad)
            elif checked:
                cl.status, cl.note = "verified", ""
            else:
                cl.status, cl.note = "unverifiable", "judge has no independent source for this metric"

    @staticmethod
    def strength(arg: Argument, discount: dict | None = None) -> float:
        s = 0.0
        for cl in arg.claims:
            w = cl.weight * (discount or {}).get(cl.id, 1.0)
            s += w if cl.status == "verified" else (0.4 * w if cl.status == "unverifiable" else 0.0)
        return s

    def judge(self, rnd, facts, cand, bull, bear, truth, ctx, final_round) -> Verdict:
        self.verify(bull, truth)
        self.verify(bear, truth)
        rationale, requested = [], []
        # a verified bull rebuttal weakens the bear claim it answers
        discount = {}
        for cl in bull.claims:
            if cl.rebuts and cl.status == "verified":
                discount[cl.rebuts] = 0.3
                rationale.append(f"Bull rebuttal to '{cl.rebuts}' accepted (verified).")
        bs, es = self.strength(bull), self.strength(bear, discount)
        bad = [c for a in (bull, bear) for c in a.claims if c.status == "incorrect"]
        gates = self.gates(facts, cand, bull, bear, truth, ctx)
        failed = [g for g in gates if not g["ok"] and g.get("hard", True)]
        n_verified_bull = sum(1 for c in bull.claims if c.status == "verified")
        critical = [c for c in bear.claims if c.weight >= 0.8 and c.status == "verified" and discount.get(c.id, 1.0) > 0.5]
        missing = [g for g in gates if g.get("missing")]
        conf = abs(bs - es) / (bs + es) if (bs + es) else 0.0

        def v(decision, *why, req=None):
            return Verdict(decision, round(conf, 3), round(bs, 3), round(es, 3), rationale + list(why),
                           req or [], [{"claim": c.id, "note": c.note} for c in bad], gates)

        if bad:
            return v(IMPROVE, f"{len(bad)} claim(s) failed independent verification: " + ", ".join(c.id for c in bad))
        if missing:
            return v(NEED_MORE, *[g["detail"] for g in missing], req=[g["name"] for g in missing])
        if failed:
            return v(REJECTED, *[f"Gate failed: {g['name']} - {g['detail']}" for g in failed])
        if critical:
            return v(REJECTED, *[f"Unrebutted critical risk: {c.text}" for c in critical])
        if n_verified_bull < self.min_bull_claims:
            if final_round:
                return v(REJECTED, f"Only {n_verified_bull} verified supporting claims (need {self.min_bull_claims}).")
            return v(NEED_MORE, "Too few verified supporting claims.", req=["more_support"])
        if bs - es >= self.approve_margin:
            return v(APPROVED, f"Verified bull strength {bs:.2f} exceeds bear {es:.2f} by {bs - es:.2f} (needs {self.approve_margin}).")
        if es - bs >= self.approve_margin:
            return v(REJECTED, f"Bear case stronger ({es:.2f} vs {bs:.2f}).")
        if final_round:
            return v(REJECTED, f"Evidence inconclusive after {rnd} round(s) (bull {bs:.2f}, bear {es:.2f}).")
        return v(NEED_MORE, f"Close call (bull {bs:.2f}, bear {es:.2f}); requesting more evidence.", req=["tiebreak"])

    def run(self, symbol: str, df, ctx: dict) -> dict:
        """Full debate. Returns a JSON-safe record."""
        facts = self.facts(df, ctx)
        cand = self.candidate(facts, ctx)
        record = {"engine": self.name, "symbol": symbol, "candidate": cand, "facts": facts, "rounds": [], "verdict": None}
        if cand is None:
            v = Verdict(REJECTED, 0.0, 0.0, 0.0, ["No trade candidate: setup not strong enough."])
            record["verdict"] = asdict(v)
            return record
        extra, bear_prev = dict(self.initial_extra(df, ctx, cand, facts)), None
        for rnd in range(1, self.max_rounds + 1):
            bull = self.bull(facts, cand, extra, rnd, bear_prev)
            bear = self.bear(facts, cand, bull, extra, rnd)
            truth = self.recompute(df, ctx, cand, facts)
            verdict = self.judge(rnd, facts, cand, bull, bear, truth, ctx, rnd == self.max_rounds)
            record["rounds"].append({"round": rnd, "bull": asdict(bull), "bear": asdict(bear), "verdict": asdict(verdict)})
            if verdict.decision in (APPROVED, REJECTED) or rnd == self.max_rounds:
                break
            # Judge sends the agents back with specific evidence requests
            for key in verdict.requested_evidence:
                extra.update(self.evidence_for(key, df, ctx, cand, facts))
            if verdict.decision == IMPROVE:
                extra["revise"] = [c["claim"] for c in verdict.incorrect]
            bear_prev = bear
        record["verdict"] = record["rounds"][-1]["verdict"]
        return record
