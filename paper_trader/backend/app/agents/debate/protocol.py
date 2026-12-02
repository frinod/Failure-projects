"""
app/agents/debate/protocol.py
=============================
Data model for the Bull / Bear / Boss-Judge debate. Pure dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class DebateVerdict(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    ABSTAIN = "abstain"
    NEEDS_PROOF = "needs_proof"


class Side(str, Enum):
    BULL = "bull"
    BEAR = "bear"
    NEUTRAL = "neutral"


@dataclass
class EvidenceItem:
    """One auditable piece of evidence cited by an agent."""
    source: str                # which bundle field / metric
    value: Any
    claim: str
    supports: Side = Side.NEUTRAL
    weight: float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {"source": self.source, "value": self.value, "claim": self.claim,
                "supports": self.supports.value, "weight": round(self.weight, 3)}


@dataclass
class _CaseBase:
    symbol: str = ""
    stance: Side = Side.NEUTRAL
    thesis: str = ""
    evidence: List[EvidenceItem] = field(default_factory=list)
    confidence: float = 0.0        # 0.0-1.0 probability-weighted
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def total_weight(self) -> float:
        return round(sum(e.weight for e in self.evidence), 3)

    def to_dict(self) -> Dict[str, Any]:
        return {"symbol": self.symbol, "stance": self.stance.value,
                "thesis": self.thesis, "confidence": round(self.confidence, 3),
                "total_weight": self.total_weight,
                "evidence": [e.to_dict() for e in self.evidence]}


@dataclass
class BullCase(_CaseBase):
    def __post_init__(self) -> None:
        self.stance = Side.BULL


@dataclass
class BearCase(_CaseBase):
    def __post_init__(self) -> None:
        self.stance = Side.BEAR


@dataclass
class RiskCriteria:
    """Pre-defined risk-management thresholds the judge checks before ruling."""
    min_reward_risk: float = 1.5
    min_evidence_items: int = 3
    min_net_edge: float = 0.15      # bull_conf - bear_conf to approve
    block_on_data_problem: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {"min_reward_risk": self.min_reward_risk,
                "min_evidence_items": self.min_evidence_items,
                "min_net_edge": self.min_net_edge,
                "block_on_data_problem": self.block_on_data_problem}


@dataclass
class JudgeRuling:
    verdict: DebateVerdict
    symbol: str
    rationale: str = ""
    net_edge: float = 0.0
    confidence: float = 0.0
    clarifications: List[str] = field(default_factory=list)
    criteria_checked: Dict[str, Any] = field(default_factory=dict)
    round_index: int = 0

    @property
    def is_final(self) -> bool:
        return self.verdict != DebateVerdict.NEEDS_PROOF

    def to_dict(self) -> Dict[str, Any]:
        return {"verdict": self.verdict.value, "symbol": self.symbol,
                "rationale": self.rationale, "net_edge": round(self.net_edge, 3),
                "confidence": round(self.confidence, 3),
                "clarifications": self.clarifications,
                "criteria_checked": self.criteria_checked,
                "round_index": self.round_index}


@dataclass
class DebateResult:
    symbol: str
    verdict: DebateVerdict
    final_ruling: Optional[JudgeRuling] = None
    bull_case: Optional[BullCase] = None
    bear_case: Optional[BearCase] = None
    rounds: List[JudgeRuling] = field(default_factory=list)
    elapsed_ms: float = 0.0
    error: Optional[str] = None

    @property
    def approved(self) -> bool:
        return self.verdict == DebateVerdict.APPROVE

    def to_dict(self) -> Dict[str, Any]:
        return {"symbol": self.symbol, "verdict": self.verdict.value,
                "approved": self.approved,
                "final_ruling": self.final_ruling.to_dict() if self.final_ruling else None,
                "bull_case": self.bull_case.to_dict() if self.bull_case else None,
                "bear_case": self.bear_case.to_dict() if self.bear_case else None,
                "rounds": [r.to_dict() for r in self.rounds],
                "elapsed_ms": round(self.elapsed_ms, 3), "error": self.error}
