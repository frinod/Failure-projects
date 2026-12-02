"""
app/agents/debate/three_tier.py
================================
Three-tier debate architecture:

  Tier 1: Three independent domain debates
    - TechnicalDebate   (TA Bull / TA Bear / TA Judge)
    - FundamentalDebate (FA Bull / FA Bear / FA Judge)
    - QuantDebate       (Quant Bull / Quant Bear / Quant Judge)

  Tier 2: Master debate
    - Master Bull (aggregates all three APPROVE verdicts)
    - Master Bear (aggregates all three REJECT/ABSTAIN verdicts)
    - Boss Judge  (final trading decision)

Each domain debate is independent and produces its own verdict.
The Master debate synthesises all three into a final APPROVE_BUY /
APPROVE_SELL / REJECT / WAIT / REQUEST_MORE_EVIDENCE decision.

All logic is deterministic and auditable. No LLM required.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from app.agents.base import AnalysisBundle
from app.agents.debate.protocol import (
    BearCase, BullCase, DebateResult, DebateVerdict,
    EvidenceItem, JudgeRuling, RiskCriteria, Side,
)


# ── Master verdict ────────────────────────────────────────────────────────────

class MasterVerdict(str, Enum):
    APPROVE_BUY = "approve_buy"
    APPROVE_SELL = "approve_sell"
    REJECT = "reject"
    WAIT_FOR_CONFIRMATION = "wait_for_confirmation"
    REQUEST_MORE_EVIDENCE = "request_more_evidence"


@dataclass
class DomainDebateResult:
    domain: str                      # technical / fundamental / quant
    verdict: DebateVerdict
    bull_confidence: float
    bear_confidence: float
    net_edge: float
    bull_evidence: List[Dict[str, Any]] = field(default_factory=list)
    bear_evidence: List[Dict[str, Any]] = field(default_factory=list)
    rationale: str = ""
    elapsed_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "verdict": self.verdict.value,
            "bull_confidence": round(self.bull_confidence, 3),
            "bear_confidence": round(self.bear_confidence, 3),
            "net_edge": round(self.net_edge, 3),
            "bull_evidence": self.bull_evidence,
            "bear_evidence": self.bear_evidence,
            "rationale": self.rationale,
            "elapsed_ms": round(self.elapsed_ms, 1),
        }


@dataclass
class MasterDebateResult:
    symbol: str
    verdict: MasterVerdict
    rationale: str
    confidence: float
    technical: Optional[DomainDebateResult] = None
    fundamental: Optional[DomainDebateResult] = None
    quant: Optional[DomainDebateResult] = None
    master_bull_thesis: str = ""
    master_bear_thesis: str = ""
    approving_domains: List[str] = field(default_factory=list)
    rejecting_domains: List[str] = field(default_factory=list)
    elapsed_ms: float = 0.0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "verdict": self.verdict.value,
            "rationale": self.rationale,
            "confidence": round(self.confidence, 3),
            "technical": self.technical.to_dict() if self.technical else None,
            "fundamental": self.fundamental.to_dict() if self.fundamental else None,
            "quant": self.quant.to_dict() if self.quant else None,
            "master_bull_thesis": self.master_bull_thesis,
            "master_bear_thesis": self.master_bear_thesis,
            "approving_domains": self.approving_domains,
            "rejecting_domains": self.rejecting_domains,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "error": self.error,
        }


# ── Domain debate runners ─────────────────────────────────────────────────────

def _run_technical_debate(bundle: AnalysisBundle) -> DomainDebateResult:
    start = time.monotonic()
    ta = bundle.ta
    bull_ev: List[EvidenceItem] = []
    bear_ev: List[EvidenceItem] = []

    if ta and ta.ok:
        # Bull evidence
        if ta.signal == "BUY":
            bull_ev.append(EvidenceItem("ta_signal", ta.signal,
                f"TA signal BUY (score {ta.score:+.2f})", Side.BULL, min(abs(ta.score), 1.0)))
        if ta.supertrend == "up":
            bull_ev.append(EvidenceItem("supertrend", "up", "Supertrend positive", Side.BULL, 0.5))
        if ta.rsi is not None and ta.rsi < 40:
            bull_ev.append(EvidenceItem("rsi", ta.rsi, f"RSI {ta.rsi:.0f} oversold", Side.BULL, 0.4))
        if ta.patterns:
            bulls = [p for p in ta.patterns if p.direction == "bullish"]
            if bulls:
                bull_ev.append(EvidenceItem("pattern", bulls[0].name,
                    f"Bullish pattern: {bulls[0].name}", Side.BULL, bulls[0].strength))
        if ta.nearest_support is not None:
            bull_ev.append(EvidenceItem("support", ta.nearest_support,
                f"Near support {ta.nearest_support:.2f}", Side.BULL, 0.4))
        if ta.macd_hist is not None and ta.macd_hist > 0:
            bull_ev.append(EvidenceItem("macd", ta.macd_hist, "MACD histogram positive", Side.BULL, 0.4))

        # Bear evidence
        if ta.signal == "SELL":
            bear_ev.append(EvidenceItem("ta_signal", ta.signal,
                f"TA signal SELL (score {ta.score:+.2f})", Side.BEAR, min(abs(ta.score), 1.0)))
        if ta.supertrend == "down":
            bear_ev.append(EvidenceItem("supertrend", "down", "Supertrend negative", Side.BEAR, 0.5))
        if ta.rsi is not None and ta.rsi > 70:
            bear_ev.append(EvidenceItem("rsi", ta.rsi, f"RSI {ta.rsi:.0f} overbought", Side.BEAR, 0.45))
        if ta.patterns:
            bears = [p for p in ta.patterns if p.direction == "bearish"]
            if bears:
                bear_ev.append(EvidenceItem("pattern", bears[0].name,
                    f"Bearish pattern: {bears[0].name}", Side.BEAR, bears[0].strength))
        if ta.nearest_resistance is not None:
            bear_ev.append(EvidenceItem("resistance", ta.nearest_resistance,
                f"Resistance at {ta.nearest_resistance:.2f}", Side.BEAR, 0.4))
        if ta.macd_hist is not None and ta.macd_hist < 0:
            bear_ev.append(EvidenceItem("macd", ta.macd_hist, "MACD histogram negative", Side.BEAR, 0.4))

    bull_conf = (sum(e.weight for e in bull_ev) / max(len(bull_ev), 1)) if bull_ev else 0.3
    bear_conf = (sum(e.weight for e in bear_ev) / max(len(bear_ev), 1)) if bear_ev else 0.3
    bull_conf = min(bull_conf, 0.95)
    bear_conf = min(bear_conf, 0.95)
    net = round(bull_conf - bear_conf, 3)

    if net >= 0.15 and len(bull_ev) >= 2:
        verdict = DebateVerdict.APPROVE
        rationale = f"TA domain: bullish edge {net:+.2f} with {len(bull_ev)} supporting signals."
    elif net <= -0.15 and len(bear_ev) >= 2:
        verdict = DebateVerdict.REJECT
        rationale = f"TA domain: bearish edge {net:+.2f} with {len(bear_ev)} risk signals."
    elif len(bull_ev) < 2 and len(bear_ev) < 2:
        verdict = DebateVerdict.NEEDS_PROOF
        rationale = "TA domain: insufficient evidence on both sides."
    else:
        verdict = DebateVerdict.ABSTAIN
        rationale = f"TA domain: net edge {net:+.2f} within neutral band."

    return DomainDebateResult(
        domain="technical", verdict=verdict,
        bull_confidence=round(bull_conf, 3), bear_confidence=round(bear_conf, 3),
        net_edge=net,
        bull_evidence=[e.to_dict() for e in bull_ev],
        bear_evidence=[e.to_dict() for e in bear_ev],
        rationale=rationale,
        elapsed_ms=round((time.monotonic() - start) * 1000, 1),
    )


def _run_fundamental_debate(bundle: AnalysisBundle) -> DomainDebateResult:
    start = time.monotonic()
    f = bundle.fundamental
    bull_ev: List[EvidenceItem] = []
    bear_ev: List[EvidenceItem] = []

    if f and f.ok:
        for sig in f.signals:
            sig_lower = sig.lower()
            if any(w in sig_lower for w in ("strong", "healthy", "low leverage", "growth", "value")):
                bull_ev.append(EvidenceItem("fundamental", sig, sig, Side.BULL, 0.5))
            elif any(w in sig_lower for w in ("weak", "high", "expensive", "shrinking", "loss")):
                bear_ev.append(EvidenceItem("fundamental", sig, sig, Side.BEAR, 0.5))

        if f.bias == "BULLISH":
            bull_ev.append(EvidenceItem("fa_bias", f.score,
                f"Overall fundamental bias BULLISH (score {f.score:+.2f})", Side.BULL,
                min(abs(f.score), 0.9)))
        elif f.bias == "BEARISH":
            bear_ev.append(EvidenceItem("fa_bias", f.score,
                f"Overall fundamental bias BEARISH (score {f.score:+.2f})", Side.BEAR,
                min(abs(f.score), 0.9)))

    bull_conf = (sum(e.weight for e in bull_ev) / max(len(bull_ev), 1)) if bull_ev else 0.3
    bear_conf = (sum(e.weight for e in bear_ev) / max(len(bear_ev), 1)) if bear_ev else 0.3
    bull_conf = min(bull_conf, 0.95)
    bear_conf = min(bear_conf, 0.95)
    net = round(bull_conf - bear_conf, 3)

    if f is None or not f.ok:
        return DomainDebateResult(
            domain="fundamental", verdict=DebateVerdict.NEEDS_PROOF,
            bull_confidence=0.3, bear_confidence=0.3, net_edge=0.0,
            rationale="Fundamental data unavailable — cannot assess.",
            elapsed_ms=round((time.monotonic() - start) * 1000, 1),
        )

    if net >= 0.15:
        verdict = DebateVerdict.APPROVE
        rationale = f"FA domain: bullish fundamentals (score {f.score:+.2f})."
    elif net <= -0.15:
        verdict = DebateVerdict.REJECT
        rationale = f"FA domain: bearish fundamentals (score {f.score:+.2f})."
    else:
        verdict = DebateVerdict.ABSTAIN
        rationale = f"FA domain: neutral fundamentals (score {f.score:+.2f})."

    return DomainDebateResult(
        domain="fundamental", verdict=verdict,
        bull_confidence=round(bull_conf, 3), bear_confidence=round(bear_conf, 3),
        net_edge=net,
        bull_evidence=[e.to_dict() for e in bull_ev],
        bear_evidence=[e.to_dict() for e in bear_ev],
        rationale=rationale,
        elapsed_ms=round((time.monotonic() - start) * 1000, 1),
    )


def _run_quant_debate(bundle: AnalysisBundle) -> DomainDebateResult:
    start = time.monotonic()
    mc = bundle.montecarlo
    risk = bundle.risk
    bull_ev: List[EvidenceItem] = []
    bear_ev: List[EvidenceItem] = []

    if mc and mc.ok:
        bull_ev.append(EvidenceItem("mc_prob_up", mc.prob_up,
            f"Monte Carlo P(up)={mc.prob_up:.0f}% over {mc.horizon} steps",
            Side.BULL, mc.prob_up / 100.0))
        if mc.prob_hit_target is not None and mc.prob_hit_target > 50:
            bull_ev.append(EvidenceItem("mc_hit_target", mc.prob_hit_target,
                f"P(hit target)={mc.prob_hit_target:.0f}%", Side.BULL, mc.prob_hit_target / 100.0))
        if mc.expected_return_pct > 0:
            bull_ev.append(EvidenceItem("mc_expected_return", mc.expected_return_pct,
                f"Expected return +{mc.expected_return_pct:.2f}%", Side.BULL, 0.5))

        bear_ev.append(EvidenceItem("mc_prob_down", mc.prob_down,
            f"Monte Carlo P(down)={mc.prob_down:.0f}%",
            Side.BEAR, mc.prob_down / 100.0))
        if mc.prob_hit_stop is not None and mc.prob_hit_stop > 40:
            bear_ev.append(EvidenceItem("mc_hit_stop", mc.prob_hit_stop,
                f"P(hit stop)={mc.prob_hit_stop:.0f}%", Side.BEAR, mc.prob_hit_stop / 100.0))
        if mc.expected_return_pct < 0:
            bear_ev.append(EvidenceItem("mc_expected_return", mc.expected_return_pct,
                f"Expected return {mc.expected_return_pct:.2f}%", Side.BEAR, 0.5))

    if risk:
        rr = risk.reward_risk
        if rr is not None:
            if rr >= 2.0:
                bull_ev.append(EvidenceItem("reward_risk", rr,
                    f"Reward:risk {rr:.2f} is excellent", Side.BULL, 0.7))
            elif rr >= 1.5:
                bull_ev.append(EvidenceItem("reward_risk", rr,
                    f"Reward:risk {rr:.2f} is acceptable", Side.BULL, 0.4))
            else:
                bear_ev.append(EvidenceItem("reward_risk", rr,
                    f"Reward:risk {rr:.2f} is below minimum", Side.BEAR, 0.6))
        if risk.max_drawdown_pct and risk.max_drawdown_pct > 30:
            bear_ev.append(EvidenceItem("drawdown", risk.max_drawdown_pct,
                f"Historical max drawdown {risk.max_drawdown_pct:.0f}% is high", Side.BEAR, 0.5))

    bull_conf = (sum(e.weight for e in bull_ev) / max(len(bull_ev), 1)) if bull_ev else 0.3
    bear_conf = (sum(e.weight for e in bear_ev) / max(len(bear_ev), 1)) if bear_ev else 0.3
    bull_conf = min(bull_conf, 0.95)
    bear_conf = min(bear_conf, 0.95)
    net = round(bull_conf - bear_conf, 3)

    if mc is None or not mc.ok:
        return DomainDebateResult(
            domain="quant", verdict=DebateVerdict.NEEDS_PROOF,
            bull_confidence=0.3, bear_confidence=0.3, net_edge=0.0,
            rationale="Quant data unavailable — cannot assess.",
            elapsed_ms=round((time.monotonic() - start) * 1000, 1),
        )

    if net >= 0.15:
        verdict = DebateVerdict.APPROVE
        rationale = f"Quant domain: favourable probability edge {net:+.2f}."
    elif net <= -0.15:
        verdict = DebateVerdict.REJECT
        rationale = f"Quant domain: unfavourable probability edge {net:+.2f}."
    else:
        verdict = DebateVerdict.ABSTAIN
        rationale = f"Quant domain: neutral probability edge {net:+.2f}."

    return DomainDebateResult(
        domain="quant", verdict=verdict,
        bull_confidence=round(bull_conf, 3), bear_confidence=round(bear_conf, 3),
        net_edge=net,
        bull_evidence=[e.to_dict() for e in bull_ev],
        bear_evidence=[e.to_dict() for e in bear_ev],
        rationale=rationale,
        elapsed_ms=round((time.monotonic() - start) * 1000, 1),
    )


# ── Master debate ─────────────────────────────────────────────────────────────

class ThreeTierDebateOrchestrator:
    """
    Runs three independent domain debates then synthesises them in a master
    Bull vs Bear vs Boss Judge decision.
    """

    def __init__(self, criteria: Optional[RiskCriteria] = None) -> None:
        self.criteria = criteria or RiskCriteria()

    async def run(self, bundle: AnalysisBundle,
                  include_fundamentals: bool = True) -> MasterDebateResult:
        start = time.monotonic()
        result = MasterDebateResult(
            symbol=bundle.symbol,
            verdict=MasterVerdict.REJECT,
            rationale="", confidence=0.0,
        )
        try:
            # Tier 1: domain debates
            ta_result = _run_technical_debate(bundle)
            fa_result = _run_fundamental_debate(bundle) if include_fundamentals else DomainDebateResult(
                domain="fundamental", verdict=DebateVerdict.ABSTAIN,
                bull_confidence=0.3, bear_confidence=0.3, net_edge=0.0,
                rationale="Fundamental analysis not requested.")
            q_result = _run_quant_debate(bundle)

            result.technical = ta_result
            result.fundamental = fa_result
            result.quant = q_result

            # Tier 2: master aggregation
            domains = [ta_result, fa_result, q_result]
            approving = [d.domain for d in domains if d.verdict == DebateVerdict.APPROVE]
            rejecting = [d.domain for d in domains
                         if d.verdict in (DebateVerdict.REJECT, DebateVerdict.ABSTAIN)]
            needs_more = [d.domain for d in domains if d.verdict == DebateVerdict.NEEDS_PROOF]

            result.approving_domains = approving
            result.rejecting_domains = rejecting

            # Master Bull thesis
            bull_points = []
            for d in domains:
                if d.verdict == DebateVerdict.APPROVE:
                    bull_points.append(f"{d.domain.title()}: {d.rationale}")
            result.master_bull_thesis = (
                "Master Bull: " + " | ".join(bull_points)
                if bull_points else "Master Bull: No domain approves the trade."
            )

            # Master Bear thesis
            bear_points = []
            for d in domains:
                if d.verdict in (DebateVerdict.REJECT, DebateVerdict.ABSTAIN):
                    bear_points.append(f"{d.domain.title()}: {d.rationale}")
            result.master_bear_thesis = (
                "Master Bear: " + " | ".join(bear_points)
                if bear_points else "Master Bear: No domain rejects the trade."
            )

            # Boss Judge final decision
            avg_bull = sum(d.bull_confidence for d in domains) / len(domains)
            avg_bear = sum(d.bear_confidence for d in domains) / len(domains)
            master_net = round(avg_bull - avg_bear, 3)
            result.confidence = round(min(avg_bull, 0.95), 3)

            # Check risk criteria
            rr = bundle.risk.reward_risk if bundle.risk else None
            rr_ok = rr is None or rr >= self.criteria.min_reward_risk

            if needs_more:
                result.verdict = MasterVerdict.REQUEST_MORE_EVIDENCE
                result.rationale = (
                    f"Boss Judge: {', '.join(needs_more)} domain(s) lack sufficient data. "
                    "Request more evidence before deciding."
                )
            elif not rr_ok:
                result.verdict = MasterVerdict.REJECT
                result.rationale = (
                    f"Boss Judge: Reward:risk {rr:.2f} below minimum {self.criteria.min_reward_risk:.2f}. "
                    "Trade rejected on risk management grounds."
                )
            elif len(approving) >= 2 and master_net >= 0.1:
                result.verdict = MasterVerdict.APPROVE_BUY
                result.rationale = (
                    f"Boss Judge: {len(approving)}/3 domains approve. "
                    f"Master net edge {master_net:+.2f}. APPROVE BUY."
                )
            elif len(rejecting) >= 2 and master_net <= -0.1:
                result.verdict = MasterVerdict.REJECT
                result.rationale = (
                    f"Boss Judge: {len(rejecting)}/3 domains reject/abstain. "
                    f"Master net edge {master_net:+.2f}. REJECT trade."
                )
            elif abs(master_net) < 0.1:
                result.verdict = MasterVerdict.WAIT_FOR_CONFIRMATION
                result.rationale = (
                    f"Boss Judge: Net edge {master_net:+.2f} is within neutral band. "
                    "Wait for clearer confirmation before entering."
                )
            else:
                result.verdict = MasterVerdict.WAIT_FOR_CONFIRMATION
                result.rationale = (
                    f"Boss Judge: Mixed signals across domains ({len(approving)} approve, "
                    f"{len(rejecting)} reject). Wait for alignment."
                )

        except Exception as exc:  # noqa: BLE001
            result.error = str(exc)
            result.verdict = MasterVerdict.REJECT
            result.rationale = f"Error during three-tier debate: {exc}"

        result.elapsed_ms = round((time.monotonic() - start) * 1000, 1)
        return result
