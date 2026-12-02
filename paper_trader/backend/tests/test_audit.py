"""
Tests for the multi-agent code audit system.

Synthetic source trees are written to a tmp_path so the collectors run on
controlled inputs. The test suite inside each synthetic tree is tiny and runs
fast.
"""
import textwrap
from pathlib import Path

import pytest

from app.audit.agents import BossJudgeAgent, CompletenessAgent, VulnerabilityAgent
from app.audit.collectors import scan_module, scan_project
from app.audit.protocol import AuditVerdict, Severity


def _write(root: Path, rel: str, content: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return p


# ── Collector-level tests ──────────────────────────────────────────────────

def test_scan_detects_syntax_error(tmp_path):
    p = _write(tmp_path, "bad.py", "def broken(:\n    pass\n")
    scan = scan_module(p)
    assert not scan.parses
    assert "SyntaxError" in scan.parse_error


def test_scan_detects_stub(tmp_path):
    p = _write(tmp_path, "stub.py", """
        def finished():
            return 1
        def unfinished():
            pass
    """)
    scan = scan_module(p)
    assert any("'unfinished'" in s for s in scan.stubs)
    assert not any("'finished'" in s for s in scan.stubs)


def test_scan_ignores_abstract_stub(tmp_path):
    p = _write(tmp_path, "abc.py", """
        from abc import ABC, abstractmethod
        class Base(ABC):
            @abstractmethod
            def method(self):
                ...
    """)
    scan = scan_module(p)
    assert scan.stubs == []  # abstract stub is intentional


def test_scan_detects_risky_patterns(tmp_path):
    p = _write(tmp_path, "risky.py", """
        def f(x):
            try:
                return eval(x)
            except:
                pass
        API_KEY = "sk-hardcoded-123"
    """)
    scan = scan_module(p)
    joined = " ".join(scan.risky)
    assert "eval()" in joined
    assert "bare 'except:'" in joined
    assert "hardcoded secret" in joined


def test_todo_only_in_comments(tmp_path):
    p = _write(tmp_path, "t.py", '''
        # TODO: finish this
        x = "the word todo in a string is not flagged"
    ''')
    scan = scan_module(p)
    assert len(scan.todos) == 1
    assert "finish this" in scan.todos[0]


# ── Agent / judge tests on synthetic projects ──────────────────────────────

def _good_project(tmp_path):
    _write(tmp_path, "app/good.py", '''
        """A complete module."""
        def add(a, b):
            return a + b
    ''')
    _write(tmp_path, "tests/test_good.py", """
        from app.good import add
        def test_add():
            assert add(2, 3) == 5
    """)
    return scan_project(tmp_path, run_test_suite=False)  # skip real pytest for speed


def _broken_project(tmp_path):
    _write(tmp_path, "app/broken.py", "def oops(:\n pass\n")
    return scan_project(tmp_path, run_test_suite=False)


def _stubby_project(tmp_path):
    _write(tmp_path, "app/stubby.py", """
        def real():
            return 1
        def todo_impl():
            raise NotImplementedError
    """)
    return scan_project(tmp_path, run_test_suite=False)


def test_judge_returns_fixes_on_parse_failure(tmp_path):
    scan = _broken_project(tmp_path)
    comp = CompletenessAgent().build_case(scan)
    vuln = VulnerabilityAgent().build_case(scan)
    ruling = BossJudgeAgent().rule(scan, comp, vuln)
    assert ruling.verdict == AuditVerdict.RETURN_FOR_FIXES
    assert any(fx.severity == Severity.BLOCKER for fx in ruling.fix_list)


def test_judge_returns_fixes_on_stub(tmp_path):
    scan = _stubby_project(tmp_path)
    comp = CompletenessAgent().build_case(scan)
    vuln = VulnerabilityAgent().build_case(scan)
    ruling = BossJudgeAgent().rule(scan, comp, vuln)
    # A stub is a MAJOR issue -> should not be approved outright.
    assert ruling.verdict == AuditVerdict.RETURN_FOR_FIXES
    assert any("stub" in fx.description.lower() or "unfinished" in fx.description.lower()
               for fx in ruling.fix_list)


def test_vulnerability_agent_finds_stub(tmp_path):
    scan = _stubby_project(tmp_path)
    vuln = VulnerabilityAgent().build_case(scan)
    assert vuln.confidence > 0
    assert any("stub" in f.claim.lower() or "unfinished" in f.claim.lower()
               for f in vuln.findings)


def test_completeness_agent_confident_on_clean_code(tmp_path):
    scan = _good_project(tmp_path)
    comp = CompletenessAgent().build_case(scan)
    # No stubs, no risky, parses clean -> decent confidence even without tests run.
    assert comp.confidence >= 0.6


def test_no_blocker_no_major_approves_when_tests_not_run(tmp_path):
    # Clean project, tests skipped: judge should still approve (no blockers/majors)
    scan = _good_project(tmp_path)
    comp = CompletenessAgent().build_case(scan)
    vuln = VulnerabilityAgent().build_case(scan)
    ruling = BossJudgeAgent().rule(scan, comp, vuln)
    # Clean code with no blockers/majors -> APPROVE ("tests not run" is minor).
    assert ruling.verdict == AuditVerdict.APPROVE
