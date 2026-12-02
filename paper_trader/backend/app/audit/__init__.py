"""
app/audit
=========
Multi-agent code audit system.

Mirrors the Bull/Bear/Boss-Judge trade-debate pattern, applied to auditing
the project's own source code:

  - CompletenessAgent (advocate): argues the code satisfies the requirements,
    citing concrete static-analysis evidence.
  - VulnerabilityAgent (critic): argues the code is incomplete or flawed,
    citing parse errors, stubs, risky patterns, and failing/absent tests.
  - BossJudgeAgent (judge): weighs both cases and rules APPROVE or
    RETURN_FOR_FIXES with a specific, actionable fix list.

Honesty
-------
  Every claim is backed by a real, reproducible static-analysis signal
  (AST parse, import resolution, pattern scan, pytest run). The agents do not
  "understand" intent the way a human reviewer does; they report verifiable
  facts. NEEDS_INFO is a valid outcome when a check cannot run.
"""
from app.audit.collectors import ScanReport, scan_project
from app.audit.protocol import (
    AuditRuling,
    AuditVerdict,
    CompletenessCase,
    Finding,
    Severity,
    VulnerabilityCase,
)
from app.audit.agents import BossJudgeAgent, CompletenessAgent, VulnerabilityAgent
from app.audit.orchestrator import AuditOrchestrator, run_once, watch

__all__ = [
    "ScanReport", "scan_project",
    "AuditRuling", "AuditVerdict", "CompletenessCase", "Finding", "Severity",
    "VulnerabilityCase",
    "BossJudgeAgent", "CompletenessAgent", "VulnerabilityAgent",
    "AuditOrchestrator", "run_once", "watch",
]
