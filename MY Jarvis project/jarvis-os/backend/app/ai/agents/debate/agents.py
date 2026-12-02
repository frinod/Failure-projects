"""
app/ai/agents/debate/agents.py
==============================
BullAgent, BearAgent, BossJudgeAgent -- the three debate personas.

Separation of concerns (the honesty guarantee)
----------------------------------------------
  - Evidence extraction and confidence scoring are DETERMINISTIC, computed
    directly from ForecastResult. They are auditable and reproducible and do
    not depend on any LLM. This is what keeps the numbers honest.
  - The LLMGateway is used ONLY to turn the extracted evidence into a readable
    thesis / rebuttal narrative. If the gateway is absent or fails, the agents
    fall back to a template narrative -- they never fabricate numbers.

Domain agnosticism
------------------
  The forecast travels in ctx.metadata["_forecast"] (dict or ForecastResult),
  matching the existing AnalystAgent convention. No first-class domain fields.

Resilience
----------
  execute() never raises. On any failure it returns an AgentResult with
  success=False and a safe (low-confidence / abstain) payload.
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.ai.agents.base import AgentPlan, AgentResult, BaseAgent, VerificationResult
from app.ai.agents.collaboration import AgentMessage, CollaborationContext
from app.ai.agents.debate.protocol import (
    BearCase,
    BullCase,
    DebateVerdict,
    EvidenceItem,
    JudgeRuling,
    RiskCriteria,
    Side,
)
from app.ai.prediction.forecasting import ForecastResult
from app.ai.runtime.context import ExecutionContext
from app.ai.runtime.llm_gateway import LLMGateway, LLMRequest
from app.core.llm import LLMMessage

logger = logging.getLogger(__name__)


# ── Shared helpers ──────────────────────────────────────────────────────────

def _load_forecast(context: ExecutionContext) -> ForecastResult:
    """Read the forecast from ctx.metadata, matching AnalystAgent convention."""
    raw = context.metadata.get("_forecast")
    if raw is None:
        return ForecastResult.unavailable("no_forecast_in_context")
    if isinstance(raw, ForecastResult):
        return raw
    if isinstance(raw, dict):
        return ForecastResult.from_dict(raw)
    return ForecastResult.unavailable("unrecognised_forecast_type")


def _reward_risk(fr: ForecastResult) -> Optional[float]:
    """Reward:risk ratio from entry/target/stop. None if not computable."""
    try:
        risk = abs(fr.entry_price - fr.stop_loss)
        reward = abs(fr.target1 - fr.entry_price)
        if risk <= 0:
            return None
        return round(reward / risk, 3)
    except Exception:
        return None


async def _narrate(
    gateway: Optional[LLMGateway],
    system_prompt: str,
    user_prompt: str,
    fallback: str,
) -> str:
    """
    Use the gateway to produce a narrative. Never raises.
    Returns `fallback` if no gateway is configured or the call fails.
    """
    if gateway is None:
        return fallback
    try:
        req = LLMRequest(
            messages=[
                LLMMessage(role="system", content=system_prompt),
                LLMMessage(role="user", content=user_prompt),
            ],
            temperature=0.4,
            max_tokens=400,
        )
        resp = await gateway.complete(req)
        content = (resp.content or "").strip()
        return content or fallback
    except Exception as exc:
        logger.debug("debate narrate failed, using fallback: %s", exc)
        return fallback


_HONESTY_RULES = (
    "You are a disciplined trading analyst. Never claim certainty or 100% "
    "accuracy. Speak in probability-weighted terms using 'Model indicates...' "
    "language. Cite only the evidence provided. Be concise (3-5 sentences)."
)


# ── BullAgent ───────────────────────────────────────────────────────────────

class BullAgent(BaseAgent):
    """Argues FOR taking the trade, citing bullish evidence from the forecast."""

    name:         str       = "bull"
    version:      str       = "1.0.0"
    capabilities: List[str] = ["debate", "bull_case"]

    def __init__(self, gateway: Optional[LLMGateway] = None) -> None:
        super().__init__()
        self._gateway = gateway

    def can_handle(self, context: ExecutionContext) -> bool:
        intent = context.metadata.get("intent_type", context.intent_type)
        return intent == "debate" or context.metadata.get("agent") == "bull"

    async def plan(self, context: ExecutionContext) -> AgentPlan:
        return AgentPlan(
            steps=[
                "Load forecast evidence from context.",
                "Extract bullish signals (direction, prob_up, MTF, TA, support).",
                "Score case confidence from evidence weights.",
                "Narrate the bull thesis in probability-weighted language.",
            ],
            estimated_confidence=0.6,
        )

    def build_case(self, context: ExecutionContext) -> BullCase:
        """Deterministic bull-case evidence extraction. No LLM."""
        fr = _load_forecast(context)
        case = BullCase(symbol=fr.symbol or context.metadata.get("symbol", ""))

        if not fr.is_valid:
            case.thesis = "Model indicates no valid forecast is available; no bullish case can be made."
            case.confidence = 0.0
            return case

        ev: List[EvidenceItem] = []

        if fr.direction == "UP":
            ev.append(EvidenceItem("direction", fr.direction,
                                   f"Model indicates an UP bias at {fr.confidence:.0f}% confidence.",
                                   Side.BULL, min(fr.confidence / 100.0, 1.0)))
        ev.append(EvidenceItem("prob_up", fr.prob_up,
                               f"Model indicates P(UP)={fr.prob_up:.0f}%.",
                               Side.BULL, fr.prob_up / 100.0))

        if fr.ta_signal == "BUY":
            ev.append(EvidenceItem("ta_signal", fr.ta_signal,
                                   f"Technical signal is BUY ({fr.ta_confidence:.0f}%).",
                                   Side.BULL, min(fr.ta_confidence / 100.0, 1.0)))
        if fr.trend in ("up", "bullish", "uptrend"):
            ev.append(EvidenceItem("trend", fr.trend,
                                   f"Trend reads {fr.trend}.", Side.BULL, 0.5))
        if fr.mtf_htf_signal in ("BUY", "UP", "bullish"):
            ev.append(EvidenceItem("mtf_htf_signal", fr.mtf_htf_signal,
                                   f"Higher-timeframe signal aligns bullish ({fr.mtf_confluence}).",
                                   Side.BULL, 0.6))
        if fr.supertrend in ("up", "bullish", "BUY"):
            ev.append(EvidenceItem("supertrend", fr.supertrend,
                                   "Supertrend is positive.", Side.BULL, 0.4))
        if fr.rsi is not None and fr.rsi < 40:
            ev.append(EvidenceItem("rsi", fr.rsi,
                                   f"RSI {fr.rsi:.0f} suggests oversold / rebound potential.",
                                   Side.BULL, 0.4))
        if fr.nearest_support and fr.entry_price:
            ev.append(EvidenceItem("nearest_support", fr.nearest_support,
                                   f"Price sits near support {fr.nearest_support:.2f}, limiting downside.",
                                   Side.BULL, 0.4))
        rr = _reward_risk(fr)
        if rr is not None and rr >= 1.0:
            ev.append(EvidenceItem("reward_risk", rr,
                                   f"Reward:risk is favourable at {rr:.2f}.", Side.BULL, 0.5))

        case.evidence = ev
        # Confidence: blend model P(UP) with averaged evidence weight, capped.
        avg_w = (sum(e.weight for e in ev) / len(ev)) if ev else 0.0
        case.confidence = round(min(0.5 * (fr.prob_up / 100.0) + 0.5 * avg_w, 0.95), 3)
        case.metadata = {"reward_risk": rr, "forecast_valid": True}
        return case

    async def execute(self, context: ExecutionContext) -> AgentResult:
        try:
            case = self.build_case(context)
            evidence_block = "\n".join(f"- {e.claim}" for e in case.evidence) or "- (no bullish evidence)"
            case.thesis = await _narrate(
                self._gateway,
                _HONESTY_RULES,
                f"Argue FOR taking a long trade in {case.symbol}. Evidence:\n{evidence_block}\n"
                f"Probability-weighted case confidence: {case.confidence:.0%}.",
                fallback=(f"Model indicates a bullish case for {case.symbol} at "
                          f"{case.confidence:.0%} weighted confidence. " + evidence_block.replace("\n", " ")),
            )
            self.record_request(success=True)

            bus = CollaborationContext.get_bus(context)
            if bus is not None:
                bus.publish(AgentMessage(sender=self.name, message_type="bull_case",
                                         payload=case.to_dict()))

            return AgentResult(
                agent_name=self.name,
                response=case.thesis,
                confidence=case.confidence,
                explanation=f"BullAgent cited {len(case.evidence)} evidence items.",
                metadata={"bull_case": case},
            )
        except Exception as exc:
            logger.debug("BullAgent.execute failed: %s", exc)
            self.record_request(success=False)
            return AgentResult(agent_name=self.name, response="", confidence=0.0,
                               success=False, error=str(exc),
                               metadata={"bull_case": BullCase(symbol="")})

    async def verify(self, result: AgentResult) -> VerificationResult:
        passed = result.success and "bull_case" in result.metadata
        return VerificationResult(passed=passed,
                                  critique="Bull case built." if passed else "Bull case missing.",
                                  retry=False)

    def confidence(self, result: AgentResult) -> float:
        return result.confidence

    def explain(self, result: AgentResult) -> str:
        return result.explanation

    async def learn(self, result: AgentResult, outcome: dict) -> None:
        pass


# ── BearAgent ───────────────────────────────────────────────────────────────

class BearAgent(BaseAgent):
    """Argues AGAINST taking the trade, citing risks and weak evidence."""

    name:         str       = "bear"
    version:      str       = "1.0.0"
    capabilities: List[str] = ["debate", "bear_case"]

    def __init__(self, gateway: Optional[LLMGateway] = None) -> None:
        super().__init__()
        self._gateway = gateway

    def can_handle(self, context: ExecutionContext) -> bool:
        intent = context.metadata.get("intent_type", context.intent_type)
        return intent == "debate" or context.metadata.get("agent") == "bear"

    async def plan(self, context: ExecutionContext) -> AgentPlan:
        return AgentPlan(
            steps=[
                "Load forecast evidence from context.",
                "Extract bearish / risk signals (prob_down, regime warning, weak R:R).",
                "Score case confidence from evidence weights.",
                "Narrate the bear thesis in probability-weighted language.",
            ],
            estimated_confidence=0.6,
        )

    def build_case(self, context: ExecutionContext) -> BearCase:
        """Deterministic bear-case evidence extraction. No LLM."""
        fr = _load_forecast(context)
        case = BearCase(symbol=fr.symbol or context.metadata.get("symbol", ""))

        if not fr.is_valid:
            # No valid forecast is itself a strong reason NOT to trade.
            case.thesis = "Model indicates no valid forecast; the prudent stance is to reject the trade."
            case.evidence = [EvidenceItem("forecast", "unavailable",
                                          "No valid model forecast is available.", Side.BEAR, 0.8)]
            case.confidence = 0.6
            return case

        ev: List[EvidenceItem] = []

        if fr.direction == "DOWN":
            ev.append(EvidenceItem("direction", fr.direction,
                                   f"Model indicates a DOWN bias at {fr.confidence:.0f}% confidence.",
                                   Side.BEAR, min(fr.confidence / 100.0, 1.0)))
        ev.append(EvidenceItem("prob_down", fr.prob_down,
                               f"Model indicates P(DOWN)={fr.prob_down:.0f}%.",
                               Side.BEAR, fr.prob_down / 100.0))
        if fr.prob_flat >= 40:
            ev.append(EvidenceItem("prob_flat", fr.prob_flat,
                                   f"High P(FLAT)={fr.prob_flat:.0f}% implies weak directional edge.",
                                   Side.BEAR, fr.prob_flat / 100.0))
        if fr.regime_warning:
            ev.append(EvidenceItem("regime_warning", fr.regime_warning,
                                   f"Regime warning: {fr.regime_warning}.", Side.BEAR, 0.8))
        if fr.ta_signal == "SELL":
            ev.append(EvidenceItem("ta_signal", fr.ta_signal,
                                   f"Technical signal is SELL ({fr.ta_confidence:.0f}%).",
                                   Side.BEAR, min(fr.ta_confidence / 100.0, 1.0)))
        if fr.mtf_htf_signal in ("SELL", "DOWN", "bearish"):
            ev.append(EvidenceItem("mtf_htf_signal", fr.mtf_htf_signal,
                                   f"Higher-timeframe signal contradicts long ({fr.mtf_confluence}).",
                                   Side.BEAR, 0.6))
        if fr.rsi is not None and fr.rsi > 70:
            ev.append(EvidenceItem("rsi", fr.rsi,
                                   f"RSI {fr.rsi:.0f} suggests overbought / pullback risk.",
                                   Side.BEAR, 0.4))
        if fr.wfv_accuracy is not None and fr.wfv_accuracy < 55:
            ev.append(EvidenceItem("wfv_accuracy", fr.wfv_accuracy,
                                   f"Walk-forward accuracy is weak ({fr.wfv_accuracy:.0f}%).",
                                   Side.BEAR, 0.6))
        rr = _reward_risk(fr)
        if rr is not None and rr < 1.5:
            ev.append(EvidenceItem("reward_risk", rr,
                                   f"Reward:risk is unattractive at {rr:.2f}.", Side.BEAR, 0.6))

        case.evidence = ev
        avg_w = (sum(e.weight for e in ev) / len(ev)) if ev else 0.0
        case.confidence = round(min(0.5 * (fr.prob_down / 100.0) + 0.5 * avg_w, 0.95), 3)
        case.metadata = {"reward_risk": rr, "forecast_valid": True}
        return case

    async def execute(self, context: ExecutionContext) -> AgentResult:
        try:
            case = self.build_case(context)
            evidence_block = "\n".join(f"- {e.claim}" for e in case.evidence) or "- (no bearish evidence)"
            case.thesis = await _narrate(
                self._gateway,
                _HONESTY_RULES,
                f"Argue AGAINST taking a long trade in {case.symbol}. Evidence:\n{evidence_block}\n"
                f"Probability-weighted case confidence: {case.confidence:.0%}.",
                fallback=(f"Model indicates a bearish / risk case for {case.symbol} at "
                          f"{case.confidence:.0%} weighted confidence. " + evidence_block.replace("\n", " ")),
            )
            self.record_request(success=True)

            bus = CollaborationContext.get_bus(context)
            if bus is not None:
                bus.publish(AgentMessage(sender=self.name, message_type="bear_case",
                                         payload=case.to_dict()))

            return AgentResult(
                agent_name=self.name,
                response=case.thesis,
                confidence=case.confidence,
                explanation=f"BearAgent cited {len(case.evidence)} evidence items.",
                metadata={"bear_case": case},
            )
        except Exception as exc:
            logger.debug("BearAgent.execute failed: %s", exc)
            self.record_request(success=False)
            return AgentResult(agent_name=self.name, response="", confidence=0.0,
                               success=False, error=str(exc),
                               metadata={"bear_case": BearCase(symbol="")})

    async def verify(self, result: AgentResult) -> VerificationResult:
        passed = result.success and "bear_case" in result.metadata
        return VerificationResult(passed=passed,
                                  critique="Bear case built." if passed else "Bear case missing.",
                                  retry=False)

    def confidence(self, result: AgentResult) -> float:
        return result.confidence

    def explain(self, result: AgentResult) -> str:
        return result.explanation

    async def learn(self, result: AgentResult, outcome: dict) -> None:
        pass


# ── BossJudgeAgent ────────────────────────────────────────────────────────────

class BossJudgeAgent(BaseAgent):
    """
    Weighs the Bull and Bear cases against RiskCriteria and rules
    APPROVE / REJECT / ABSTAIN, or NEEDS_PROOF (request clarification).
    """

    name:         str       = "boss_judge"
    version:      str       = "1.0.0"
    capabilities: List[str] = ["debate", "judge"]

    def __init__(self, gateway: Optional[LLMGateway] = None,
                 criteria: Optional[RiskCriteria] = None) -> None:
        super().__init__()
        self._gateway = gateway
        self._criteria = criteria or RiskCriteria()

    def can_handle(self, context: ExecutionContext) -> bool:
        intent = context.metadata.get("intent_type", context.intent_type)
        return intent == "debate" or context.metadata.get("agent") == "boss_judge"

    async def plan(self, context: ExecutionContext) -> AgentPlan:
        return AgentPlan(steps=["Read both cases.", "Check risk criteria.",
                                "Rule or request proof."], estimated_confidence=0.7)

    def rule(self, bull: BullCase, bear: BearCase, round_index: int = 0) -> JudgeRuling:
        """
        Deterministic ruling against RiskCriteria. No LLM -- auditable.
        Returns NEEDS_PROOF when either side is under-evidenced (first round only).
        """
        c = self._criteria
        fr_valid = bool(bull.metadata.get("forecast_valid")) or bool(bear.metadata.get("forecast_valid"))
        net_edge = round(bull.confidence - bear.confidence, 3)
        rr = bull.metadata.get("reward_risk") or bear.metadata.get("reward_risk")

        checks = {
            "net_edge": net_edge,
            "min_net_edge": c.min_net_edge,
            "reward_risk": rr,
            "min_reward_risk": c.min_reward_risk,
            "bull_evidence": len(bull.evidence),
            "bear_evidence": len(bear.evidence),
            "forecast_valid": fr_valid,
        }

        # No valid forecast -> reject outright (honest no-trade).
        if not fr_valid:
            return JudgeRuling(
                verdict=DebateVerdict.REJECT, symbol=bull.symbol or bear.symbol,
                rationale="Model indicates no valid forecast; rejecting on insufficient basis.",
                net_edge=net_edge, confidence=0.6, criteria_checked=checks, round_index=round_index,
            )

        # Under-evidenced: on earlier rounds, ask for proof; on the final
        # round, abstain honestly rather than approve on a thin basis.
        underevidenced = (len(bull.evidence) < c.min_evidence_items
                          or len(bear.evidence) < c.min_evidence_items)
        if underevidenced:
            missing = []
            if len(bull.evidence) < c.min_evidence_items:
                missing.append(f"Bull needs more evidence (has {len(bull.evidence)}, want {c.min_evidence_items}).")
            if len(bear.evidence) < c.min_evidence_items:
                missing.append(f"Bear needs more evidence (has {len(bear.evidence)}, want {c.min_evidence_items}).")
            if round_index == 0:
                return JudgeRuling(
                    verdict=DebateVerdict.NEEDS_PROOF, symbol=bull.symbol or bear.symbol,
                    rationale="Insufficient evidence from at least one side.",
                    net_edge=net_edge, confidence=0.3, clarifications=missing,
                    criteria_checked=checks, round_index=round_index,
                )
            return JudgeRuling(
                verdict=DebateVerdict.ABSTAIN, symbol=bull.symbol or bear.symbol,
                rationale="Evidence remained insufficient after clarification; standing aside.",
                net_edge=net_edge, confidence=0.4, clarifications=missing,
                criteria_checked=checks, round_index=round_index,
            )

        # Reward:risk gate.
        if rr is not None and rr < c.min_reward_risk:
            return JudgeRuling(
                verdict=DebateVerdict.REJECT, symbol=bull.symbol or bear.symbol,
                rationale=f"Reward:risk {rr:.2f} below required {c.min_reward_risk:.2f}.",
                net_edge=net_edge, confidence=0.6, criteria_checked=checks, round_index=round_index,
            )

        # Net-edge decision.
        if net_edge >= c.min_net_edge:
            return JudgeRuling(
                verdict=DebateVerdict.APPROVE, symbol=bull.symbol or bear.symbol,
                rationale=(f"Model indicates net bullish edge of {net_edge:.0%} "
                           f"(>= {c.min_net_edge:.0%}) with acceptable reward:risk."),
                net_edge=net_edge, confidence=round(min(bull.confidence, 0.9), 3),
                criteria_checked=checks, round_index=round_index,
            )
        if net_edge <= -c.min_net_edge:
            return JudgeRuling(
                verdict=DebateVerdict.REJECT, symbol=bull.symbol or bear.symbol,
                rationale=f"Model indicates net bearish edge of {net_edge:.0%}; rejecting the long.",
                net_edge=net_edge, confidence=round(min(bear.confidence, 0.9), 3),
                criteria_checked=checks, round_index=round_index,
            )

        # Too close to call -> abstain (an honest no-trade, not a failure).
        return JudgeRuling(
            verdict=DebateVerdict.ABSTAIN, symbol=bull.symbol or bear.symbol,
            rationale=(f"Net edge {net_edge:.0%} is within the neutral band "
                       f"(+/-{c.min_net_edge:.0%}); no clear edge, standing aside."),
            net_edge=net_edge, confidence=0.5, criteria_checked=checks, round_index=round_index,
        )

    async def execute(self, context: ExecutionContext) -> AgentResult:
        """
        Reads bull/bear cases from the collaboration bus (or ctx.metadata)
        and returns a ruling. The multi-round loop lives in DebateOrchestrator.
        """
        try:
            bull = context.metadata.get("_bull_case")
            bear = context.metadata.get("_bear_case")
            bus = CollaborationContext.get_bus(context)
            if (bull is None or bear is None) and bus is not None:
                bm = bus.latest("bull_case")
                rm = bus.latest("bear_case")
                if bull is None and bm is not None:
                    bull = BullCase(symbol=bm.payload.get("symbol", ""),
                                    confidence=bm.payload.get("confidence", 0.0),
                                    metadata={"forecast_valid": True})
                if bear is None and rm is not None:
                    bear = BearCase(symbol=rm.payload.get("symbol", ""),
                                    confidence=rm.payload.get("confidence", 0.0),
                                    metadata={"forecast_valid": True})
            bull = bull or BullCase(symbol=context.metadata.get("symbol", ""))
            bear = bear or BearCase(symbol=context.metadata.get("symbol", ""))

            ruling = self.rule(bull, bear, round_index=context.metadata.get("_round_index", 0))
            self.record_request(success=True)
            return AgentResult(
                agent_name=self.name,
                response=f"{ruling.verdict.value.upper()}: {ruling.rationale}",
                confidence=ruling.confidence,
                explanation=f"Net edge {ruling.net_edge:+.0%}; criteria checked.",
                metadata={"ruling": ruling},
            )
        except Exception as exc:
            logger.debug("BossJudgeAgent.execute failed: %s", exc)
            self.record_request(success=False)
            return AgentResult(agent_name=self.name, response="ABSTAIN", confidence=0.0,
                               success=False, error=str(exc),
                               metadata={"ruling": JudgeRuling(
                                   verdict=DebateVerdict.ABSTAIN,
                                   symbol=context.metadata.get("symbol", ""),
                                   rationale="Judge error; abstaining for safety.")})

    async def verify(self, result: AgentResult) -> VerificationResult:
        passed = "ruling" in result.metadata
        return VerificationResult(passed=passed,
                                  critique="Ruling produced." if passed else "No ruling.",
                                  retry=False)

    def confidence(self, result: AgentResult) -> float:
        return result.confidence

    def explain(self, result: AgentResult) -> str:
        return result.explanation

    async def learn(self, result: AgentResult, outcome: dict) -> None:
        pass
