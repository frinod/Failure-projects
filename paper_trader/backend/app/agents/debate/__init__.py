"""
app/agents/debate
=================
Bull / Bear / Boss-Judge trade debate protocol.

Bull and Bear agents argue a proposed long trade by citing specific evidence
from the AnalysisBundle (technical signals, Monte Carlo probability odds,
support/resistance, reward:risk). The Boss Judge weighs both cases against
pre-defined risk criteria and rules APPROVE / REJECT / ABSTAIN, or requests
more proof (NEEDS_PROOF) when a side is under-evidenced.

Deterministic and auditable -- no LLM required. ABSTAIN is a valid, honest
outcome. Nothing claims certainty.
"""
from app.agents.debate.protocol import (
    BearCase,
    BullCase,
    DebateResult,
    DebateVerdict,
    EvidenceItem,
    JudgeRuling,
    RiskCriteria,
    Side,
)
from app.agents.debate.agents import BearAgent, BossJudgeAgent, BullAgent
from app.agents.debate.orchestrator import DebateOrchestrator

__all__ = [
    "BearCase", "BullCase", "DebateResult", "DebateVerdict", "EvidenceItem",
    "JudgeRuling", "RiskCriteria", "Side",
    "BearAgent", "BossJudgeAgent", "BullAgent", "DebateOrchestrator",
]
