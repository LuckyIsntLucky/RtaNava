# Eco AI – ChangeGuard: Developer 1 Guide
## Backend and Recovery Engine — implementation manual for beginners

Read the **Master Project Guide** first (what ChangeGuard is, the three decisions, reason codes, contracts). This guide tells you **how to build your half**: everything under `changeguard/` and `tests/engine/`.

> **Honesty box.** All code listings below are copied from a reference repository that was built and tested on **Linux** (Python 3.12.3). **Nothing was run on Windows 10.** Outputs shown are real outputs from that Linux run. Your outputs will differ in timings, run ids and paths. If something fails on Windows, that is normal — see §14 and write it down in `docs/windows-notes.md`.
> The code is also an **answer key**. Type and run it yourself module by module; don't paste everything at once, or you will not understand the engine well enough to debug it.

---
## 0. What you own, what you need, what you give
| You own | You need from Developer 2 | You give Developer 2 |
|---|---|---|
| `changeguard/*` (engine, ledger, recorder, CLI, API), `tests/engine/`, `contracts/` export script | a copy of the toy repo (Week 1) to test on; later the report JSON for the API | `Recoverer.decide()`, `Recorder`, `pytest_plugin.py`, example JSON + schemas |
| Shared files `models.py`, `interfaces.py`, `constants.py`: **co-owned** — change only together with D2 | | |

You never wait for D2: test on a **temp copy of the toy repo** (fixture `toy` in `tests/conftest.py`).

---
## 1. Install (Windows 10)
1. **Python 3.12 (64-bit)** from https://www.python.org/downloads/windows/ — on the first installer screen tick **"Add python.exe to PATH"**. Check: open PowerShell → `py -3.12 --version` → `Python 3.12.x`.
2. **Git for Windows** from https://git-scm.com/download/win (accept defaults). Check: `git --version`.
3. **Node.js** is only needed by Developer 2. You can skip it.
4. **VS Code** (optional) https://code.visualstudio.com.
5. Tell git who you are (once): `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`. Also `git config --global core.autocrlf false`.

Why a virtual environment? It keeps this project's exact package versions separate from everything else on your PC. Why pinned versions? So both developers (and the documents) behave identically.

```powershell
git clone <your-repo-url> eco-ai-changeguard
cd eco-ai-changeguard
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1          # PowerShell. If it says "running scripts is disabled":
                                    #   Set-ExecutionPolicy -Scope Process Bypass   (then run Activate again)
                                    # cmd.exe alternative: .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
```
`(.venv)` appears at the start of the prompt when it is active. **Every new terminal needs the activate line again.** If something weird happens with pytest/coverage, first check you are using the venv Python (`where python` should point inside `.venv`).

`requirements.txt` (pinned; checked to install together on Python 3.12.3):
**`requirements.txt`**

```text
# Pinned versions verified together on Python 3.12.3 (Linux).
# Windows 10 + Python 3.12.x: all of these publish Windows wheels or are pure Python.
pytest==9.2.0
pytest-cov==7.1.0
pytest-testmon==2.4.2
coverage==7.18.0
pydantic==2.14.4
typer==0.29.3
click==8.5.1
fastapi==0.168.1
uvicorn==0.57.0
httpx==0.29.0
```

`pyproject.toml` (makes `import changeguard` work everywhere and creates the `changeguard` command):
**`pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "eco-ai-changeguard"
version = "0.1.0"
description = "Agent-aware recovery after interruptions for AI coding agents"
requires-python = ">=3.12"
dependencies = [
  "pytest==9.2.0", "pytest-cov==7.1.0", "pytest-testmon==2.4.2", "coverage==7.18.0",
  "pydantic==2.14.4", "typer==0.29.3", "click==8.5.1",
  "fastapi==0.168.1", "uvicorn==0.57.0", "httpx==0.29.0",
]

[project.scripts]
changeguard = "changeguard.cli:app"

[tool.setuptools.packages.find]
include = ["changeguard*", "experiments*"]

[tool.setuptools.package-data]
experiments = ["toy_repo/**/*"]

[tool.pytest.ini_options]
# Only OUR tests. The toy repo has its own tests that must not run here.
testpaths = ["tests"]
norecursedirs = ["toy_repo", "node_modules", ".venv", "frontend"]
addopts = "-q"
```

Versions used when the reference output below was captured:
```text
Python 3.12.3
click              8.5.1
coverage           7.18.0
fastapi            0.168.1
httpx              0.29.0
pydantic           2.14.4
pytest             9.2.0
pytest-cov         7.1.0
pytest-testmon     2.4.2
typer              0.29.3
uvicorn            0.57.0
v22.23.5
10.9.9
git version 2.43.0
```

---
## 2. Concepts you must understand before coding
* **Hash.** A fixed-size fingerprint of file contents (SHA-256). Same content → same hash; any change → different hash. *Hashes tell you THAT a file changed, never WHO changed it.*
* **Line endings.** Windows files may use `\r\n`, Linux `\n`. We convert `\r\n`→`\n` before hashing so a file does not look "changed" just because of git's `autocrlf`.
* **AST.** Python can parse code into a tree (`ast` module). Two versions with different comments/spacing have the same tree. We hash the tree per *symbol* (function/class/method/top-level assignment) to tell "the code changed" from "only formatting changed".
* **Ledger.** A SQLite file that records what the agent did.
* **BASE / EXPECTED / CURRENT.** BASE = files at the start. EXPECTED = BASE + the agent's recorded writes. CURRENT = disk now. BASE→EXPECTED is the agent's work; EXPECTED→CURRENT is what happened *behind the agent's back*.
* **Coverage contexts.** `coverage.py` can label each executed line with the name of the test that ran it. Result: for every test, the set of files it executed = its **dependencies**. Lines run while *importing* modules happen before any test starts, so they get the empty context `''`; files only seen that way are **global dependencies** (we treat them as a dependency of every test).
* **Evidence.** Something the agent relies on: an *observation* (a file/symbols it read) or a *test result*. It is **fresh** or **stale**.

---
## 3. Step 0 — read the shared contract (co-owned)
Open these and read the comments. You will use these types everywhere. **Do not edit them alone.**
**`changeguard/models.py`**

```python
"""SHARED CONTRACT (v1). Changing this file needs BOTH developers to approve.

Every object that crosses the Dev 1 / Dev 2 boundary is defined here.
`python -m changeguard.export_contracts` turns these into JSON Schemas and
example files under contracts/v1/.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

DecisionKind = Literal["CONTINUE", "REVALIDATE", "ESCALATE"]
Actor = Literal["agent", "external", "unknown"]
ChangeKind = Literal["added", "modified", "deleted"]
Phase = Literal["agent", "interruption"]
EvidenceKind = Literal["observation", "test_result"]
ReasonCode = Literal[
    "OBS_FILE_CHANGED", "OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED",
    "EDIT_OVERLAP", "EDIT_REVERTED", "FORMAT_ONLY", "LEDGER_INCOMPLETE", "MASS_CHANGE",
    "NEW_OR_DELETED_FILE", "NO_RELEVANT_CHANGE",
]


class FileEntry(BaseModel):
    sha: str                      # SHA-256 of content (line endings normalised)
    ast: Optional[str] = None     # SHA-256 of the normalised AST (python files only)


class Snapshot(BaseModel):
    files: dict[str, FileEntry] = Field(default_factory=dict)   # posix relative path -> entry


class Change(BaseModel):
    change_id: str
    file: str
    kind: ChangeKind
    actor: Actor
    phase: Phase                  # "agent" = base->checkpoint, "interruption" = checkpoint->now
    base_hash: Optional[str] = None
    current_hash: Optional[str] = None
    symbols: list[str] = Field(default_factory=list)
    format_only: bool = False


class Evidence(BaseModel):
    evidence_id: str              # obs-<n> (explicit read), wobs-<n> (agent write), test-<testid>
    kind: EvidenceKind
    subject: str                  # "pkg/file.py::sym1,sym2" or "pkg/file.py::*" or a pytest node id
    status: Literal["fresh", "stale"]
    reason_codes: list[ReasonCode] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)


class Reason(BaseModel):
    code: ReasonCode
    message: str
    files: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    change_ids: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    schema_version: str = "1.0"
    approach: str
    decision: DecisionKind
    ledger_complete: bool = True
    changes: list[Change] = Field(default_factory=list)
    stale_evidence: list[Evidence] = Field(default_factory=list)
    fresh_evidence: list[Evidence] = Field(default_factory=list)
    tests_to_rerun: list[str] = Field(default_factory=list)
    rerun_all: bool = False
    reread_files: list[str] = Field(default_factory=list)
    reasons: list[Reason] = Field(default_factory=list)
    summary: str = ""


class RecoveryInput(BaseModel):
    """Everything an approach may look at when the agent resumes."""
    repo_path: str
    ledger_path: str
    run_id: str
    base_commit: Optional[str] = None        # git commit before the agent started
    checkpoint_commit: Optional[str] = None  # git commit holding the agent's work at interruption


class TimelineEvent(BaseModel):
    seq: int
    kind: str          # START READ WRITE TEST_RUN UNTRACKED INTERRUPT EXTERNAL_CHANGE RESUME
    path: Optional[str] = None
    symbols: list[str] = Field(default_factory=list)
    detail: str = ""
    actor: Optional[Actor] = None
```
**`changeguard/interfaces.py`**

```python
"""SHARED CONTRACT (v1): the two interfaces that let Dev 1 and Dev 2 work in parallel.

* Recoverer      - anything that turns a RecoveryInput into a Decision.
                   Dev 1 implements ChangeGuard; Dev 2 implements Baselines A and B.
* LedgerReader   - the small read-only view of the ledger the baselines may use.
                   Dev 1 implements it on SQLite; Dev 2 tests with a fake.
* RecorderLike   - what a (scripted or real) agent calls while it works.
"""
from __future__ import annotations

from typing import Optional, Protocol, runtime_checkable

from .models import Decision, RecoveryInput


@runtime_checkable
class Recoverer(Protocol):
    name: str

    def decide(self, inp: RecoveryInput) -> Decision: ...


class LedgerReader(Protocol):
    def read_files(self, run_id: str) -> dict[str, str]:
        """path -> hash of the file at the moment the agent read it (latest read)."""

    def agent_written_files(self, run_id: str) -> dict[str, Optional[str]]:
        """path -> hash after the agent's LAST write (None = agent deleted it)."""

    def tested_ids(self, run_id: str) -> list[str]:
        """pytest node ids the agent has a recorded result for."""


class RecorderLike(Protocol):
    def read_file(self, path: str, symbols: Optional[list[str]] = None) -> str: ...
    def write_file(self, path: str, content: str) -> None: ...
    def run_tests(self, tests: Optional[list[str]] = None) -> dict[str, str]: ...
    def mark_untracked(self, note: str = "") -> None: ...
```
**`changeguard/constants.py`**

```python
"""Shared constants. Values that both developers rely on live in
contracts/v1/constants.json so neither side hard-codes them."""
import json
from pathlib import Path

_CONTRACT = Path(__file__).resolve().parent.parent / "contracts" / "v1" / "constants.json"
_DEFAULTS = {"MASS_CHANGE_THRESHOLD": 5, "SCHEMA_VERSION": "1.0"}


def _load() -> dict:
    try:
        return {**_DEFAULTS, **json.loads(_CONTRACT.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(_DEFAULTS)


_C = _load()
MASS_CHANGE_THRESHOLD: int = int(_C["MASS_CHANGE_THRESHOLD"])
SCHEMA_VERSION: str = str(_C["SCHEMA_VERSION"])

# Directories / files ChangeGuard never snapshots (tool output, caches, VCS data).
IGNORED_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "env", "node_modules", ".pytest_cache",
    ".changeguard", ".mypy_cache", ".idea", ".vscode", "build", "dist", ".tox",
}
IGNORED_FILES = {".coverage", ".testmondata", ".testmondata-shm", ".testmondata-wal", ".DS_Store"}
IGNORED_SUFFIXES = (".pyc", ".pyo", ".egg-info")

# Decision ranking: higher = more cautious.
DECISION_RANK = {"CONTINUE": 0, "REVALIDATE": 1, "ESCALATE": 2}

REASON_CODES = [
    "OBS_FILE_CHANGED", "OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED",
    "EDIT_OVERLAP", "EDIT_REVERTED", "FORMAT_ONLY", "LEDGER_INCOMPLETE", "MASS_CHANGE",
    "NEW_OR_DELETED_FILE", "NO_RELEVANT_CHANGE",
]
```

`contracts/v1/constants.json` (the value both developers rely on):
**`contracts/v1/constants.json`**

```json
{"MASS_CHANGE_THRESHOLD": 5, "SCHEMA_VERSION": "1.0"}
```

**Check:** `python -c "from changeguard.models import Decision; print(Decision(approach='x', decision='CONTINUE'))"` prints a Decision with empty lists.

---
## 4. Step 1 (Week 1) — snapshot hashing: `snapshot.py`
**Goal:** turn a folder into `{relative posix path: {sha, ast}}` and compare two such snapshots.
**Why:** this is how we notice that files changed, and the base of everything else.
Paths use `/` always (even on Windows) so JSON written on one machine matches the other's.
**`changeguard/snapshot.py`**

```python
"""Repository snapshots: hash every tracked file, then compare two snapshots.

Hashing rules (important for Windows!):
  * paths are stored relative to the repo root with forward slashes
  * for text files we replace CRLF with LF before hashing, so Git's
    autocrlf setting cannot create fake "changes"
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Iterable, Optional

from .constants import IGNORED_DIRS, IGNORED_FILES, IGNORED_SUFFIXES
from .models import FileEntry, Snapshot
from .symbols import ast_hash


def normalise_bytes(data: bytes) -> bytes:
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(normalise_bytes(data)).hexdigest()


def is_ignored(rel: str) -> bool:
    parts = rel.split("/")
    if any(p in IGNORED_DIRS for p in parts[:-1]):
        return True
    name = parts[-1]
    return name in IGNORED_FILES or name.endswith(IGNORED_SUFFIXES)


def iter_files(root: Path) -> Iterable[str]:
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for fn in sorted(filenames):
            rel = (Path(dirpath) / fn).relative_to(root).as_posix()
            if not is_ignored(rel):
                yield rel


def entry_for(path: Path) -> Optional[FileEntry]:
    """FileEntry for one file on disk, or None if it does not exist."""
    try:
        data = Path(path).read_bytes()
    except (FileNotFoundError, IsADirectoryError):
        return None
    ah = None
    if str(path).endswith(".py"):
        ah = ast_hash(normalise_bytes(data).decode("utf-8", errors="replace"))
    return FileEntry(sha=sha256_bytes(data), ast=ah)


def take_snapshot(root) -> Snapshot:
    root = Path(root)
    files = {}
    for rel in iter_files(root):
        e = entry_for(root / rel)
        if e is not None:
            files[rel] = e
    return Snapshot(files=files)


def diff_snapshots(old: Snapshot, new: Snapshot) -> dict[str, str]:
    """{path: 'added' | 'modified' | 'deleted'} (raw hash comparison)."""
    out: dict[str, str] = {}
    for p, e in new.files.items():
        if p not in old.files:
            out[p] = "added"
        elif old.files[p].sha != e.sha:
            out[p] = "modified"
    for p in old.files:
        if p not in new.files:
            out[p] = "deleted"
    return dict(sorted(out.items()))
```

**Try it:**
```powershell
python -c "from changeguard.snapshot import take_snapshot; s=take_snapshot('experiments/toy_repo'); print(len(s.files), 'files'); print(list(s.files)[:3])"
```
Expect something like `21 files` and a list of `README.md`, `docs/notes.md`, … (order may vary).
**Common errors:** `ModuleNotFoundError: changeguard` → you forgot `pip install -e .` or the venv; on Windows a `PermissionError` while reading usually means an editor or antivirus has the file open — retry.

## 5. Step 2 (Week 1) — symbols: `symbols.py`
**Goal:** `changed_symbols(old, new)` returns which top-level functions/classes/methods/assignments differ; `set()` if only formatting/comments/docstrings changed; `None` if either source does not parse.
**`changeguard/symbols.py`**

```python
"""Symbol-level analysis for Python files (the basis of R2 freshness).

A "symbol" is a top-level function, class, method (Class.method), a simple
top-level assignment (NAME) or the catch-all "<module>" for other top-level
statements (imports, if-blocks, ...). Each symbol gets a hash of its AST, so:

  * comments, blank lines and formatting do not change a hash
  * docstrings are ignored
  * renaming a variable inside a function DOES change the hash
"""
from __future__ import annotations

import ast
import copy
import hashlib
from typing import Optional

MODULE_SYMBOL = "<module>"


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _strip_docstring(node):
    body = getattr(node, "body", None)
    if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
            and isinstance(getattr(body[0], "value", None), ast.Constant)
            and isinstance(body[0].value.value, str)):
        node = copy.copy(node)
        node.body = body[1:] or [ast.Pass()]
    return node


def _dump(node) -> str:
    return ast.dump(_strip_docstring(node), annotate_fields=False, include_attributes=False)


def parse_symbols(source: str) -> Optional[dict[str, str]]:
    """Return {symbol name: hash} or None if the source is not valid Python."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return None
    out: dict[str, str] = {}
    other: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = _h(_dump(node))
        elif isinstance(node, ast.ClassDef):
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for m in methods:
                out[f"{node.name}.{m.name}"] = _h(_dump(m))
            shell = ast.ClassDef(name=node.name, bases=node.bases, keywords=node.keywords,
                                 body=[n for n in node.body if n not in methods] or [ast.Pass()],
                                 decorator_list=node.decorator_list, type_params=getattr(node, "type_params", []))
            out[node.name] = _h(_dump(shell))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name):
                out[targets[0].id] = _h(_dump(node))
            else:
                other.append(_dump(node))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue                                   # module docstring
        else:
            other.append(_dump(node))
    if other:
        out[MODULE_SYMBOL] = _h("|".join(other))
    return out


def ast_hash(source: str) -> Optional[str]:
    """Hash of the whole normalised file, or None if it does not parse."""
    syms = parse_symbols(source)
    if syms is None:
        return None
    return _h(repr(sorted(syms.items())))


def changed_symbols(old: str, new: str) -> Optional[set[str]]:
    """Symbols that were added, removed or modified. None = cannot tell (a side is not valid Python)."""
    a, b = parse_symbols(old), parse_symbols(new)
    if a is None or b is None:
        return None
    return {s for s in set(a) | set(b) if a.get(s) != b.get(s)}
```

**Test it** (the reference tests, `tests/engine/test_symbols_snapshot.py`):
**`tests/engine/test_symbols_snapshot.py`**

```python
from changeguard.snapshot import diff_snapshots, normalise_bytes, take_snapshot
from changeguard.symbols import ast_hash, changed_symbols


def test_format_and_docstring_changes_are_not_symbol_changes():
    old = 'def f():\n    """doc"""\n    return 1\n'
    new = '# note\ndef f():\n    """other doc"""\n\n    return 1\n'
    assert changed_symbols(old, new) == set()


def test_body_change_is_detected():
    assert changed_symbols("def f():\n    return 1\n", "def f():\n    return 2\n") == {"f"}


def test_method_change_names_class_and_method():
    old = "class C:\n    def m(self):\n        return 1\n"
    new = "class C:\n    def m(self):\n        return 2\n"
    assert changed_symbols(old, new) == {"C.m"}


def test_invalid_source_returns_none():
    assert changed_symbols("def f(:\n", "def f():\n    pass\n") is None
    assert ast_hash("def f(:\n") is None


def test_crlf_is_normalised():
    assert normalise_bytes(b"a\r\nb\r\n") == b"a\nb\n"


def test_snapshot_diff_finds_added_modified_deleted(toy):
    before = take_snapshot(toy)
    (toy / "shop" / "config.py").write_text("def tax_rate():\n    return 0.5\n", encoding="utf-8")
    (toy / "shop" / "new.py").write_text("X = 1\n", encoding="utf-8")
    (toy / "shop" / "auth.py").unlink()
    diff = diff_snapshots(before, take_snapshot(toy))
    assert diff == {"shop/config.py": "modified", "shop/new.py": "added", "shop/auth.py": "deleted"}


def test_snapshot_ignores_tool_folders(toy):
    (toy / ".changeguard").mkdir()
    (toy / ".changeguard" / "x.db").write_text("x")
    (toy / "__pycache__").mkdir()
    (toy / "__pycache__" / "a.pyc").write_text("x")
    assert not [p for p in take_snapshot(toy).files if p.startswith((".changeguard", "__pycache__"))]
```
Run: `python -m pytest tests/engine/test_symbols_snapshot.py -q` → expect `7 passed`.

---
## 6. Step 3 (Week 1) — **the coverage spike** (do this BEFORE building test freshness)
**Goal:** prove we can get "which files did each test execute?" out of coverage.py. If this failed, we would use the fallback in the Master Guide §6.
First read `testdeps.py` and `pytest_plugin.py`:
**`changeguard/pytest_plugin.py`**

```python
"""Tiny pytest plugin that writes {node id: outcome} to a JSON file.

Used as:  python -m pytest -p changeguard.pytest_plugin
Set the environment variable CHANGEGUARD_OUTCOMES to the output path.
Outcome is one of: passed, failed, error, skipped.
"""
import json
import os

_outcomes: dict[str, str] = {}


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "call":
        _outcomes[nodeid] = report.outcome            # passed / failed / skipped
    elif report.when == "setup" and report.outcome == "failed":
        _outcomes[nodeid] = "error"
    elif report.when == "setup" and report.outcome == "skipped":
        _outcomes[nodeid] = "skipped"
    elif report.when == "teardown" and report.outcome == "failed":
        _outcomes[nodeid] = "error"


def pytest_collectreport(report):
    if report.failed:
        _outcomes[report.nodeid or "<collection>"] = "error"


def pytest_sessionfinish(session):
    out = os.environ.get("CHANGEGUARD_OUTCOMES")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(_outcomes, fh, sort_keys=True)
```
**`changeguard/testdeps.py`**

```python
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
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "changeguard.pytest_plugin",
           "-p", "no:cacheprovider"]
    if coverage:
        rc = work / "coveragerc"
        rc.write_text(COVERAGERC, encoding="utf-8")
        cmd += ["--cov", f"--cov-config={rc}", "--cov-context=test", "--cov-report="]
    cmd += list(tests or [])
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, timeout=timeout,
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
```

How it works: we run `python -m pytest --cov --cov-context=test` in a subprocess with a generated `coveragerc` (`source=.`, `relative_files=True`), then read the `.coverage` SQLite file with coverage's `CoverageData` API. The plugin writes `{test id: outcome}` JSON for us (the plugin is only used by our runs). Subprocess settings that matter: absolute paths, `PYTHONDONTWRITEBYTECODE=1` (otherwise a file rewritten within the same second can run from a stale `.pyc`), `PYTHONUTF8=1`.

Run the spike script:
**`docs/spikes/coverage_contexts_spike.py`**

```python
"""Week-1 spike (Developer 1): can we learn which files each test executed?

Run from the repository root:   python docs/spikes/coverage_contexts_spike.py
It copies the toy repo to a temp folder, runs pytest with coverage contexts, and prints test -> files.
"""
import shutil
import tempfile
from pathlib import Path

from changeguard.testdeps import run_pytest

toy = Path(__file__).resolve().parents[2] / "experiments" / "toy_repo"
work = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(toy, work, ignore=shutil.ignore_patterns("__pycache__"))
res = run_pytest(work, None, coverage=True)
print("pytest return code:", res.returncode, "| tests recorded:", len(res.outcomes))
for test, files in sorted(res.deps.items()):
    print(f"{test:55} -> {sorted(files)}")
print("global (import-time only) files:", sorted(res.global_files))
```
```powershell
python docs/spikes/coverage_contexts_spike.py
```
Real output from the reference build:
```text
pytest return code: 0 | tests recorded: 13
tests/test_auth.py::test_admin                          -> ['shop/auth.py', 'tests/test_auth.py']
tests/test_auth.py::test_login                          -> ['shop/auth.py', 'tests/test_auth.py']
tests/test_cart.py::test_cart_limit                     -> ['shop/cart.py', 'tests/conftest.py', 'tests/test_cart.py']
tests/test_cart.py::test_count                          -> ['shop/cart.py', 'tests/conftest.py', 'tests/test_cart.py']
tests/test_cart.py::test_total                          -> ['shop/cart.py', 'shop/config.py', 'shop/pricing.py', 'tests/conftest.py', 'tests/test_cart.py']
tests/test_inventory.py::test_in_stock                  -> ['shop/inventory.py', 'tests/test_inventory.py']
tests/test_loyalty.py::test_gold_multiplier             -> ['shop/loyalty.py', 'tests/test_loyalty.py']
tests/test_payment.py::test_charge_receipt              -> ['shop/payment.py', 'shop/utils.py', 'tests/test_payment.py']
tests/test_payment.py::test_validate_card               -> ['shop/payment.py', 'tests/test_payment.py']
tests/test_pricing.py::test_base_price                  -> ['shop/pricing.py', 'tests/conftest.py', 'tests/test_pricing.py']
tests/test_pricing.py::test_book_discount               -> ['shop/pricing.py', 'tests/conftest.py', 'tests/test_pricing.py']
tests/test_pricing.py::test_price_includes_tax          -> ['shop/config.py', 'shop/pricing.py', 'tests/conftest.py', 'tests/test_pricing.py']
tests/test_utils.py::test_format_money                  -> ['shop/utils.py', 'tests/test_utils.py']
global (import-time only) files: ['shop/__init__.py', 'shop/constants.py']
```
**What this proves:** `test_login` depends on `auth.py` only, `test_total` on `cart.py`, `config.py`, `pricing.py` and `conftest.py`. **What it does not show:** `shop/loyalty.json` is read by a test but invisible here (coverage only measures Python) — a documented blind spot we measure in the experiment.
**If your run shows `tests recorded: 0` and return code 4:** pytest rejected an argument, usually because `pytest-cov` is not installed in the Python you are running. Use `python -m pip show pytest-cov` inside the venv.

---
## 7. Step 4 (Week 1) — the ledger: `ledger/db.py`
**Goal:** one class `Ledger` that creates the SQLite tables and has methods to add events, save snapshots/test results/decisions, and read them back. It also implements `LedgerReader` (§4.5 of the Master Guide) for Baseline B.
**`changeguard/ledger/db.py`**

```python
"""The activity ledger: a small SQLite database.

Tables
------
runs          one row per agent run (+ whether the ledger is complete)
events        ordered log: START, READ, WRITE, TEST_RUN, UNTRACKED, INTERRUPT, DECISION
snapshots     named file-hash manifests (the "base" snapshot is taken at START)
blobs         content of python files, keyed by hash (so we can compare symbols later)
test_results  outcome of every test in every recorded test run
test_deps     which files each test executed (from coverage contexts)
decisions     every decision ChangeGuard made (JSON)
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..models import Snapshot, TimelineEvent

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, repo_path TEXT, created_at TEXT,
  ledger_complete INTEGER NOT NULL DEFAULT 1, incomplete_note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, kind TEXT NOT NULL, ts TEXT,
  path TEXT, symbols TEXT DEFAULT '[]', hash_before TEXT, hash_after TEXT, data TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, seq);
CREATE TABLE IF NOT EXISTS snapshots (
  run_id TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT, manifest TEXT NOT NULL,
  PRIMARY KEY (run_id, label)
);
CREATE TABLE IF NOT EXISTS blobs (sha TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS test_results (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, test_id TEXT NOT NULL, outcome TEXT NOT NULL,
  PRIMARY KEY (run_id, seq, test_id)
);
CREATE TABLE IF NOT EXISTS test_deps (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, test_id TEXT NOT NULL, file TEXT NOT NULL,
  is_global INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_deps ON test_deps(run_id, seq);
CREATE TABLE IF NOT EXISTS decisions (
  decision_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, created_at TEXT,
  approach TEXT, decision TEXT, body TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # ---- runs -------------------------------------------------------
    def create_run(self, run_id: str, repo_path: str, complete: bool = True, note: str = "") -> None:
        self.db.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                        (run_id, str(repo_path), _now(), 1 if complete else 0, note))
        self.db.commit()

    def run_exists(self, run_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone() is not None

    def latest_run_id(self) -> Optional[str]:
        r = self.db.execute("SELECT run_id FROM runs ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()
        return r["run_id"] if r else None

    def is_complete(self, run_id: str) -> bool:
        r = self.db.execute("SELECT ledger_complete FROM runs WHERE run_id=?", (run_id,)).fetchone()
        return bool(r["ledger_complete"]) if r else False

    def mark_incomplete(self, run_id: str, note: str) -> None:
        self.db.execute("UPDATE runs SET ledger_complete=0, incomplete_note=incomplete_note||? WHERE run_id=?",
                        (note + "; ", run_id))
        self.db.commit()

    # ---- events -----------------------------------------------------
    def add_event(self, run_id: str, kind: str, path: Optional[str] = None, symbols: Optional[list] = None,
                  hash_before: Optional[str] = None, hash_after: Optional[str] = None,
                  data: Optional[dict] = None) -> int:
        cur = self.db.execute(
            "INSERT INTO events (run_id,kind,ts,path,symbols,hash_before,hash_after,data) VALUES (?,?,?,?,?,?,?,?)",
            (run_id, kind, _now(), path, json.dumps(symbols or []), hash_before, hash_after,
             json.dumps(data or {})))
        self.db.commit()
        return int(cur.lastrowid)

    def events(self, run_id: str, kind: Optional[str] = None) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM events WHERE run_id=?", [run_id]
        if kind:
            q += " AND kind=?"
            args.append(kind)
        rows = self.db.execute(q + " ORDER BY seq", args).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["symbols"] = json.loads(d["symbols"] or "[]")
            d["data"] = json.loads(d["data"] or "{}")
            out.append(d)
        return out

    # ---- blobs & snapshots -------------------------------------------
    def put_blob(self, sha: str, content: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO blobs VALUES (?,?)", (sha, content))
        self.db.commit()

    def get_blob(self, sha: Optional[str]) -> Optional[str]:
        if not sha:
            return None
        r = self.db.execute("SELECT content FROM blobs WHERE sha=?", (sha,)).fetchone()
        return r["content"] if r else None

    def save_snapshot(self, run_id: str, label: str, snap: Snapshot) -> None:
        self.db.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?)",
                        (run_id, label, _now(), snap.model_dump_json()))
        self.db.commit()

    def get_snapshot(self, run_id: str, label: str) -> Optional[Snapshot]:
        r = self.db.execute("SELECT manifest FROM snapshots WHERE run_id=? AND label=?", (run_id, label)).fetchone()
        return Snapshot.model_validate_json(r["manifest"]) if r else None

    # ---- tests ---------------------------------------------------------
    def save_test_run(self, run_id: str, seq: int, outcomes: dict[str, str],
                      deps: dict[str, list[str]], global_files: list[str]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO test_results VALUES (?,?,?,?)",
                            [(run_id, seq, t, o) for t, o in outcomes.items()])
        rows = [(run_id, seq, t, f, 0) for t, fs in deps.items() for f in fs]
        rows += [(run_id, seq, "*", f, 1) for f in global_files]
        self.db.executemany("INSERT INTO test_deps VALUES (?,?,?,?,?)", rows)
        self.db.commit()

    def latest_test_results(self, run_id: str) -> dict[str, dict]:
        """{test_id: {outcome, seq, deps: [files], globals: [files]}} using each test's LATEST run."""
        out: dict[str, dict] = {}
        for r in self.db.execute("SELECT seq,test_id,outcome FROM test_results WHERE run_id=? ORDER BY seq", (run_id,)):
            out[r["test_id"]] = {"outcome": r["outcome"], "seq": r["seq"], "deps": [], "globals": []}
        by_seq: dict[int, dict] = {}
        for r in self.db.execute("SELECT seq,test_id,file,is_global FROM test_deps WHERE run_id=?", (run_id,)):
            d = by_seq.setdefault(r["seq"], {"deps": {}, "globals": []})
            if r["is_global"]:
                d["globals"].append(r["file"])
            else:
                d["deps"].setdefault(r["test_id"], []).append(r["file"])
        for t, info in out.items():
            d = by_seq.get(info["seq"], {"deps": {}, "globals": []})
            info["deps"] = sorted(d["deps"].get(t, []))
            info["globals"] = sorted(d["globals"])
        return out

    # ---- decisions -----------------------------------------------------
    def save_decision(self, run_id: str, approach: str, decision: str, body_json: str) -> None:
        self.db.execute("INSERT INTO decisions (run_id,created_at,approach,decision,body) VALUES (?,?,?,?,?)",
                        (run_id, _now(), approach, decision, body_json))
        self.db.commit()

    def latest_decision(self, run_id: str) -> Optional[dict]:
        r = self.db.execute("SELECT body FROM decisions WHERE run_id=? ORDER BY decision_id DESC LIMIT 1",
                            (run_id,)).fetchone()
        return json.loads(r["body"]) if r else None

    # ---- derived views -----------------------------------------------------
    def expected_manifest(self, run_id: str) -> Optional[Snapshot]:
        """Base snapshot + every recorded agent write = what the repo SHOULD look like at the checkpoint."""
        base = self.get_snapshot(run_id, "base")
        if base is None:
            return None
        files = dict(base.files)
        for ev in self.events(run_id, "WRITE"):
            p = ev["path"]
            if ev["hash_after"] is None:
                files.pop(p, None)
            else:
                from ..models import FileEntry
                files[p] = FileEntry(sha=ev["hash_after"], ast=ev["data"].get("ast"))
        return Snapshot(files=files)

    def timeline(self, run_id: str) -> list[TimelineEvent]:
        out = []
        for ev in self.events(run_id):
            detail = ""
            if ev["kind"] == "TEST_RUN":
                oc = ev["data"].get("outcomes", {})
                detail = f"{len(oc)} tests, {sum(1 for v in oc.values() if v == 'passed')} passed"
            elif ev["kind"] in ("UNTRACKED", "START", "INTERRUPT"):
                detail = ev["data"].get("note", "")
            out.append(TimelineEvent(seq=ev["seq"], kind=ev["kind"], path=ev["path"], symbols=ev["symbols"],
                                     detail=detail, actor="agent" if ev["kind"] in ("READ", "WRITE", "TEST_RUN") else None))
        return out

    # ---- LedgerReader (see interfaces.py) ---------------------------------
    def read_files(self, run_id: str) -> dict[str, str]:
        return {e["path"]: e["hash_after"] for e in self.events(run_id, "READ")}

    def agent_written_files(self, run_id: str) -> dict[str, Optional[str]]:
        return {e["path"]: e["hash_after"] for e in self.events(run_id, "WRITE")}

    def tested_ids(self, run_id: str) -> list[str]:
        return sorted(self.latest_test_results(run_id))
```
SQLite basics: it is a database in a single file (`.changeguard/ledger.db`). `INSERT` adds rows; `SELECT` reads them. We store lists/dicts as JSON text. A `PRIMARY KEY` is a unique row id.

## 8. Step 5 (Week 1–2) — the recorder: `recorder.py`
**Goal:** the **only** doorway through which an agent's actions enter the ledger: `read_file`, `write_file`, `delete_file`, `record_edit`, `run_tests`, `mark_untracked`, `interrupt`.
**Why this matters for honesty:** anything that changes the repo *without* going through this interface is, by definition, "not recorded". That is how we define `external`.
**`changeguard/recorder.py`**

```python
"""The Recorder: the ONLY way an agent's activity enters the ledger.

An agent (scripted or real) calls:
    read_file(path, symbols)   -> records an observation
    write_file(path, content)  -> writes the file AND records it as an agent edit
    record_edit(path)          -> "I already edited this file" (for hook-based integrations)
    run_tests(tests)           -> runs pytest with coverage, records outcomes + dependencies
    mark_untracked(note)       -> "something happened that I cannot record" (ledger becomes incomplete)

Attribution rule (see attribution.py): any later difference between the
repository and what the ledger expects was NOT made through this interface.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

from .ledger.db import Ledger
from .models import FileEntry
from .snapshot import entry_for, take_snapshot
from .testdeps import run_pytest


def default_ledger_path(repo) -> Path:
    return Path(repo) / ".changeguard" / "ledger.db"


class Recorder:
    def __init__(self, ledger: Ledger, run_id: str, repo):
        self.ledger, self.run_id, self.repo = ledger, run_id, Path(repo).resolve()

    # ---- lifecycle -------------------------------------------------------
    @classmethod
    def start(cls, repo, ledger_path=None, run_id: Optional[str] = None, late_start: bool = False,
              note: str = "") -> "Recorder":
        repo = Path(repo).resolve()
        ledger = Ledger(ledger_path or default_ledger_path(repo))
        run_id = run_id or "run-" + uuid.uuid4().hex[:8]
        ledger.create_run(run_id, str(repo), complete=not late_start,
                          note="recording started after the agent had already begun; " if late_start else "")
        snap = take_snapshot(repo)
        ledger.save_snapshot(run_id, "base", snap)
        for rel in snap.files:
            if rel.endswith(".py"):
                text = (repo / rel).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
                ledger.put_blob(snap.files[rel].sha, text)
        ledger.add_event(run_id, "START", data={"note": note or ("late start" if late_start else ""),
                                                "files": len(snap.files)})
        return cls(ledger, run_id, repo)

    @classmethod
    def attach(cls, repo, ledger_path=None, run_id: Optional[str] = None) -> "Recorder":
        """Re-open an existing run (used by `changeguard record ...` CLI calls)."""
        ledger = Ledger(ledger_path or default_ledger_path(repo))
        run_id = run_id or ledger.latest_run_id()
        if not run_id or not ledger.run_exists(run_id):
            raise ValueError("no run found - start one with `changeguard start` first")
        return cls(ledger, run_id, repo)

    def close(self) -> None:
        self.ledger.close()

    def interrupt(self, note: str = "") -> int:
        return self.ledger.add_event(self.run_id, "INTERRUPT", data={"note": note})

    # ---- agent actions ---------------------------------------------------------
    def read_file(self, path: str, symbols: Optional[list[str]] = None) -> str:
        e = entry_for(self.repo / path)
        text = ""
        if e is not None:
            text = (self.repo / path).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
            if path.endswith(".py"):
                self.ledger.put_blob(e.sha, text)
        self.ledger.add_event(self.run_id, "READ", path=path, symbols=sorted(symbols or []),
                              hash_after=e.sha if e else None, data={"ast": e.ast if e else None})
        return text

    def _record_write(self, path: str, before: Optional[FileEntry], after: Optional[FileEntry]) -> None:
        if after is not None and path.endswith(".py"):
            text = (self.repo / path).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
            self.ledger.put_blob(after.sha, text)
        self.ledger.add_event(self.run_id, "WRITE", path=path,
                              hash_before=before.sha if before else None,
                              hash_after=after.sha if after else None,
                              data={"ast": after.ast if after else None})

    def write_file(self, path: str, content: str) -> None:
        target = self.repo / path
        before = entry_for(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        self._record_write(path, before, entry_for(target))

    def delete_file(self, path: str) -> None:
        target = self.repo / path
        before = entry_for(target)
        target.unlink(missing_ok=True)
        self._record_write(path, before, None)

    def record_edit(self, path: str) -> bool:
        """Hook-style: the agent already changed `path` itself. Record it if it differs from the ledger's expectation."""
        expected = self.ledger.expected_manifest(self.run_id)
        before = expected.files.get(path) if expected else None
        after = entry_for(self.repo / path)
        if (before.sha if before else None) == (after.sha if after else None):
            return False
        self._record_write(path, before, after)
        return True

    def run_tests(self, tests: Optional[list[str]] = None) -> dict[str, str]:
        res = run_pytest(self.repo, tests, coverage=True)
        manifest = take_snapshot(self.repo)
        seq = self.ledger.add_event(self.run_id, "TEST_RUN",
                                    data={"outcomes": res.outcomes, "duration": res.duration,
                                          "returncode": res.returncode, "selected": tests or [],
                                          "manifest": manifest.model_dump()})
        self.ledger.save_test_run(self.run_id, seq, res.outcomes, res.deps, res.global_files)
        return res.outcomes

    def mark_untracked(self, note: str = "") -> None:
        self.ledger.add_event(self.run_id, "UNTRACKED", data={"note": note})
        self.ledger.mark_incomplete(self.run_id, note or "untracked activity")
```
**Try it:**
```powershell
changeguard start --repo experiments/toy_repo        # creates experiments/toy_repo/.changeguard/ (delete it afterwards; it is git-ignored)
```
Better: work on a copy (`Copy-Item -Recurse experiments\toy_repo $env:TEMP\demo` then `cd $env:TEMP\demo`).

---
## 9. Step 6 (Week 2) — attribution: `attribution.py`
**Goal:** build `Change` objects. BASE→EXPECTED: `actor=agent, phase=agent`. EXPECTED→CURRENT: `phase=interruption`, `actor=external` if ledger complete else `unknown`. Also `find_conflicts`: an **overlap** is an interruption change that touches a symbol the agent edited (or the same file if symbols are unknown); a **revert** is an interruption change that restored the file to its BASE content.
**`changeguard/attribution.py`**

```python
"""Change detection + attribution.

Three repository states matter:

    BASE      snapshot taken when the run started
    EXPECTED  BASE + every write recorded through the Recorder   (= where the agent left the repo)
    CURRENT   what is on disk now, when the agent resumes

    BASE -> EXPECTED   changes made by the agent        (actor "agent")
    EXPECTED -> CURRENT  changes made outside the recorder (actor "external",
                         or "unknown" when the ledger is incomplete)

Hashes cannot say WHO changed a file. We call a change "external" only because
it did not go through the recorded write interface and the ledger claims to be
complete. If the ledger is incomplete we honestly say "unknown".
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .ledger.db import Ledger
from .models import Change, FileEntry, Snapshot
from .snapshot import diff_snapshots
from .symbols import MODULE_SYMBOL, changed_symbols, parse_symbols


def _read_disk(repo: Path, rel: str) -> Optional[str]:
    try:
        return (repo / rel).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
    except (FileNotFoundError, IsADirectoryError):
        return None


def _is_format_only(a: Optional[FileEntry], b: Optional[FileEntry]) -> bool:
    return bool(a and b and a.ast and b.ast and a.ast == b.ast and a.sha != b.sha)


def _symbols_for(rel: str, kind: str, old_text: Optional[str], new_text: Optional[str]) -> list[str]:
    if not rel.endswith(".py"):
        return []
    if kind == "modified" and old_text is not None and new_text is not None:
        ch = changed_symbols(old_text, new_text)
        return sorted(ch) if ch is not None else []
    text = new_text if kind == "added" else old_text
    syms = parse_symbols(text or "")
    return sorted(syms) if syms else []


def build_changes(ledger: Ledger, run_id: str, base: Snapshot, expected: Snapshot,
                  current: Snapshot, repo: Path, ledger_complete: bool) -> list[Change]:
    changes: list[Change] = []
    n = 0
    for phase, old, new, actor in (
        ("agent", base, expected, "agent"),
        ("interruption", expected, current, "external" if ledger_complete else "unknown"),
    ):
        for rel, kind in diff_snapshots(old, new).items():
            n += 1
            a, b = old.files.get(rel), new.files.get(rel)
            old_text = ledger.get_blob(a.sha) if a else None
            new_text = (ledger.get_blob(b.sha) if phase == "agent" else _read_disk(repo, rel)) if b else None
            changes.append(Change(
                change_id=f"c{n}", file=rel, kind=kind, actor=actor, phase=phase,
                base_hash=a.sha if a else None, current_hash=b.sha if b else None,
                symbols=_symbols_for(rel, kind, old_text, new_text),
                format_only=_is_format_only(a, b)))
    return changes


def find_conflicts(changes: list[Change], base: Snapshot) -> tuple[list[Change], list[Change]]:
    """Return (overlapping interruption changes, reverted interruption changes).

    overlap : an outside change touches the same symbols (or, for non-Python files, the same file)
              that the agent changed.
    revert  : an outside change put a file the agent edited back to its BASE content.
    """
    agent = {c.file: c for c in changes if c.phase == "agent"}
    overlaps, reverts = [], []
    for c in changes:
        if c.phase != "interruption" or c.file not in agent:
            continue
        a = agent[c.file]
        base_entry = base.files.get(c.file)
        if c.current_hash == (base_entry.sha if base_entry else None):
            reverts.append(c)
            continue
        if c.format_only:
            continue
        if not c.file.endswith(".py") or not c.symbols or not a.symbols:
            overlaps.append(c)            # cannot compare symbols -> be conservative
        elif set(c.symbols) & set(a.symbols):
            overlaps.append(c)
    return overlaps, reverts
```

## 10. Step 7 (Week 3–4) — freshness
**Observations** (`freshness/observations.py`): each READ event becomes evidence `obs-<seq>`. *R1:* stale if the file's hash differs now. *R2:* stale only if the relied-on symbols' AST hashes differ (all symbols if the read was whole-file); format-only edits are fresh.
**`changeguard/freshness/observations.py`**

```python
"""Observation freshness.

An observation is "the agent read file F (and relied on symbols S)".
The agent's own writes count as implicit whole-file observations ("wobs"):
after writing F the agent holds a belief about F's content.

R1 (file level):   stale if F changed at all after the checkpoint.
R2 (symbol level): stale only if a symbol the agent relied on changed
                   (or, when no symbols were declared, if any symbol changed).
                   Format-only changes (comments, whitespace, docstrings) are ignored.
R3 (one-hop dependencies) is NOT implemented: see the "stretch" section of the Dev 1 guide.
"""
from __future__ import annotations

from ..ledger.db import Ledger
from ..models import Change, Evidence


def _subject(path: str, symbols: list[str]) -> str:
    return f"{path}::{','.join(symbols) if symbols else '*'}"


def observation_evidence(ledger: Ledger, run_id: str, interruption: dict[str, Change],
                         level: str = "R2") -> list[Evidence]:
    latest: dict[tuple, tuple[str, int, list[str]]] = {}
    for ev in ledger.events(run_id, "READ"):
        latest[("obs", ev["path"], tuple(ev["symbols"]))] = (f"obs-{ev['seq']}", ev["seq"], ev["symbols"])
    for ev in ledger.events(run_id, "WRITE"):
        latest[("wobs", ev["path"], ())] = (f"wobs-{ev['seq']}", ev["seq"], [])

    out: list[Evidence] = []
    for (_, path, _), (eid, _seq, symbols) in sorted(latest.items(), key=lambda kv: kv[1][1]):
        ch = interruption.get(path)
        code = None
        if ch is not None:
            if level == "R1":
                code = "OBS_FILE_CHANGED"
            elif ch.format_only:
                code = None                                   # R2 ignores formatting-only edits
            elif ch.kind == "deleted" or not path.endswith(".py") or (ch.kind == "modified" and not ch.symbols):
                code = "OBS_FILE_CHANGED"                      # cannot compare symbols
            elif not symbols or set(symbols) & set(ch.symbols):
                code = "OBS_SYMBOL_CHANGED"
        out.append(Evidence(evidence_id=eid, kind="observation", subject=_subject(path, symbols),
                            status="stale" if code else "fresh",
                            reason_codes=[code] if code else [], files=[path]))
    return out
```

**Test results** (`freshness/results.py`): a recorded test result is **stale** (a) with `TEST_DEP_CHANGED` if a file the test executed (or a global file) changed during the interruption, and (b) with `AGENT_EDIT_UNTESTED` if the agent edited a file that test executes *after* the test ran. Python files the agent edited that no test run executed are returned separately.
**`changeguard/freshness/results.py`**

```python
"""Test-result freshness.

A recorded test result is evidence that "test T passed/failed when the code looked like X".
It is stale when a file T executed (its dependency) is no longer like X:

    manifest at the test run   (RUN)
    expected state             (EXPECTED)  - where the agent left the repo
    current state              (CURRENT)

    RUN != EXPECTED  -> the AGENT edited a dependency after the test ran  -> AGENT_EDIT_UNTESTED
    EXPECTED != CURRENT -> someone ELSE changed a dependency               -> TEST_DEP_CHANGED

Format-only changes (identical normalised AST) do not count.
Global dependencies (import-time-only files) count for every test.
"""
from __future__ import annotations

from typing import Optional

from ..ledger.db import Ledger
from ..models import Evidence, FileEntry, Snapshot


def _differs(a: Optional[FileEntry], b: Optional[FileEntry]) -> bool:
    if a is None and b is None:
        return False
    if a is None or b is None:
        return True
    if a.ast and b.ast:
        return a.ast != b.ast
    return a.sha != b.sha


def evaluate_test_results(ledger: Ledger, run_id: str, expected: Snapshot, current: Snapshot
                  ) -> tuple[list[Evidence], list[str]]:
    """Return (evidence for every recorded test, python files the agent edited without a covering test)."""
    results = ledger.latest_test_results(run_id)
    manifests = {ev["seq"]: Snapshot.model_validate(ev["data"]["manifest"])
                 for ev in ledger.events(run_id, "TEST_RUN") if "manifest" in ev["data"]}
    evidence: list[Evidence] = []
    for test_id, info in sorted(results.items()):
        manifest = manifests.get(info["seq"], Snapshot())
        agent_files, ext_files = [], []
        for f in sorted(set(info["deps"]) | set(info["globals"])):
            if _differs(manifest.files.get(f), expected.files.get(f)):
                agent_files.append(f)
            if _differs(expected.files.get(f), current.files.get(f)):
                ext_files.append(f)
        codes = []
        if ext_files:
            codes.append("TEST_DEP_CHANGED")
        if agent_files:
            codes.append("AGENT_EDIT_UNTESTED")
        evidence.append(Evidence(evidence_id=f"test-{test_id}", kind="test_result", subject=test_id,
                                 status="stale" if codes else "fresh", reason_codes=codes,
                                 files=sorted(set(agent_files) | set(ext_files))))

    # Python files the agent wrote that no later test run executed.
    last_write: dict[str, int] = {}
    for ev in ledger.events(run_id, "WRITE"):
        last_write[ev["path"]] = ev["seq"]
    untested = []
    for path, wseq in last_write.items():
        if not path.endswith(".py"):
            continue
        covered = any(i["seq"] > wseq and path in i["deps"] for i in results.values())
        if not covered:
            untested.append(path)
    return evidence, sorted(untested)
```
**Known precision limit:** dependencies are file-level, so `test_base_price` is flagged when `discount()` changes — it shows up as "unnecessary caution" in the numbers. Do not "fix" this by hiding it; it is a finding.

## 11. Step 8 (Week 3) — policy and explanations
**Policy** is a pure function: same input → same output. Read the docstring: it is the specification.
**`changeguard/policy.py`**

```python
"""Recovery policy: deterministic rules, no machine learning, no LLM.

    ESCALATE    ledger incomplete AND a relevant change exists      -> LEDGER_INCOMPLETE
                an outside change overlaps an agent edit            -> EDIT_OVERLAP
                an outside change reverted an agent edit            -> EDIT_REVERTED
                more changed files than MASS_CHANGE_THRESHOLD       -> MASS_CHANGE
    REVALIDATE  any stale observation or stale test result          -> OBS_* / TEST_DEP_CHANGED
                a python edit by the agent no test has verified     -> AGENT_EDIT_UNTESTED
    CONTINUE    otherwise                                           -> NO_RELEVANT_CHANGE

All applicable reasons are reported, the decision is the most cautious one.
Informational reasons (FORMAT_ONLY, NEW_OR_DELETED_FILE) never change the decision on their own.
"""
from __future__ import annotations

from .constants import MASS_CHANGE_THRESHOLD
from .models import Change, Decision, Evidence, Reason


def _who(c: Change) -> str:
    return "externally" if c.actor == "external" else "by an unknown actor" if c.actor == "unknown" else "by the agent"


def apply_policy(*, approach: str, ledger_complete: bool, incomplete_note: str, changes: list[Change],
                 overlaps: list[Change], reverts: list[Change], evidence: list[Evidence],
                 untested_files: list[str], results: dict, threshold: int = MASS_CHANGE_THRESHOLD) -> Decision:
    interruption = [c for c in changes if c.phase == "interruption"]
    relevant = [c for c in interruption if not c.format_only]
    reasons: list[Reason] = []
    esc = rev = False

    # ---- informational reasons ----
    for c in interruption:
        if c.format_only:
            reasons.append(Reason(code="FORMAT_ONLY", files=[c.file], change_ids=[c.change_id],
                                  message=f"{c.file} changed {_who(c)} but only in formatting/comments; ignored."))
        if c.kind in ("added", "deleted"):
            reasons.append(Reason(code="NEW_OR_DELETED_FILE", files=[c.file], change_ids=[c.change_id],
                                  message=f"{c.file} was {c.kind} {_who(c)}."))

    # ---- ESCALATE rules ----
    if not ledger_complete and relevant:
        esc = True
        reasons.append(Reason(code="LEDGER_INCOMPLETE", files=[c.file for c in relevant],
                              change_ids=[c.change_id for c in relevant],
                              message="The activity ledger is incomplete (" + (incomplete_note.strip("; ") or "unrecorded activity")
                                      + "), so changes cannot be attributed safely."))
    for c in overlaps:
        esc = True
        reasons.append(Reason(code="EDIT_OVERLAP", files=[c.file], change_ids=[c.change_id],
                              message=f"{c.file} was changed {_who(c)} in {', '.join(c.symbols) or 'the same file'}, "
                                      "which the agent also edited."))
    for c in reverts:
        esc = True
        reasons.append(Reason(code="EDIT_REVERTED", files=[c.file], change_ids=[c.change_id],
                              message=f"{c.file} was restored to its original content {_who(c)}, undoing the agent's edit."))
    if len(interruption) > threshold:
        esc = True
        reasons.append(Reason(code="MASS_CHANGE", files=[c.file for c in interruption],
                              change_ids=[c.change_id for c in interruption],
                              message=f"{len(interruption)} files changed during the interruption (limit {threshold})."))

    # ---- REVALIDATE rules ----
    stale = [e for e in evidence if e.status == "stale"]
    by_file = {c.file: c for c in interruption}
    for e in stale:
        if e.kind != "observation":
            continue
        f = e.files[0]
        c = by_file.get(f)
        sym = f" (symbols: {', '.join(c.symbols)})" if c and c.symbols else ""
        rev = True
        reasons.append(Reason(code=e.reason_codes[0], files=[f], evidence_ids=[e.evidence_id],
                              change_ids=[c.change_id] if c else [],
                              message=f"Observation {e.subject} is stale: {f} changed {_who(c) if c else ''}{sym}."))
    for code in ("TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED"):
        tests = [e for e in stale if e.kind == "test_result" and code in e.reason_codes]
        if tests:
            rev = True
            files = sorted({f for e in tests for f in e.files})
            names = [e.subject for e in tests]
            shown = ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
            what = ("were executed against files that changed outside the agent's recorded work"
                    if code == "TEST_DEP_CHANGED" else "ran before the agent edited the files they execute")
            reasons.append(Reason(code=code, files=files, evidence_ids=[e.evidence_id for e in tests],
                                  change_ids=[c.change_id for c in changes if c.file in files and c.phase ==
                                              ("interruption" if code == "TEST_DEP_CHANGED" else "agent")],
                                  message=f"{len(tests)} recorded test result(s) {what} ({', '.join(files)}): {shown}."))
    tests_to_rerun = sorted({e.subject for e in stale if e.kind == "test_result"})
    rerun_all = False
    for f in untested_files:
        rev = True
        dependents = sorted(t for t, i in results.items() if f in i["deps"])
        tests_to_rerun = sorted(set(tests_to_rerun) | set(dependents))
        if not dependents:
            rerun_all = True
        reasons.append(Reason(code="AGENT_EDIT_UNTESTED", files=[f],
                              change_ids=[c.change_id for c in changes if c.file == f and c.phase == "agent"],
                              message=f"The agent edited {f} but no later test run executed it."
                                      + ("" if dependents else " No recorded test covers it, so the full suite is needed.")))

    decision = "ESCALATE" if esc else "REVALIDATE" if rev else "CONTINUE"
    if decision == "CONTINUE":
        reasons.append(Reason(code="NO_RELEVANT_CHANGE",
                              message="No stale evidence or conflicting change was found; previous work is still reliable."))
    reread = sorted({e.files[0] for e in stale if e.kind == "observation"})
    summary = {
        "CONTINUE": "Safe to continue: nothing the agent relied on has changed.",
        "REVALIDATE": f"Revalidate first: {len(reread)} file(s) to re-read, "
                      f"{'the full suite' if rerun_all else str(len(tests_to_rerun)) + ' test(s)'} to re-run.",
        "ESCALATE": "Ask a human: " + "; ".join(sorted({r.code for r in reasons if r.code in
                    ('LEDGER_INCOMPLETE', 'EDIT_OVERLAP', 'EDIT_REVERTED', 'MASS_CHANGE')})) + ".",
    }[decision]
    return Decision(approach=approach, decision=decision, ledger_complete=ledger_complete, changes=changes,
                    stale_evidence=stale, fresh_evidence=[e for e in evidence if e.status == "fresh"],
                    tests_to_rerun=tests_to_rerun, rerun_all=rerun_all, reread_files=reread,
                    reasons=reasons, summary=summary)
```
**Explanations** turn a `Decision` into text a human can read:
**`changeguard/explain.py`**

```python
"""Turn a Decision into a human-readable explanation (deterministic template, no LLM)."""
from __future__ import annotations

from .models import Decision


def explain_decision(d: Decision) -> str:
    lines = [f"DECISION: {d.decision}", d.summary, ""]
    lines.append("Why:")
    for r in d.reasons:
        lines.append(f"  [{r.code}] {r.message}")
    interruption = [c for c in d.changes if c.phase == "interruption"]
    agent = [c for c in d.changes if c.phase == "agent"]
    lines += ["", "What changed:"]
    for c in agent:
        lines.append(f"  - {c.file} {c.kind} by the agent" + (f" ({', '.join(c.symbols)})" if c.symbols else ""))
    for c in interruption:
        tag = " [format only]" if c.format_only else ""
        lines.append(f"  - {c.file} {c.kind} during the interruption by {c.actor}"
                     + (f" ({', '.join(c.symbols)})" if c.symbols else "") + tag)
    if not d.changes:
        lines.append("  (no changes)")
    lines += ["", f"Stale evidence: {len(d.stale_evidence)}   Still fresh: {len(d.fresh_evidence)}"]
    for e in d.stale_evidence:
        lines.append(f"  - {e.kind}: {e.subject}  <- {', '.join(e.reason_codes)}")
    lines += ["", "Next steps:"]
    if d.decision == "CONTINUE":
        lines.append("  - Resume. Nothing needs to be re-read or re-run.")
    else:
        verb = "Resolve first (human decision needed)" if d.decision == "ESCALATE" else "Before resuming"
        if d.reread_files:
            lines.append(f"  - {verb}: re-read {', '.join(d.reread_files)}")
        if d.rerun_all:
            lines.append(f"  - {verb}: re-run the FULL test suite")
        elif d.tests_to_rerun:
            lines.append(f"  - {verb}: re-run {len(d.tests_to_rerun)} test(s): " + ", ".join(d.tests_to_rerun[:6])
                         + (" ..." if len(d.tests_to_rerun) > 6 else ""))
        if d.decision == "ESCALATE":
            lines.append("  - Do NOT let the agent overwrite the changed files until a human has reviewed them.")
    return "\n".join(lines)
```

## 12. Step 9 (Week 3–4) — the engine: `engine.py`
Ties everything: load snapshots, take the CURRENT snapshot, build changes, find conflicts, evaluate evidence, apply policy, store the decision. It implements `Recoverer`, so Developer 2 can call `ChangeGuardRecoverer(level="R2").decide(RecoveryInput(...))` without knowing anything inside.
**`changeguard/engine.py`**

```python
"""ChangeGuardRecoverer: glues snapshots, attribution, freshness and policy together.

Implements the shared `Recoverer` interface, so the experiment runner treats it
exactly like the two baselines.
"""
from __future__ import annotations

from pathlib import Path

from .attribution import build_changes, find_conflicts
from .freshness.observations import observation_evidence
from .freshness.results import evaluate_test_results
from .ledger.db import Ledger
from .models import Decision, RecoveryInput
from .policy import apply_policy
from .snapshot import take_snapshot


class ChangeGuardRecoverer:
    def __init__(self, level: str = "R2", name: str | None = None):
        assert level in ("R1", "R2")
        self.level = level
        self.name = name or ("changeguard" if level == "R2" else "changeguard-r1")

    def decide(self, inp: RecoveryInput) -> Decision:
        repo = Path(inp.repo_path)
        ledger = Ledger(inp.ledger_path)
        try:
            run = inp.run_id
            base = ledger.get_snapshot(run, "base")
            expected = ledger.expected_manifest(run)
            if base is None or expected is None:
                raise ValueError(f"run {run!r} has no base snapshot in {inp.ledger_path}")
            current = take_snapshot(repo)
            complete = ledger.is_complete(run)
            changes = build_changes(ledger, run, base, expected, current, repo, complete)
            overlaps, reverts = find_conflicts(changes, base)
            interruption = {c.file: c for c in changes if c.phase == "interruption"}
            obs = observation_evidence(ledger, run, interruption, self.level)
            tests, untested = evaluate_test_results(ledger, run, expected, current)
            note = ledger.db.execute("SELECT incomplete_note FROM runs WHERE run_id=?", (run,)).fetchone()[0]
            decision = apply_policy(approach=self.name, ledger_complete=complete, incomplete_note=note or "",
                                    changes=changes, overlaps=overlaps, reverts=reverts,
                                    evidence=obs + tests, untested_files=untested,
                                    results=ledger.latest_test_results(run))
            ledger.add_event(run, "DECISION", data={"decision": decision.decision, "note": decision.summary})
            ledger.save_decision(run, self.name, decision.decision, decision.model_dump_json())
            return decision
        finally:
            ledger.close()
```

## 13. Step 10 — CLI, API, contract export
**`changeguard/cli.py`**

```python
"""ChangeGuard command line interface (Typer).

    changeguard start      begin recording a run (takes the BASE snapshot)
    changeguard record     read | edit | test | untracked  (called by an agent or its hooks)
    changeguard snapshot   show what differs from where the agent left the repo
    changeguard decide     CONTINUE / REVALIDATE / ESCALATE for the current repo state
    changeguard explain    re-print the explanation of the latest decision
    changeguard experiments ...   (owned by Developer 2, see experiments/cli.py)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer

from .engine import ChangeGuardRecoverer
from .explain import explain_decision
from .ledger.db import Ledger
from .models import Decision, RecoveryInput
from .recorder import Recorder, default_ledger_path
from .snapshot import diff_snapshots, take_snapshot

app = typer.Typer(help="Agent-aware recovery after interruptions.", no_args_is_help=True, add_completion=False)
record_app = typer.Typer(help="Record agent activity.", no_args_is_help=True)
app.add_typer(record_app, name="record")

Repo = typer.Option(".", "--repo", "-r", help="Path of the repository.")
Db = typer.Option(None, "--db", help="Ledger path (default: <repo>/.changeguard/ledger.db).")
Run = typer.Option(None, "--run", help="Run id (default: the latest run).")


def _db(repo: Path, db: Optional[Path]) -> Path:
    return Path(db) if db else default_ledger_path(repo)


@app.command()
def start(repo: Path = Repo, db: Optional[Path] = Db, run_id: Optional[str] = typer.Option(None, "--run-id"),
          late_start: bool = typer.Option(False, "--late-start", help="Recording began after the agent had already started.")):
    """Begin a run: take the BASE snapshot and create the ledger."""
    rec = Recorder.start(repo, _db(repo, db), run_id=run_id, late_start=late_start)
    typer.echo(f"started run {rec.run_id}  ({len(take_snapshot(repo).files)} files, ledger: {_db(repo, db)})")
    rec.close()


@record_app.command("read")
def record_read(path: str, symbol: List[str] = typer.Option([], "--symbol", "-s", help="Symbols the agent relied on."),
                repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run):
    """Record that the agent read PATH."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    rec.read_file(path, symbol)
    typer.echo(f"recorded read of {path}" + (f" (symbols: {', '.join(symbol)})" if symbol else ""))
    rec.close()


@record_app.command("edit")
def record_edit(path: str, repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run):
    """Record that the agent already edited PATH (compares disk with the ledger's expectation)."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    typer.echo(f"recorded edit of {path}" if rec.record_edit(path) else f"{path}: no difference from the ledger, nothing recorded")
    rec.close()


@record_app.command("test")
def record_test(tests: List[str] = typer.Argument(None), repo: Path = Repo, db: Optional[Path] = Db,
                run: Optional[str] = Run):
    """Run pytest (all tests, or the given node ids) and record outcomes and dependencies."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    out = rec.run_tests(list(tests) if tests else None)
    passed = sum(1 for v in out.values() if v == "passed")
    typer.echo(f"recorded {len(out)} test results ({passed} passed)")
    rec.close()


@record_app.command("untracked")
def record_untracked(note: str = typer.Option("", "--note"), repo: Path = Repo, db: Optional[Path] = Db,
                     run: Optional[str] = Run):
    """Record that the agent did something the ledger cannot see (e.g. an arbitrary shell command)."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    rec.mark_untracked(note)
    typer.echo("ledger marked incomplete")
    rec.close()


@app.command()
def snapshot(repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run,
             label: Optional[str] = typer.Option(None, "--label", help="Also save the snapshot under this name.")):
    """Show which files differ from where the agent left the repository."""
    ledger = Ledger(_db(repo, db))
    run_id = run or ledger.latest_run_id()
    expected, current = ledger.expected_manifest(run_id), take_snapshot(repo)
    if label:
        ledger.save_snapshot(run_id, label, current)
    diff = diff_snapshots(expected, current)
    typer.echo(f"run {run_id}: {len(current.files)} files, {len(diff)} differ from the ledger's expected state")
    for p, k in diff.items():
        typer.echo(f"  {k:9s} {p}")
    ledger.close()


@app.command()
def decide(repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run,
           level: str = typer.Option("R2", "--level", help="Observation freshness level: R1 or R2."),
           as_json: bool = typer.Option(False, "--json", help="Print the Decision as JSON.")):
    """Decide CONTINUE / REVALIDATE / ESCALATE for the repository as it is now."""
    ledger = Ledger(_db(repo, db))
    run_id = run or ledger.latest_run_id()
    ledger.close()
    dec = ChangeGuardRecoverer(level).decide(RecoveryInput(repo_path=str(repo), ledger_path=str(_db(repo, db)),
                                                           run_id=run_id))
    typer.echo(dec.model_dump_json(indent=2) if as_json else explain_decision(dec))


@app.command()
def explain(repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run):
    """Re-print the explanation of the latest stored decision."""
    ledger = Ledger(_db(repo, db))
    run_id = run or ledger.latest_run_id()
    body = ledger.latest_decision(run_id)
    ledger.close()
    if body is None:
        typer.echo("no decision stored yet - run `changeguard decide` first")
        raise typer.Exit(1)
    typer.echo(explain_decision(Decision.model_validate(body)))


# Developer 2's sub-application is attached if it exists, so Dev 1 can run without it.
try:  # pragma: no cover - trivial wiring
    from experiments.cli import app as experiments_app
    app.add_typer(experiments_app, name="experiments")
except ImportError:
    pass

if __name__ == "__main__":
    app()
```

Real demo (reference run, Linux). Agent reads `config.py` and `pricing.py::price`, runs tests, edits `cart.py`; a developer then changes the tax rate:
```text
> changeguard start
started run run-40d3248c  (21 files, ledger: .changeguard/ledger.db)
> changeguard record read shop/config.py
recorded read of shop/config.py
> changeguard record read shop/pricing.py --symbol price
recorded read of shop/pricing.py (symbols: price)
> changeguard record test
recorded 13 test results (13 passed)
> (agent edits shop/cart.py: count() now returns len(list(cart)))
> changeguard record edit shop/cart.py
recorded edit of shop/cart.py
> (developer edits shop/config.py while the agent is away: tax 0.10 -> 0.12)
> changeguard decide
DECISION: REVALIDATE
Revalidate first: 1 file(s) to re-read, 4 test(s) to re-run.

Why:
  [OBS_SYMBOL_CHANGED] Observation shop/config.py::* is stale: shop/config.py changed externally (symbols: tax_rate).
  [TEST_DEP_CHANGED] 2 recorded test result(s) were executed against files that changed outside the agent's recorded work (shop/cart.py, shop/config.py): tests/test_cart.py::test_total, tests/test_pricing.py::test_price_includes_tax.
  [AGENT_EDIT_UNTESTED] 3 recorded test result(s) ran before the agent edited the files they execute (shop/cart.py, shop/config.py): tests/test_cart.py::test_cart_limit, tests/test_cart.py::test_count, tests/test_cart.py::test_total.
  [AGENT_EDIT_UNTESTED] The agent edited shop/cart.py but no later test run executed it.

What changed:
  - shop/cart.py modified by the agent (count)
  - shop/config.py modified during the interruption by external (tax_rate)
```
(The `decide` output continues with "What changed", the evidence list and "Next steps"; it was cut to 12 lines here.)
Note the honest detail: the agent edited `cart.py` **after** the tests ran, so the cart tests are also reported (`AGENT_EDIT_UNTESTED`).

**Read-only API** (`api/app.py`): serves four JSON endpoints from the report folder. It never opens the ledger.
**`changeguard/api/app.py`**

```python
"""Read-only API over the experiment report JSON. No writes, no database access.

    uvicorn changeguard.api.app:app --port 8000

CHANGEGUARD_REPORT_DIR overrides the folder (default: experiments/results/report).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from changeguard.constants import SCHEMA_VERSION

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "experiments" / "results" / "report"


def report_dir() -> Path:
    return Path(os.environ.get("CHANGEGUARD_REPORT_DIR", DEFAULT_DIR))


app = FastAPI(title="ChangeGuard (read-only)", version=SCHEMA_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET"], allow_headers=["*"])


def _load(path: Path):
    if not path.is_file():
        raise HTTPException(404, f"{path.name} not found - run `changeguard experiments report` first")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/health")
def health():
    return {"status": "ok", "schema_version": SCHEMA_VERSION, "report_present": (report_dir() / "summary.json").is_file()}


@app.get("/api/scenarios")
def scenarios():
    return _load(report_dir() / "scenarios.json")


@app.get("/api/scenarios/{sid}")
def scenario(sid: str):
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", sid):          # never let the id build an arbitrary path
        raise HTTPException(400, "bad scenario id")
    return _load(report_dir() / "scenarios" / f"{sid}.json")


@app.get("/api/experiments/summary")
def summary():
    return _load(report_dir() / "summary.json")
```
Run: `uvicorn changeguard.api.app:app --port 8000` then open http://127.0.0.1:8000/docs. (404 "report not found" until Developer 2's `report` step has run, or set `CHANGEGUARD_REPORT_DIR` to a folder with the example files.)

**Contract export** (`export_contracts.py`) writes `contracts/v1/schemas/*.json` from the Pydantic models and the example files from real results:
**`changeguard/export_contracts.py`**

```python
"""Writes contracts/v1/schemas/*.json from the Pydantic models, and examples/*.json from real results.

    python -m changeguard.export_contracts            # schemas only
    python -m changeguard.export_contracts --examples # also copy example files from experiments/results/report
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "contracts" / "v1"


def export_schemas() -> list[str]:
    from changeguard.models import Decision, RecoveryInput, TimelineEvent
    from experiments.models import ExperimentSummary, Scenario, ScenarioDetail, ScenarioSummary, Truth
    models = {"Decision": Decision, "RecoveryInput": RecoveryInput, "TimelineEvent": TimelineEvent,
              "Scenario": Scenario, "Truth": Truth, "ScenarioSummary": ScenarioSummary,
              "ScenarioDetail": ScenarioDetail, "ExperimentSummary": ExperimentSummary}
    out = CONTRACTS / "schemas"
    out.mkdir(parents=True, exist_ok=True)
    for name, m in models.items():
        (out / f"{name}.schema.json").write_text(json.dumps(m.model_json_schema(), indent=2) + "\n", encoding="utf-8")
    return sorted(models)


def export_examples() -> list[str]:
    report = ROOT / "experiments" / "results" / "report"
    ex = CONTRACTS / "examples"
    ex.mkdir(parents=True, exist_ok=True)
    pick = {"decision_continue.json": "07_irrelevant_notes", "decision_revalidate.json": "01_read_changed_tax_rate",
            "decision_escalate.json": "04_overlap_same_symbol"}
    done = []
    for fname, sid in pick.items():
        p = report / "scenarios" / f"{sid}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))["decisions"]["changeguard"]
            (ex / fname).write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
            done.append(fname)
    for src, dst in [("summary.json", "experiment_summary.json"), ("scenarios.json", "scenarios_index.json"),
                     ("scenarios/01_read_changed_tax_rate.json", "scenario_detail.json")]:
        if (report / src).exists():
            (ex / dst).write_text((report / src).read_text(encoding="utf-8"), encoding="utf-8")
            done.append(dst)
    return done


if __name__ == "__main__":
    print("schemas:", export_schemas())
    if "--examples" in sys.argv:
        print("examples:", export_examples())
```

---
## 14. Tests you must write and keep green (`tests/engine/`)
Shared fixture `toy` copies the toy repo into a temp folder:
**`tests/conftest.py`**

```python
import shutil
from pathlib import Path

import pytest

TOY = Path(__file__).resolve().parent.parent / "experiments" / "toy_repo"


@pytest.fixture
def toy(tmp_path):
    """A fresh copy of the toy repo in a temp folder."""
    dst = tmp_path / "repo"
    shutil.copytree(TOY, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
    return dst
```
End-to-end engine tests (each one builds a real run in a temp repo — slower, about a second each):
**`tests/engine/test_recovery_engine.py`**

```python
"""End-to-end engine tests on a copy of the toy repo (they run real pytest + coverage inside the copy)."""
import pytest

from changeguard.engine import ChangeGuardRecoverer
from changeguard.models import RecoveryInput
from changeguard.recorder import Recorder


def decide(repo, rec, level="R2"):
    inp = RecoveryInput(repo_path=str(repo), ledger_path=str(rec.ledger.path), run_id=rec.run_id)
    return ChangeGuardRecoverer(level=level).decide(inp)


def edit(repo, rel, old, new):
    p = repo / rel
    p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8", newline="\n")


def codes(d):
    return {r.code for r in d.reasons}


@pytest.fixture
def run(toy):
    rec = Recorder.start(toy)
    rec.read_file("shop/config.py")
    rec.read_file("shop/pricing.py", ["price"])
    rec.write_file("shop/cart.py", (toy / "shop/cart.py").read_text(encoding="utf-8").replace(
        "    return len(cart)\n", "    return len(list(cart))\n"))
    rec.run_tests()
    rec.interrupt()
    return toy, rec


def test_no_change_continues(run):
    toy, rec = run
    d = decide(toy, rec)
    assert d.decision == "CONTINUE" and codes(d) == {"NO_RELEVANT_CHANGE"}


def test_changed_read_symbol_and_dependent_tests_revalidate(run):
    toy, rec = run
    edit(toy, "shop/config.py", "return 0.10", "return 0.12")
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE"
    assert {"OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED"} <= codes(d)
    assert "tests/test_cart.py::test_total" in d.tests_to_rerun
    assert "tests/test_auth.py::test_login" not in d.tests_to_rerun
    assert d.reread_files == ["shop/config.py"]
    assert {c.actor for c in d.changes if c.phase == "interruption"} == {"external"}
    assert {c.actor for c in d.changes if c.phase == "agent"} == {"agent"}


def test_comment_only_change_does_not_revalidate_at_r2(run):
    toy, rec = run
    edit(toy, "shop/pricing.py", "def base_price(item):", "# comment\ndef base_price(item):")
    d = decide(toy, rec)
    assert d.decision == "CONTINUE"
    assert decide(toy, rec, "R1").decision == "REVALIDATE"       # R1 is file-level, so it over-reacts


def test_overlap_escalates(run):
    toy, rec = run
    edit(toy, "shop/cart.py", "return len(list(cart))", "return len(cart) + 0")
    assert "EDIT_OVERLAP" in codes(decide(toy, rec))
    assert decide(toy, rec).decision == "ESCALATE"


def test_revert_escalates(run):
    toy, rec = run
    edit(toy, "shop/cart.py", "return len(list(cart))", "return len(cart)")
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "EDIT_REVERTED" in codes(d)


def test_mass_change_escalates(run):
    toy, rec = run
    for i in range(6):
        (toy / "shop" / f"extra{i}.py").write_text(f"X = {i}\n", encoding="utf-8")
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "MASS_CHANGE" in codes(d)


def test_untracked_marker_with_change_escalates(run):
    toy, rec = run
    rec.mark_untracked("edited outside the recorder")
    edit(toy, "shop/utils.py", "cents // 100", "cents // 10 // 10")
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "LEDGER_INCOMPLETE" in codes(d) and not d.ledger_complete


def test_untested_agent_edit_has_its_own_reason(toy):
    rec = Recorder.start(toy)
    rec.run_tests()
    rec.write_file("shop/utils.py", (toy / "shop/utils.py").read_text(encoding="utf-8").replace("cents // 100", "cents // 10 // 10"))
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE" and "AGENT_EDIT_UNTESTED" in codes(d)


def test_decide_is_deterministic(run):
    toy, rec = run
    edit(toy, "shop/config.py", "return 0.10", "return 0.12")
    a, b = decide(toy, rec), decide(toy, rec)
    assert a.model_dump() == b.model_dump()


def test_non_python_data_file_is_a_documented_blind_spot(toy):
    rec = Recorder.start(toy)
    rec.run_tests()
    edit(toy, "shop/loyalty.json", '"gold": 3', '"gold": 4')
    d = decide(toy, rec)
    assert d.decision == "CONTINUE"        # coverage.py cannot see JSON files: this limit is stated in the docs
```
Run everything: `python -m pytest tests -q`. Reference output:
```text
============================== 32 passed in 6.42s ==============================
```

**Writing a new test (recipe):** copy a test, change the file edit, change the expected reason code, run only it with `-k name`.

## 15. Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `usage: ... unrecognized arguments: --cov` | pytest-cov not in the active Python → activate `.venv` |
| tests recorded 0, return code 4/5 | pytest could not run (see `res.output`), or wrong working folder |
| `no run found - start one with changeguard start` | run `changeguard start` in that repo first (ledger lives in `<repo>/.changeguard/`) |
| Decision unexpectedly CONTINUE after editing a `.json` file | **expected**: coverage cannot see non-Python files (documented blind spot) |
| Changed file not detected | check `constants.py` ignore lists; same-second rewrite → `PYTHONDONTWRITEBYTECODE` |
| `PermissionError` on Windows when deleting temp repos | files are read-only (git objects) or locked; use `rmtree_force` from `experiments/suite.py` |
| Everything shows as changed on Windows | line endings: set `core.autocrlf false`; we normalise CRLF→LF, so check you did not change normalisation |
| `sqlite3.OperationalError: database is locked` | another process (antivirus, a second terminal) has the ledger open; close it |

## 16. Git collaboration (both developers)
* One repository, `main` always green. Branches: `d1/<topic>` (you), `d2/<topic>` (D2). Small commits: `git add <files>`; `git commit -m "engine: add snapshot diff"`.
* Push your branch, open a Pull Request, ask the other developer to read it (shared files **require** the other's approval). Merge only when `python -m pytest tests -q` passes.
* `git pull --rebase origin main` before you push. If there is a conflict, open the file, keep both intended changes, remove the `<<<<<<<` markers, `git add`, `git rebase --continue`.
* Tags: `contracts-v1` (end of W1), `policy-frozen` (mid W5), `v1.0` (W6).
* Never commit `.venv/`, `.changeguard/`, `node_modules/` (the provided `.gitignore` covers them).

## 17. Week-by-week checklist for Developer 1
| Week | Do | Done when |
|---|---|---|
| 1 | §1–§8 (without attribution), contracts freeze | spike printed; `tests/engine/test_symbols_snapshot.py` green; example JSON exported |
| 2 | §9, engine v0, CLI start/record/snapshot/decide | headline scenario → REVALIDATE, change shown as external |
| 3 | §10 results freshness, §11 policy + 11 reason codes | `test_login` not re-run when only pricing-side files change |
| 4 | §10 observations R1/R2, incomplete ledger, §13 API | `test_recovery_engine.py` green; API tests green |
| 5 | fix bugs found by D2's scenarios; **freeze** `MASS_CHANGE_THRESHOLD` | tag `policy-frozen` |
| 6 | docs, clean clone test on Windows | acceptance checklist in the Integration Guide |

**Acceptance criteria (Developer 1):** all engine tests green on Windows and your machine; `changeguard decide` prints decision + reasons + next steps; `decide` is deterministic (same input twice → identical JSON, tested); JSON validates against `contracts/v1/schemas/Decision.schema.json`; no network access at runtime; known limits documented, not hidden.
