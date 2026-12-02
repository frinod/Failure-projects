"""
app/audit/agents.py
===================
CompletenessAgent (advocate), VulnerabilityAgent (critic), BossJudgeAgent.

All three reason over a ScanReport (real static-analysis facts). Deterministic
and auditable -- no LLM, no fabrication.
"""
from __future__ import annotations

from typing import List

from app.audit.collectors import ScanReport
from app.audit.protocol import (
    AuditRuling,
    AuditVerdict,
    CompletenessCase,
    Finding,
    FixItem,
    Severity,
    Side,
    VulnerabilityCase,
)


class CompletenessAgent:
    """Advocate: argues the code satisfies the project goals, citing evidence."""

    name = "completeness"

    def build_case(self, scan: ScanReport) -> CompletenessCase:
        case = CompletenessCase()
        findings: List[Finding] = []

        clean_modules = [m for m in scan.modules if m.parses]
        findings.append(Finding(
            "parse", f"{len(clean_modules)}/{scan.total_modules} modules parse cleanly.",
            Severity.MINOR, Side.COMPLETENESS))

        findings.append(Finding(
            "size", f"Project has {scan.total_loc} LOC across {scan.total_modules} modules "
                    f"(substantive implementation, not placeholders).",
            Severity.MINOR, Side.COMPLETENESS))

        non_stub = [m for m in scan.modules if m.parses and not m.stubs]
        findings.append(Finding(
            "stubs", f"{len(non_stub)}/{scan.total_modules} modules contain no stub functions.",
            Severity.MINOR, Side.COMPLETENESS))

        if scan.tests.ran and scan.tests.all_green:
            findings.append(Finding(
                "tests", f"Test suite is green: {scan.tests.passed} passed "
                         f"({scan.tests.summary}).",
                Severity.MINOR, Side.COMPLETENESS, location="tests/"))

        documented = [m for m in scan.modules if m.has_docstring]
        findings.append(Finding(
            "docs", f"{len(documented)}/{scan.total_modules} modules have a module docstring.",
            Severity.MINOR, Side.COMPLETENESS))

        case.findings = findings
        # Confidence: fraction of quality signals that are positive.
        signals = [
            len(scan.parse_failures) == 0,
            scan.tests.all_green,
            len(scan.all_stubs) == 0,
            len(scan.all_risky) == 0,
            scan.total_loc > 200,
        ]
        case.confidence = round(sum(1 for s in signals if s) / len(signals), 3)
        case.thesis = (f"The project is substantively complete: {len(clean_modules)} parsing "
                       f"modules, {scan.total_loc} LOC, and "
                       + ("a green test suite." if scan.tests.all_green
                          else "tests present but not all green."))
        return case


class VulnerabilityAgent:
    """Critic: searches for gaps, flaws, and risks, arguing the code is incomplete."""

    name = "vulnerability"

    def build_case(self, scan: ScanReport) -> VulnerabilityCase:
        case = VulnerabilityCase()
        findings: List[Finding] = []

        for m in scan.parse_failures:
            findings.append(Finding(
                "parse", f"Module fails to parse: {m.parse_error}",
                Severity.BLOCKER, Side.VULNERABILITY, location=m.path))

        if scan.tests.error:
            findings.append(Finding(
                "tests", f"Test suite could not run cleanly: {scan.tests.error}",
                Severity.BLOCKER, Side.VULNERABILITY, location="tests/"))
        elif scan.tests.ran and not scan.tests.all_green:
            findings.append(Finding(
                "tests", f"Tests not all green: {scan.tests.failed} failed, "
                         f"{scan.tests.errors} errors ({scan.tests.summary}).",
                Severity.BLOCKER, Side.VULNERABILITY, location="tests/"))
        elif not scan.tests.ran:
            findings.append(Finding(
                "tests", "No test suite was executed in this pass; correctness is unverified.",
                Severity.MINOR, Side.VULNERABILITY, location="tests/"))

        for stub in scan.all_stubs:
            findings.append(Finding(
                "stubs", f"Unfinished code: {stub}",
                Severity.MAJOR, Side.VULNERABILITY))

        for risky in scan.all_risky:
            findings.append(Finding(
                "risky", f"Risky pattern: {risky}",
                Severity.MAJOR, Side.VULNERABILITY))

        for todo in scan.all_todos[:20]:  # cap noise
            findings.append(Finding(
                "todo", f"Outstanding marker: {todo}",
                Severity.MINOR, Side.VULNERABILITY))

        undocumented = [m for m in scan.modules if m.parses and not m.has_docstring]
        if undocumented:
            findings.append(Finding(
                "docs", f"{len(undocumented)} module(s) lack a docstring.",
                Severity.MINOR, Side.VULNERABILITY))

        case.findings = findings
        blockers = sum(1 for f in findings if f.severity == Severity.BLOCKER)
        majors = sum(1 for f in findings if f.severity == Severity.MAJOR)
        # Confidence that the code is flawed scales with weighted issue count.
        weighted = blockers * 1.0 + majors * 0.3
        case.confidence = round(min(weighted / 3.0, 0.95), 3)
        if not findings:
            case.thesis = "No vulnerabilities, stubs, or failing tests found."
            case.confidence = 0.05
        else:
            case.thesis = (f"The code has {blockers} blocker(s) and {majors} major issue(s) "
                           f"that undermine completeness.")
        return case


class BossJudgeAgent:
    """Judge: weighs both cases and rules APPROVE or RETURN_FOR_FIXES."""

    name = "boss_judge"

    def rule(self, scan: ScanReport, comp: CompletenessCase,
             vuln: VulnerabilityCase) -> AuditRuling:
        blockers = [f for f in vuln.findings if f.severity == Severity.BLOCKER]
        majors = [f for f in vuln.findings if f.severity == Severity.MAJOR]

        checks = {
            "parse_failures": len(scan.parse_failures),
            "tests_ran": scan.tests.ran,
            "tests_green": scan.tests.all_green,
            "stubs": len(scan.all_stubs),
            "risky": len(scan.all_risky),
            "blockers": len(blockers),
            "majors": len(majors),
        }

        # NEEDS_INFO: a critical check simply could not run (e.g. pytest
        # failed to launch) -- the judge cannot responsibly rule.
        if scan.tests.error and not scan.tests.ran and len(scan.parse_failures) == 0:
            return AuditRuling(
                AuditVerdict.NEEDS_INFO,
                f"Cannot adjudicate: the test suite did not run ({scan.tests.error}). "
                f"Fix the test harness and resubmit.",
                fix_list=[FixItem(Severity.BLOCKER,
                                  f"Make the test suite runnable: {scan.tests.error}",
                                  "tests/")],
                confidence=0.5, criteria_checked=checks)

        # RETURN_FOR_FIXES: any blocker or any major issue blocks approval.
        # For a completeness auditor, an unfinished stub or risky pattern is
        # never acceptable in shipped code, regardless of the advocate's case.
        if blockers or majors:
            fixes = [FixItem(f.severity, f.claim, f.location) for f in blockers + majors]
            return AuditRuling(
                AuditVerdict.RETURN_FOR_FIXES,
                f"Returning to generator: {len(blockers)} blocker(s) and {len(majors)} "
                f"major issue(s) must be resolved before approval.",
                fix_list=fixes,
                confidence=round(max(vuln.confidence, 0.6), 3),
                criteria_checked=checks)

        # APPROVE: no blockers, tests green (or none-but-no-blockers), and the
        # completeness case is at least as strong as the critique.
        if len(scan.parse_failures) == 0 and comp.confidence >= vuln.confidence:
            minor_fixes = [FixItem(f.severity, f.claim, f.location)
                           for f in vuln.findings if f.severity == Severity.MINOR]
            return AuditRuling(
                AuditVerdict.APPROVE,
                "Approved: no blockers or major issues; project satisfies the "
                "completeness criteria. Minor items are advisory only.",
                fix_list=minor_fixes,
                confidence=round(comp.confidence, 3),
                criteria_checked=checks)

        # Fallback: return for fixes conservatively.
        return AuditRuling(
            AuditVerdict.RETURN_FOR_FIXES,
            "Returning conservatively: completeness evidence is weaker than the critique.",
            fix_list=[FixItem(f.severity, f.claim, f.location)
                      for f in vuln.findings if f.severity != Severity.MINOR],
            confidence=round(vuln.confidence, 3), criteria_checked=checks)
