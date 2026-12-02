"""
app/ai/agents/debate
====================
Bull / Bear / Boss-Judge trade debate protocol.

A deliberative multi-agent layer that sits on top of the existing
ForecastResult (XGBoost + regime + MTF + TA). Three agents argue a trade:

  - BullAgent     -- argues FOR taking the trade, citing bullish evidence.
  - BearAgent     -- argues AGAINST, citing risks and weak evidence.
  - BossJudgeAgent-- weighs both cases against risk criteria and rules
                     APPROVE / REJECT / ABSTAIN, or REQUESTS more proof.

Honesty policy
--------------
  No agent claims certainty or "100% accuracy". Markets are stochastic.
  All output is probability-weighted and uses "Model indicates..." language.
  The judge may ABSTAIN when evidence is insufficient -- that is a valid,
  honest outcome, not a failure.
"""
from app.ai.agents.debate.protocol import (
    DebateVerdict,
    EvidenceItem,
    BullCase,
    BearCase,
    JudgeRuling,
    DebateResult,
    RiskCriteria,
)
from app.ai.agents.debate.agents import BullAgent, BearAgent, BossJudgeAgent
from app.ai.agents.debate.orchestrator import DebateOrchestrator

__all__ = [
    "DebateVerdict",
    "EvidenceItem",
    "BullCase",
    "BearCase",
    "JudgeRuling",
    "DebateResult",
    "RiskCriteria",
    "BullAgent",
    "BearAgent",
    "BossJudgeAgent",
    "DebateOrchestrator",
]
