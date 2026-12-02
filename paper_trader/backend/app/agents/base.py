"""
app/agents/base.py
==================
BaseAgent contract -- the "virtual employee" interface.

Every agent (validator, screener, debater, monitor) implements this. Agents
are deliberately small and single-purpose so their work is auditable. An
agent never raises: failures are returned as an AgentReport with ok=False.

Domain data flows through AnalysisBundle (see below), not as hidden state.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.quant.montecarlo import MonteCarloResult
from app.analysis.quant.risk import RiskAssessment
from app.analysis.technical.engine import TAResult
from app.connectors.base import CandleSeries, Quote


@dataclass
class AnalysisBundle:
    """
    Everything the agents need about one symbol, gathered once and shared.
    Agents read from this; they do not fetch data themselves.
    """
    symbol: str
    quote: Optional[Quote] = None
    daily: Optional[CandleSeries] = None
    intraday: Optional[CandleSeries] = None
    ta: Optional[TAResult] = None
    montecarlo: Optional[MonteCarloResult] = None
    risk: Optional[RiskAssessment] = None
    fundamental: Optional[Any] = None   # FundamentalResult (avoids import cycle)
    news: Optional[Any] = None          # NewsResult (avoids import cycle)
    # Proposed trade levels (filled by the screener / caller)
    entry: float = 0.0
    target: float = 0.0
    stop: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentReport:
    """One agent's output. Auditable and self-describing."""
    agent: str
    ok: bool = True
    summary: str = ""
    findings: List[str] = field(default_factory=list)
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    elapsed_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent": self.agent, "ok": self.ok, "summary": self.summary,
            "findings": self.findings, "data": self.data,
            "error": self.error, "elapsed_ms": round(self.elapsed_ms, 3),
        }


class BaseAgent(ABC):
    """Single-purpose analysis/validation worker."""

    name: str = "base"
    role: str = "worker"

    async def run(self, bundle: AnalysisBundle) -> AgentReport:
        """Wrap inspect() with timing and never-raise semantics."""
        start = time.monotonic()
        try:
            report = await self.inspect(bundle)
        except Exception as exc:  # noqa: BLE001 - agents must not crash the pipeline
            report = AgentReport(agent=self.name, ok=False,
                                 summary="agent error", error=str(exc))
        report.elapsed_ms = (time.monotonic() - start) * 1000
        return report

    @abstractmethod
    async def inspect(self, bundle: AnalysisBundle) -> AgentReport:
        """Do the agent's work and return a report. May be sync-style (no awaits)."""
