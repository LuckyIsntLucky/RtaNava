"""Helpers Developer 2 owns: run a test suite, use git, use pytest-testmon.

These deliberately do NOT import Developer 1's engine, so the experiment system can be built
and tested on its own. (The only shared pieces are the pytest plugin and models.)
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Optional

TOY_REPO = Path(__file__).resolve().parent / "toy_repo"
PKG_PARENT = str(Path(__file__).resolve().parent.parent)


def env() -> dict:
    e = dict(os.environ)
    e["PYTHONPATH"] = PKG_PARENT + os.pathsep + e.get("PYTHONPATH", "")
    e["PYTHONDONTWRITEBYTECODE"] = "1"      # a rewritten file must never be served from a stale .pyc
    e["PYTHONUTF8"] = "1"
    return e


def run_suite(repo, tests: Optional[list[str]] = None, timeout: int = 600) -> tuple[dict[str, str], float]:
    """Run pytest; return ({node id: outcome}, seconds)."""
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "changeguard.pytest_plugin",
           "-p", "no:cacheprovider"] + list(tests or [])
    e = env()
    e["CHANGEGUARD_OUTCOMES"] = out
    t0 = time.perf_counter()
    subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, timeout=timeout, env=e)
    dur = time.perf_counter() - t0
    try:
        outcomes = json.loads(Path(out).read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        outcomes = {}
    Path(out).unlink(missing_ok=True)
    return outcomes, dur


# ---------------- git ----------------
def git(repo, *args: str) -> str:
    cmd = ["git", "-c", "user.name=changeguard", "-c", "user.email=cg@example.com",
           "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *args]
    p = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout


def git_init_commit(repo, message: str) -> str:
    if not (Path(repo) / ".git").exists():
        git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def git_status_changes(repo) -> dict[str, str]:
    """{path: added|modified|deleted} for the working tree compared with HEAD (untracked files included)."""
    out = git(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    changes: dict[str, str] = {}
    for entry in [e for e in out.split("\0") if e]:
        code, path = entry[:2], entry[3:]
        if "?" in code or "A" in code:
            changes[path] = "added"
        elif "D" in code:
            changes[path] = "deleted"
        else:
            changes[path] = "modified"
    return changes


def git_changed_between(repo, a: str, b: str) -> set[str]:
    return {p for p in git(repo, "diff", "--name-only", a, b).splitlines() if p}


# ---------------- testmon ----------------
def testmon_run(repo, tests: Optional[list[str]] = None) -> None:
    """Run the tests with --testmon so it records its dependency database in <repo>/.testmondata."""
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "--testmon", "-p", "no:cacheprovider"] + list(tests or [])
    subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, env=env(), timeout=600)


def testmon_select(repo) -> list[str]:
    """Tests testmon would execute now (dry run). NOTE: this updates .testmondata, so run it on a COPY."""
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "--testmon", "--collect-only",
           "-p", "no:cacheprovider"]
    p = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, env=env(), timeout=600)
    return sorted(line.strip() for line in p.stdout.splitlines() if "::" in line and not line.startswith(" "))


# ---------------- files ----------------
def _force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)                  # Windows: git object files are read-only
    func(path)


def rmtree_force(path) -> None:
    shutil.rmtree(path, onerror=_force_remove) if sys.version_info < (3, 12) else shutil.rmtree(path, onexc=_force_remove)


def copy_repo(src, dst) -> None:
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
