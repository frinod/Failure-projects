"""
app/ai/agents/debate/protocol.py
================================
Data model for the Bull / Bear / Boss-Judge trade debate.

Pure dataclasses -- no behaviour, no I/O, no LLM calls. These are the
typed messages that flow between the debate agents and the orchestrator.

Design notes
------------
  - EvidenceItem makes every claim auditable: it carries the source field
    from ForecastResult, the raw value, and which side it supports. This is
    the "cross-verify every calculation" requirement made concrete.
  - Confidence is always 0.0-1.0 and is probability-weighted, never a
    guarantee. The judge can ABSTAIN -- an honest no-decision.
  - RiskCriteria encodes the pre-defined risk-management thresholds the
    judge checks against before issuing a ruling.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class DebateVerdict(str, Enum):
    """Final ruling from the Boss Judge."""
    APPROVE      = "approve"        # take the trade
    REJECT       = "reject"         # do not take the trade
    ABSTAIN      = "abstain"        # insufficient edge either way -- honest no-trade
    NEEDS_PROOF  = "needs_proof"    # intermediate: judge wants clarification


class Side(str, Enum):
    BULL    = "bull"
    BEAR    = "bear"
    NEUTRAL = "neutral"


@dataclass
class EvidenceItem:
    """
    One auditable piece of evidence cited by an agent.

    source:   the ForecastResult field or derived metric (e.g. "prob_up",
              "mtf_confluence", "rsi"). Makes the claim traceable.
    value:    the raw value as seen at debate time.
    claim:    the agent's interpretation in plain language.
    supports: which side this evidence favours.
    weight:   0.0-1.0 -- how strongly it bears on the decision.
    """
    source:   str
    value:    Any
    claim:    str
    supports: Side  = Side.NEUTRAL
    weight:   float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source":   self.source,
            "value":    self.value,
            "claim":    self.claim,
            "supports": self.supports.value,
            "weight":   round(self.weight, 3),
        }


@dataclass
class _CaseBase:
    """Shared structure for the Bull and Bear cases."""
    symbol:      str                      = ""
    stance:      Side                     = Side.NEUTRAL
    thesis:      str                      = ""
    evidence:    List[EvidenceItem]       = field(default_factory=list)
    confidence:  float                    = 0.0   # 0.0-1.0, probability-weighted
    rebuttal:    str                      = ""    # response to the other side / judge
    metadata:    Dict[str, Any]           = field(default_factory=dict)

    @property
    def total_weight(self) -> float:
        """Sum of evidence weights -- a rough strength-of-case signal."""
        return round(sum(e.weight for e in self.evidence), 3)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol":     self.symbol,
            "stance":     self.stance.value,
            "thesis":     self.thesis,
            "evidence":   [e.to_dict() for e in self.evidence],
            "confidence": round(self.confidence, 3),
            "total_weight": self.total_weight,
            "rebuttal":   self.rebuttal,
        }


@dataclass
class BullCase(_CaseBase):
    """The case FOR taking the trade."""
    def __post_init__(self) -> None:
        self.stance = Side.BULL


@dataclass
class BearCase(_CaseBase):
    """The case AGAINST taking the trade."""
    def __post_init__(self) -> None:
        self.stance = Side.BEAR


@dataclass
class RiskCriteria:
    """
    Pre-defined risk-management thresholds the Boss Judge checks before ruling.
    Conservative defaults -- the judge will not approve marginal setups.
    """
    min_model_confidence:   float = 55.0   # ForecastResult.confidence (0-100)
    min_reward_risk:        float = 1.5     # (target1-entry)/(entry-stop_loss)
    min_evidence_items:     int   = 3       # per side, else request more proof
    max_regime_warning:     bool  = True    # a regime warning blocks approval
    min_net_edge:           float = 0.15    # bull_conf - bear_conf to approve
    require_mtf_alignment:  bool  = False   # if True, MTF must not contradict

    def to_dict(self) -> Dict[str, Any]:
        return {
            "min_model_confidence":  self.min_model_confidence,
            "min_reward_risk":       self.min_reward_risk,
            "min_evidence_items":    self.min_evidence_items,
            "max_regime_warning":    self.max_regime_warning,
            "min_net_edge":          self.min_net_edge,
            "require_mtf_alignment": self.require_mtf_alignment,
        }


@dataclass
class JudgeRuling:
    """
    One ruling from the Boss Judge. May be a final verdict or a request
    for more proof (NEEDS_PROOF) with specific clarification questions.
    """
    verdict:        DebateVerdict
    symbol:         str
    rationale:      str                  = ""
    net_edge:       float                = 0.0   # bull_conf - bear_conf
    confidence:     float                = 0.0   # 0.0-1.0 in the ruling itself
    clarifications: List[str]            = field(default_factory=list)
    criteria_checked: Dict[str, Any]     = field(default_factory=dict)
    round_index:    int                  = 0
    metadata:       Dict[str, Any]       = field(default_factory=dict)

    @property
    def is_final(self) -> bool:
        return self.verdict != DebateVerdict.NEEDS_PROOF

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verdict":          self.verdict.value,
            "symbol":           self.symbol,
            "rationale":        self.rationale,
            "net_edge":         round(self.net_edge, 3),
            "confidence":       round(self.confidence, 3),
            "clarifications":   self.clarifications,
            "criteria_checked": self.criteria_checked,
            "round_index":      self.round_index,
        }


@dataclass
class DebateResult:
    """
    Full transcript + outcome of one debate, returned by the orchestrator.
    """
    symbol:       str
    verdict:      DebateVerdict
    final_ruling: Optional[JudgeRuling]     = None
    bull_case:    Optional[BullCase]        = None
    bear_case:    Optional[BearCase]        = None
    rounds:       List[JudgeRuling]         = field(default_factory=list)
    elapsed_ms:   float                     = 0.0
    error:        Optional[str]             = None
    metadata:     Dict[str, Any]            = field(default_factory=dict)

    @property
    def approved(self) -> bool:
        return self.verdict == DebateVerdict.APPROVE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol":       self.symbol,
            "verdict":      self.verdict.value,
            "approved":     self.approved,
            "final_ruling": self.final_ruling.to_dict() if self.final_ruling else None,
            "bull_case":    self.bull_case.to_dict() if self.bull_case else None,
            "bear_case":    self.bear_case.to_dict() if self.bear_case else None,
            "rounds":       [r.to_dict() for r in self.rounds],
            "elapsed_ms":   round(self.elapsed_ms, 3),
            "error":        self.error,
        }
