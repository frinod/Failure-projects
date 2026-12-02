"""
app/audit/protocol.py
=====================
Data model for the code-audit debate. Pure dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AuditVerdict(str, Enum):
    APPROVE = "approve"                    # script satisfies goals
    RETURN_FOR_FIXES = "return_for_fixes"  # fix list issued
    NEEDS_INFO = "needs_info"              # a check could not run


class Severity(str, Enum):
    BLOCKER = "blocker"   # must fix before approval (parse error, failing test)
    MAJOR = "major"       # should fix (stub in shipped code, risky pattern)
    MINOR = "minor"       # nice to fix (TODO, missing docstring)


class Side(str, Enum):
    COMPLETENESS = "completeness"
    VULNERABILITY = "vulnerability"
    NEUTRAL = "neutral"


@dataclass
class Finding:
    """One auditable observation backed by a static-analysis signal."""
    source: str            # which collector produced it
    claim: str
    severity: Severity = Severity.MINOR
    supports: Side = Side.NEUTRAL
    location: str = ""     # file / line, if applicable

    def to_dict(self) -> Dict[str, Any]:
        return {"source": self.source, "claim": self.claim,
                "severity": self.severity.value, "supports": self.supports.value,
                "location": self.location}


@dataclass
class _CaseBase:
    stance: Side = Side.NEUTRAL
    thesis: str = ""
    findings: List[Finding] = field(default_factory=list)
    confidence: float = 0.0     # 0.0-1.0

    def to_dict(self) -> Dict[str, Any]:
        return {"stance": self.stance.value, "thesis": self.thesis,
                "confidence": round(self.confidence, 3),
                "findings": [f.to_dict() for f in self.findings]}


@dataclass
class CompletenessCase(_CaseBase):
    def __post_init__(self) -> None:
        self.stance = Side.COMPLETENESS


@dataclass
class VulnerabilityCase(_CaseBase):
    def __post_init__(self) -> None:
        self.stance = Side.VULNERABILITY


@dataclass
class FixItem:
    """One required change in the judge's fix list."""
    severity: Severity
    description: str
    location: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"severity": self.severity.value, "description": self.description,
                "location": self.location}


@dataclass
class AuditRuling:
    verdict: AuditVerdict
    rationale: str = ""
    fix_list: List[FixItem] = field(default_factory=list)
    confidence: float = 0.0
    criteria_checked: Dict[str, Any] = field(default_factory=dict)

    @property
    def approved(self) -> bool:
        return self.verdict == AuditVerdict.APPROVE

    def to_dict(self) -> Dict[str, Any]:
        return {"verdict": self.verdict.value, "rationale": self.rationale,
                "confidence": round(self.confidence, 3),
                "fix_list": [f.to_dict() for f in self.fix_list],
                "criteria_checked": self.criteria_checked}


@dataclass
class AuditResult:
    """Full transcript + outcome of one audit pass."""
    root: str
    verdict: AuditVerdict
    ruling: Optional[AuditRuling] = None
    completeness: Optional[CompletenessCase] = None
    vulnerability: Optional[VulnerabilityCase] = None
    scan: Dict[str, Any] = field(default_factory=dict)
    elapsed_ms: float = 0.0
    error: Optional[str] = None

    @property
    def approved(self) -> bool:
        return self.verdict == AuditVerdict.APPROVE

    def to_dict(self) -> Dict[str, Any]:
        return {"root": self.root, "verdict": self.verdict.value,
                "approved": self.approved,
                "ruling": self.ruling.to_dict() if self.ruling else None,
                "completeness": self.completeness.to_dict() if self.completeness else None,
                "vulnerability": self.vulnerability.to_dict() if self.vulnerability else None,
                "scan": self.scan, "elapsed_ms": round(self.elapsed_ms, 2),
                "error": self.error}
