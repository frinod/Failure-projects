"""
app/audit/orchestrator.py
=========================
AuditOrchestrator -- runs one audit debate pass, plus a continuous watch mode
that polls the paper_trader folder and re-audits on any change.

Usage (from backend dir, in the project venv):
    python -m app.audit.orchestrator              # one pass, pretty report
    python -m app.audit.orchestrator --watch      # continuous monitoring
    python -m app.audit.orchestrator --json       # one pass, JSON output
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Dict, Optional

from app.audit.agents import BossJudgeAgent, CompletenessAgent, VulnerabilityAgent
from app.audit.collectors import scan_project
from app.audit.protocol import AuditResult, AuditVerdict


class AuditOrchestrator:
    def __init__(self, root: Optional[Path] = None, run_tests: bool = True) -> None:
        self.root = Path(root) if root else Path(__file__).resolve().parents[2]
        self.run_tests = run_tests
        self.completeness = CompletenessAgent()
        self.vulnerability = VulnerabilityAgent()
        self.judge = BossJudgeAgent()

    def run(self) -> AuditResult:
        start = time.monotonic()
        try:
            scan = scan_project(self.root, run_test_suite=self.run_tests)
            comp = self.completeness.build_case(scan)
            vuln = self.vulnerability.build_case(scan)
            ruling = self.judge.rule(scan, comp, vuln)
            result = AuditResult(
                root=str(self.root), verdict=ruling.verdict, ruling=ruling,
                completeness=comp, vulnerability=vuln, scan=scan.to_dict())
        except Exception as exc:  # noqa: BLE001
            result = AuditResult(root=str(self.root),
                                 verdict=AuditVerdict.NEEDS_INFO, error=str(exc))
        result.elapsed_ms = (time.monotonic() - start) * 1000
        return result


# ── Folder watcher ─────────────────────────────────────────────────────────

def _snapshot_mtimes(root: Path, glob: str = "app/**/*.py") -> Dict[str, float]:
    """Map of path -> mtime for every matching file (excludes caches/venv)."""
    out: Dict[str, float] = {}
    for py in root.glob(glob):
        if "__pycache__" in py.parts or ".venv" in py.parts:
            continue
        try:
            out[str(py)] = py.stat().st_mtime
        except OSError:
            continue
    # Include test files too -- changing tests should re-trigger the audit.
    for py in root.glob("tests/**/*.py"):
        if "__pycache__" in py.parts:
            continue
        try:
            out[str(py)] = py.stat().st_mtime
        except OSError:
            continue
    return out


# ── Reporting ──────────────────────────────────────────────────────────────

_VERDICT_LABEL = {
    AuditVerdict.APPROVE: "APPROVED",
    AuditVerdict.RETURN_FOR_FIXES: "RETURN FOR FIXES",
    AuditVerdict.NEEDS_INFO: "NEEDS INFO",
}


def print_report(result: AuditResult) -> None:
    r = result
    print("=" * 70)
    print(f" CODE AUDIT  |  {_VERDICT_LABEL.get(r.verdict, r.verdict.value)}")
    print("=" * 70)
    if r.error:
        print(f" ERROR: {r.error}")
        return
    s = r.scan
    print(f" Modules: {s['total_modules']}  LOC: {s['total_loc']}  "
          f"Stubs: {s['stub_count']}  Risky: {s['risky_count']}  TODOs: {s['todo_count']}")
    t = s["tests"]
    print(f" Tests: {'ran' if t['ran'] else 'not run'} | "
          f"{t['passed']} passed, {t['failed']} failed, {t['errors']} errors "
          f"({'GREEN' if t['all_green'] else 'NOT GREEN'})")
    print("-" * 70)
    print(f" Completeness advocate (conf {r.completeness.confidence:.0%}): "
          f"{r.completeness.thesis}")
    print(f" Vulnerability critic  (conf {r.vulnerability.confidence:.0%}): "
          f"{r.vulnerability.thesis}")
    print("-" * 70)
    print(f" JUDGE: {r.ruling.rationale}")
    if r.ruling.fix_list:
        print(f"\n Fix list ({len(r.ruling.fix_list)} item(s)):")
        for i, fx in enumerate(r.ruling.fix_list, 1):
            loc = f" [{fx.location}]" if fx.location else ""
            print(f"   {i}. ({fx.severity.value}){loc} {fx.description}")
    print("=" * 70)


# ── Public entrypoints ───────────────────────────────────────────────────

def run_once(root: Optional[Path] = None, run_tests: bool = True) -> AuditResult:
    return AuditOrchestrator(root=root, run_tests=run_tests).run()


def watch(root: Optional[Path] = None, interval_s: float = 3.0,
          run_tests: bool = True) -> None:
    """Continuously monitor the folder; re-audit whenever a .py file changes."""
    orch = AuditOrchestrator(root=root, run_tests=run_tests)
    root_path = orch.root
    print(f"[audit] watching {root_path} every {interval_s}s (Ctrl+C to stop)")
    last = None
    try:
        while True:
            snap = _snapshot_mtimes(root_path)
            if snap != last:
                if last is not None:
                    print(f"\n[audit] change detected -- re-auditing at "
                          f"{time.strftime('%H:%M:%S')}")
                print_report(orch.run())
                last = snap
            time.sleep(interval_s)
    except KeyboardInterrupt:
        print("\n[audit] stopped.")


def _main(argv) -> int:
    import json

    watch_mode = "--watch" in argv
    json_mode = "--json" in argv
    no_tests = "--no-tests" in argv
    if watch_mode:
        watch(run_tests=not no_tests)
        return 0
    result = run_once(run_tests=not no_tests)
    if json_mode:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print_report(result)
    return 0 if result.approved else 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
