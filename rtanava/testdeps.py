"""Run pytest and extract (a) per-test outcomes and (b) per-test file dependencies.

Dependencies come from coverage.py *contexts*: with `--cov-context=test`, coverage
labels every executed line with the test that executed it.

Two special cases:
  * Lines executed at import time (module level) have the empty context ''.
    A file whose executed lines are ONLY import-time lines (e.g. a constants
    module read through attribute access) cannot be linked to any single test,
    so it is a GLOBAL dependency: it counts as a dependency of every test.
  * Files that are not Python (JSON, text, ...) are invisible to coverage.
    That is a known blind spot (documented in the guides).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

COVERAGERC = """[run]
source = .
relative_files = True
omit =
    .venv/*
    venv/*
    */site-packages/*
    .changeguard/*
"""


@dataclass
class TestRun:
    __test__ = False                      # tell pytest this is not a test class
    outcomes: dict[str, str] = field(default_factory=dict)
    deps: dict[str, list[str]] = field(default_factory=dict)
    global_files: list[str] = field(default_factory=list)
    duration: float = 0.0
    returncode: int = 0
    output: str = ""


def pytest_env(extra: Optional[dict] = None) -> dict:
    env = dict(os.environ)
    pkg_parent = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = pkg_parent + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"       # avoids stale .pyc when a file is rewritten within one second
    env["PYTHONUTF8"] = "1"
    # On Python 3.15 the default tracer loses repeated fixture-setup contexts,
    # so a shared conftest.py is linked to only one test. The C tracer records
    # every context, as on the Linux reference build.
    env["COVERAGE_CORE"] = "ctrace"
    env.update(extra or {})
    return env


def _norm(path: str, repo: Path) -> str:
    p = path.replace("\\", "/")
    try:
        if os.path.isabs(path):
            p = Path(path).resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        pass
    return p[2:] if p.startswith("./") else p


def read_coverage_deps(cov_file: Path, repo: Path) -> tuple[dict[str, list[str]], list[str]]:
    import coverage
    data = coverage.CoverageData(basename=str(cov_file))
    data.read()
    deps: dict[str, set[str]] = {}
    globals_: set[str] = set()
    for f in data.measured_files():
        rel = _norm(f, repo)
        ctx_by_line = data.contexts_by_lineno(f)
        ctxs = {c for cs in ctx_by_line.values() for c in cs}
        test_ctxs = {c for c in ctxs if c}
        if not test_ctxs:
            if ctx_by_line:                    # executed lines, but only at import time
                globals_.add(rel)
            continue
        for c in test_ctxs:
            node = c.rsplit("|", 1)[0]         # "tests/t.py::test_x|run" -> "tests/t.py::test_x"
            deps.setdefault(node, set()).add(rel)
    return {k: sorted(v) for k, v in sorted(deps.items())}, sorted(globals_)


def run_pytest(repo, tests: Optional[list[str]] = None, coverage: bool = True,
               timeout: int = 600) -> TestRun:
    repo = Path(repo).resolve()          # absolute: the subprocess runs with cwd=repo
    work = repo / ".changeguard"
    work.mkdir(exist_ok=True)
    fd, out_path = tempfile.mkstemp(suffix=".json", dir=work)
    os.close(fd)
    cov_file = work / ".coverage"
    if cov_file.exists():
        cov_file.unlink()
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "rtanava.pytest_plugin",
           "-p", "no:cacheprovider"]
    if coverage:
        rc = work / "coveragerc"
        rc.write_text(COVERAGERC, encoding="utf-8")
        cmd += ["--cov", f"--cov-config={rc}", "--cov-context=test", "--cov-report="]
    cmd += list(tests or [])
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True,
                      encoding="utf-8", errors="replace", timeout=timeout,
                      env=pytest_env({"CHANGEGUARD_OUTCOMES": out_path, "COVERAGE_FILE": str(cov_file)}))
    dur = time.perf_counter() - t0
    try:
        outcomes = json.loads(Path(out_path).read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        outcomes = {}
    Path(out_path).unlink(missing_ok=True)
    deps, globs = ({}, [])
    if coverage and cov_file.exists():
        deps, globs = read_coverage_deps(cov_file, repo)
    return TestRun(outcomes=outcomes, deps=deps, global_files=globs, duration=dur,
                   returncode=proc.returncode, output=(proc.stdout + proc.stderr)[-4000:])
