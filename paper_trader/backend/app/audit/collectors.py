"""
app/audit/collectors.py
=======================
Static-analysis evidence collectors. Python stdlib only (ast, py_compile,
subprocess, pathlib) -- no third-party dependencies.

Each collector produces verifiable facts about the source tree. The audit
agents cite these facts; they never invent them.
"""
from __future__ import annotations

import ast
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ModuleScan:
    """Per-file static-analysis result."""
    path: str
    parses: bool = True
    parse_error: Optional[str] = None
    loc: int = 0
    num_functions: int = 0
    num_classes: int = 0
    stubs: List[str] = field(default_factory=list)         # "line N: <desc>"
    risky: List[str] = field(default_factory=list)         # "line N: <pattern>"
    todos: List[str] = field(default_factory=list)
    has_docstring: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path, "parses": self.parses, "parse_error": self.parse_error,
            "loc": self.loc, "num_functions": self.num_functions,
            "num_classes": self.num_classes, "stubs": self.stubs,
            "risky": self.risky, "todos": self.todos,
            "has_docstring": self.has_docstring,
        }


@dataclass
class TestRun:
    """Result of running the test suite."""
    ran: bool = False
    passed: int = 0
    failed: int = 0
    errors: int = 0
    total: int = 0
    duration_s: float = 0.0
    summary: str = ""
    error: Optional[str] = None

    @property
    def all_green(self) -> bool:
        return self.ran and self.failed == 0 and self.errors == 0 and self.total > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ran": self.ran, "passed": self.passed, "failed": self.failed,
            "errors": self.errors, "total": self.total,
            "duration_s": round(self.duration_s, 2), "summary": self.summary,
            "all_green": self.all_green, "error": self.error,
        }


@dataclass
class ScanReport:
    """Aggregate static-analysis report over the project."""
    root: str
    modules: List[ModuleScan] = field(default_factory=list)
    tests: TestRun = field(default_factory=TestRun)
    scanned_at: float = field(default_factory=time.time)

    # ── Aggregates ────────────────────────────────────────────────────
    @property
    def total_modules(self) -> int:
        return len(self.modules)

    @property
    def parse_failures(self) -> List[ModuleScan]:
        return [m for m in self.modules if not m.parses]

    @property
    def all_stubs(self) -> List[str]:
        return [f"{m.path} {s}" for m in self.modules for s in m.stubs]

    @property
    def all_risky(self) -> List[str]:
        return [f"{m.path} {r}" for m in self.modules for r in m.risky]

    @property
    def all_todos(self) -> List[str]:
        return [f"{m.path} {t}" for m in self.modules for t in m.todos]

    @property
    def total_loc(self) -> int:
        return sum(m.loc for m in self.modules)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root": self.root, "scanned_at": self.scanned_at,
            "total_modules": self.total_modules, "total_loc": self.total_loc,
            "parse_failures": [m.path for m in self.parse_failures],
            "stub_count": len(self.all_stubs), "risky_count": len(self.all_risky),
            "todo_count": len(self.all_todos),
            "tests": self.tests.to_dict(),
        }


# ── Risky-pattern detection via AST ────────────────────────────────────────

_RISKY_CALLS = {"eval", "exec"}
_SECRET_HINTS = ("password", "secret", "api_key", "apikey", "token", "passwd")


def _analyse_ast(tree: ast.AST, source_lines: List[str]) -> Dict[str, List[str]]:
    stubs: List[str] = []
    risky: List[str] = []
    num_functions = 0
    num_classes = 0

    for node in ast.walk(tree):
        # Stub detection: functions whose body is only `pass` or `...` or
        # that raise NotImplementedError.
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            num_functions += 1
            body = [n for n in node.body if not isinstance(n, ast.Expr)
                    or not isinstance(getattr(n, "value", None), ast.Constant)]
            # A body that is only `pass`:
            only_pass = len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
            # A body that is only `...` (Ellipsis expr):
            only_ellipsis = (len(node.body) == 1 and isinstance(node.body[0], ast.Expr)
                             and isinstance(node.body[0].value, ast.Constant)
                             and node.body[0].value.value is ...)
            raises_ni = any(
                isinstance(n, ast.Raise) and _raises_not_implemented(n)
                for n in ast.walk(node))
            # Only flag as a stub if it is NOT an abstractmethod (abstract
            # stubs are intentional).
            is_abstract = any(
                (isinstance(d, ast.Name) and "abstract" in d.id.lower()) or
                (isinstance(d, ast.Attribute) and "abstract" in d.attr.lower())
                for d in node.decorator_list)
            if (only_pass or only_ellipsis or raises_ni) and not is_abstract:
                stubs.append(f"line {node.lineno}: '{node.name}' is a stub "
                             f"({'pass' if only_pass else 'ellipsis' if only_ellipsis else 'NotImplementedError'})")
        elif isinstance(node, ast.ClassDef):
            num_classes += 1

        # Risky calls: eval / exec.
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in _RISKY_CALLS:
                risky.append(f"line {node.lineno}: use of {node.func.id}()")

        # Bare except.
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            risky.append(f"line {node.lineno}: bare 'except:' swallows all errors")

        # Hardcoded secret assignment: NAME looks secret-ish AND value is a
        # non-empty string literal.
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                name = _target_name(tgt)
                if (name and any(h in name.lower() for h in _SECRET_HINTS)
                        and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)
                        and node.value.value.strip()):
                    risky.append(f"line {node.lineno}: possible hardcoded secret in '{name}'")

    return {"stubs": stubs, "risky": risky,
            "num_functions": [num_functions], "num_classes": [num_classes]}


def _raises_not_implemented(node: ast.Raise) -> bool:
    exc = node.exc
    if isinstance(exc, ast.Call) and isinstance(exc.func, ast.Name):
        return exc.func.id == "NotImplementedError"
    if isinstance(exc, ast.Name):
        return exc.id == "NotImplementedError"
    return False


def _target_name(tgt: ast.AST) -> Optional[str]:
    if isinstance(tgt, ast.Name):
        return tgt.id
    if isinstance(tgt, ast.Attribute):
        return tgt.attr
    return None


def scan_module(path: Path) -> ModuleScan:
    """Statically analyse one Python file. Never raises."""
    scan = ModuleScan(path=str(path))
    try:
        source = path.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        scan.parses = False
        scan.parse_error = f"read_error: {exc}"
        return scan

    lines = source.splitlines()
    scan.loc = len([ln for ln in lines if ln.strip()])

    # TODO / FIXME scan -- only inside comments, and only as whole-word
    # markers, so we don't flag code that merely mentions the word "todo".
    import re as _re
    _marker = _re.compile(r"#.*\b(TODO|FIXME|XXX|HACK)\b")
    for i, ln in enumerate(lines, start=1):
        if _marker.search(ln):
            scan.todos.append(f"line {i}: {ln.strip()[:80]}")

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        scan.parses = False
        scan.parse_error = f"SyntaxError: {exc.msg} (line {exc.lineno})"
        return scan

    scan.has_docstring = ast.get_docstring(tree) is not None
    info = _analyse_ast(tree, lines)
    scan.stubs = info["stubs"]
    scan.risky = info["risky"]
    scan.num_functions = info["num_functions"][0]
    scan.num_classes = info["num_classes"][0]
    return scan


def run_tests(backend_dir: Path, timeout_s: float = 120.0) -> TestRun:
    """
    Run the project's pytest suite and parse the summary line.
    Uses the same interpreter running this process (the project venv).
    """
    tr = TestRun()
    tests_dir = backend_dir / "tests"
    if not tests_dir.exists():
        tr.error = "no tests directory"
        return tr
    start = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--no-header",
             str(tests_dir)],
            cwd=str(backend_dir), capture_output=True, text=True,
            timeout=timeout_s)
    except subprocess.TimeoutExpired:
        tr.error = f"pytest timed out after {timeout_s}s"
        return tr
    except Exception as exc:  # noqa: BLE001
        tr.error = f"pytest failed to launch: {exc}"
        return tr
    tr.duration_s = time.time() - start
    tr.ran = True
    out = (proc.stdout or "") + (proc.stderr or "")
    tr.summary = _last_summary_line(out)
    tr.passed, tr.failed, tr.errors = _parse_pytest_counts(out)
    tr.total = tr.passed + tr.failed + tr.errors
    return tr


def _last_summary_line(output: str) -> str:
    for ln in reversed(output.strip().splitlines()):
        if "passed" in ln or "failed" in ln or "error" in ln or "no tests" in ln:
            return ln.strip().strip("=").strip()
    return output.strip().splitlines()[-1] if output.strip() else ""


def _parse_pytest_counts(output: str) -> tuple:
    """Extract (passed, failed, errors) from pytest output."""
    import re
    passed = failed = errors = 0
    for kind, setter in (("passed", "p"), ("failed", "f"), ("error", "e")):
        m = re.search(rf"(\d+)\s+{kind}", output)
        if m:
            val = int(m.group(1))
            if setter == "p":
                passed = val
            elif setter == "f":
                failed = val
            else:
                errors = val
    return passed, failed, errors


def scan_project(
    root: Path,
    include_glob: str = "app/**/*.py",
    run_test_suite: bool = True,
) -> ScanReport:
    """
    Scan every matching module and (optionally) run the test suite.
    `root` is the backend directory (contains app/ and tests/).
    """
    root = Path(root)
    report = ScanReport(root=str(root))
    for py in sorted(root.glob(include_glob)):
        if "__pycache__" in py.parts or ".venv" in py.parts:
            continue
        report.modules.append(scan_module(py))
    if run_test_suite:
        report.tests = run_tests(root)
    return report
