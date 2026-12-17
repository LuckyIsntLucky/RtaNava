# Eco AI – ChangeGuard: Developer 2 Guide
## Experiments, Baselines, Report and Frontend — implementation manual for beginners

Read the **Master Project Guide** first. You own everything under `experiments/`, `frontend/`, `tests/experiments/`, plus README/demo in Week 6.

> **Honesty box.** The code listings are taken from a reference repository built and tested on **Linux**. **Nothing was run on Windows 10.** All outputs/numbers shown are real outputs of that run and are *not* predictions for your run. The scenarios and the oracle are written by us, so the results measure "agreement with our scenario rules", not real-world truth. The reference code is an **answer key**: type it in module by module so you understand it.

## 0. What you own, need, give
| You own | You need from Developer 1 | You give Developer 1 |
|---|---|---|
| `experiments/*`, `frontend/*`, `tests/experiments/` | `Recoverer.decide()` (real engine, from Week 2–4), `Recorder`, `changeguard/pytest_plugin.py`, `Decision` model | `report/*.json` (for the API), scenarios that expose engine bugs |
Until the engine exists you use `MockRecoverer` (§9) — you are never blocked.

## 1. Install (Windows 10)
Do everything in Developer 1's guide §1 (Python 3.12, Git, venv, `pip install -r requirements.txt`, `pip install -e .`) **plus Node.js**:
* **Node.js LTS (22.x)** from https://nodejs.org — check `node --version` and `npm --version`.
* Frontend packages are pinned in `frontend/package.json` (React 18.3.1, Vite 5.4.11).
Check everything: `python -m pytest tests -q` and `cd frontend; npm install; npm run build`.

## 2. Concepts
* **Scenario:** a recipe: what a *scripted agent* does (read, edit, run tests) and what an *external developer* does while it is away, plus optional "pending agent writes" after resume.
* **Scripted agent:** no AI. A list of steps executed through the `Recorder` — makes experiments repeatable.
* **Truth (`truth.json`):** facts about the scenario produced by the generator, **never visible to approaches**.
* **Oracle:** fixed rules that turn truth into the *expected decision* and expected reason codes.
* **Mutation catalogue:** a fixed list of edits to the toy repo, each declaring what it really changes and which tests it semantically affects.
* **Baselines:** A = git only; B = git + hash checks + pytest-testmon; C = ChangeGuard.
* **Checkpoint commit:** a git commit made at the moment of interruption so git-based baselines have something to diff against.

---
## 3. Step 1 (Week 1) — the toy repo
A tiny shop library with 10 modules and 13 tests. It deliberately includes: a shared fixture (`conftest.py`), an import-time constant (`constants.py`, a *global* dependency), a JSON data file (`loyalty.json`, invisible to coverage), and a docs file (irrelevant changes).
**`experiments/toy_repo/shop/constants.py`**

```python
MAX_ITEMS = 5
CURRENCY = "USD"
```
**`experiments/toy_repo/shop/config.py`**

```python
def tax_rate():
    return 0.10
```
**`experiments/toy_repo/shop/pricing.py`**

```python
from shop import config


def base_price(item):
    return item["price_cents"]


def discount(item):
    if item.get("category") == "book":
        return 100
    return 0


def price(item):
    net = base_price(item) - discount(item)
    return net + int(net * config.tax_rate())
```
**`experiments/toy_repo/shop/cart.py`**

```python
from shop import constants
from shop.pricing import price


def add_item(cart, item):
    if len(cart) >= constants.MAX_ITEMS:
        raise ValueError("cart is full")
    cart.append(item)
    return cart


def total(cart):
    return sum(price(i) for i in cart)


def count(cart):
    return len(cart)
```
**`experiments/toy_repo/shop/auth.py`**

```python
USERS = {"bob": "secret", "alice": "hunter2"}
ADMINS = {"alice"}


def login(user, password):
    return USERS.get(user) == password


def is_admin(user):
    return user in ADMINS
```
**`experiments/toy_repo/shop/utils.py`**

```python
def format_money(cents):
    return "${:d}.{:02d}".format(cents // 100, cents % 100)
```
**`experiments/toy_repo/shop/payment.py`**

```python
from shop.utils import format_money


def validate_card(number):
    digits = [int(c) for c in number if c.isdigit()]
    return len(digits) == 16


def charge(amount_cents, card):
    if not validate_card(card):
        return {"ok": False, "error": "bad card"}
    return {"ok": True, "receipt": "Charged " + format_money(amount_cents)}
```
**`experiments/toy_repo/shop/inventory.py`**

```python
STOCK = {"A1": 3, "B2": 0}


def in_stock(sku):
    return STOCK.get(sku, 0) > 0
```
**`experiments/toy_repo/shop/loyalty.py`**

```python
import json
from pathlib import Path


def points_multiplier(tier):
    data = json.loads((Path(__file__).parent / "loyalty.json").read_text(encoding="utf-8"))
    return data.get(tier, 1)
```
**`experiments/toy_repo/shop/loyalty.json`**

```json
{"gold": 3, "silver": 2}
```
**`experiments/toy_repo/tests/conftest.py`**

```python
import pytest


@pytest.fixture
def book():
    return {"sku": "A1", "price_cents": 1000, "category": "book"}


@pytest.fixture
def pen():
    return {"sku": "B2", "price_cents": 200, "category": "office"}
```
**`experiments/toy_repo/tests/test_cart.py`**

```python
import pytest
from shop.cart import add_item, count, total


def test_total(book, pen):
    assert total([book, pen]) == 990 + 220


def test_count(book):
    assert count(add_item([], book)) == 1


def test_cart_limit(pen):
    cart = []
    for _ in range(5):
        add_item(cart, pen)
    with pytest.raises(ValueError):
        add_item(cart, pen)
```
**`experiments/toy_repo/tests/test_pricing.py`**

```python
from shop.pricing import base_price, discount, price


def test_base_price(pen):
    assert base_price(pen) == 200


def test_book_discount(book):
    assert discount(book) == 100


def test_price_includes_tax(book):
    assert price(book) == 990
```
Also: `shop/__init__.py` (a docstring only), `tests/test_auth.py`, `test_payment.py`, `test_utils.py`, `test_inventory.py`, `test_loyalty.py` (one or two asserts each, same style), `README.md`, `docs/notes.md` ("Notes for developers.").
Check:
```powershell
cd experiments\toy_repo ; python -m pytest -v ; cd ..\..
```
```text
============================= test session starts ==============================
collected 13 items

tests/test_auth.py ..
tests/test_cart.py ...
tests/test_inventory.py .
tests/test_loyalty.py .
tests/test_payment.py ..
tests/test_pricing.py ...
tests/test_utils.py .

============================== 13 passed in 0.03s ==============================
```
*Note:* the toy repo must not import anything from `changeguard`.

## 4. Step 2 (Week 1) — models and helpers
`experiments/models.py` defines `Scenario`, `Truth`, `ApproachResult`, `Outcome`, `ScenarioSummary`, `ScenarioDetail`, `ExperimentSummary` (part of contract v1: changes need D1's agreement because the API serves them).
**`experiments/models.py`**

```python
"""Experiment-side data models (owned by Developer 2, part of contract v1).

Scenario        the recipe for one interrupted run (agent steps + external steps + resume writes)
Truth           ground truth generated per scenario (truth.json) - NEVER shown to an approach
ApproachResult  what one approach decided + what it cost, for one scenario
Outcome         ApproachResult compared with Truth (computed by metrics.py)
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from changeguard.models import Decision, TimelineEvent


class AgentStep(BaseModel):
    op: Literal["read", "write", "silent_write", "run_tests", "untracked"]
    path: Optional[str] = None
    symbols: list[str] = Field(default_factory=list)      # read: symbols relied on ([] = whole file)
    old: Optional[str] = None                              # write: text to replace ...
    new: Optional[str] = None                              # ... with this
    touches: list[str] = Field(default_factory=list)      # write: declared "file::symbol" (truth only)
    tests: Optional[list[str]] = None                      # run_tests: None = whole suite
    verifies: list[str] = Field(default_factory=list)     # run_tests: declared files it exercises ("*" = all)
    note: str = ""


class ExternalStep(BaseModel):
    op: Literal["replace", "write", "delete", "restore"]
    path: str
    old: Optional[str] = None
    new: Optional[str] = None
    content: Optional[str] = None                          # write: full content (new file)
    mutation: str = ""                                     # catalogue name
    changed: list[str] = Field(default_factory=list)      # declared "file::symbol" actually changed
    affects: list[str] = Field(default_factory=list)      # declared dependents semantically affected
    format_only: bool = False


class ResumeWrite(BaseModel):
    path: str                                              # the agent's pending edit, based on its OLD view


class Scenario(BaseModel):
    scenario_id: str
    family: str
    variant: str
    description: str
    late_start: bool = False
    agent_steps: list[AgentStep] = Field(default_factory=list)
    external_steps: list[ExternalStep] = Field(default_factory=list)
    resume_writes: list[ResumeWrite] = Field(default_factory=list)


class TruthChange(BaseModel):
    file: str
    kind: Literal["added", "modified", "deleted"]
    actor: Literal["agent", "external", "unknown"]
    format_only: bool = False


class Truth(BaseModel):
    scenario_id: str
    family: str
    variant: str
    late_start: bool
    unobserved_agent_activity: bool
    interruption_changes: list[TruthChange]
    agent_edited_files: list[str]
    overlap_files: list[str]
    disjoint_external_on_agent_files: list[str] = Field(default_factory=list)
    semantic_external_files: list[str] = Field(default_factory=list)
    mass_change: bool = False
    reverted_files: list[str]
    reread_needed_files: list[str]
    untested_edit_files: list[str]
    recorded_tests: list[str]
    stale_tests: list[str]
    all_observations: list[str]
    stale_observations: list[str]
    resume_write_files: list[str]
    expected_decision: str
    expected_reason_codes: list[str]
    full_suite_seconds: float
    full_suite_count: int
    flaky: bool = False


class ApproachResult(BaseModel):
    scenario_id: str
    approach: str
    decision: Decision
    decide_seconds: float
    rerun_count: int
    rerun_seconds: float
    record_test_seconds: float = 0.0      # time spent in recorder test runs (coverage on) while building the run
    record_test_runs: int = 0
    deterministic: bool = True


class Outcome(BaseModel):
    approach: str
    decision: str
    expected_decision: str
    correct: bool
    wrong_continue: bool
    under_cautious: bool
    over_cautious: bool
    missed_stale_tests: list[str]
    stale_tests_total: int
    tests_rerun: int
    rerun_seconds: float
    decide_seconds: float
    overwritten_files: list[str]
    attribution_correct: int
    attribution_total: int
    obs_tp: int
    obs_fp: int
    obs_fn: int
    explanation_ok: Optional[bool] = None
    explanation_failures: list[str] = Field(default_factory=list)
    deterministic: bool = True
    reason_codes: list[str] = Field(default_factory=list)
    summary: str = ""


class ScenarioSummary(BaseModel):
    scenario_id: str
    family: str
    variant: str
    description: str
    expected_decision: str
    decisions: dict[str, str]          # approach -> decision


class ScenarioDetail(BaseModel):
    scenario_id: str
    family: str
    variant: str
    description: str
    timeline: list[TimelineEvent]
    truth: Truth
    outcomes: dict[str, Outcome]
    decisions: dict[str, Decision]


class ApproachSummary(BaseModel):
    approach: str
    scenarios: int
    correct: int
    wrong_continue: int
    wrong_continue_denominator: int     # scenarios where the oracle does NOT expect CONTINUE
    under_cautious: int
    over_cautious: int
    over_cautious_denominator: int      # scenarios where the oracle expects less than ESCALATE
    missed_stale_tests: int
    stale_tests_total: int
    test_recall: Optional[float]
    tests_rerun_total: int
    tests_full_suite_total: int
    rerun_seconds_total: float
    full_suite_seconds_total: float
    overwrites: int
    overwrite_denominator: int
    attribution_correct: int
    attribution_total: int
    obs_precision: Optional[float]
    obs_recall: Optional[float]
    obs_tp: int
    obs_fp: int
    obs_fn: int
    explanation_ok: Optional[int]
    explanation_total: Optional[int]
    decide_seconds_median: float
    nondeterministic: int


class FamilyRow(BaseModel):
    family: str
    scenarios: int
    per_approach: dict[str, dict[str, int]]    # approach -> {correct, wrong_continue}


class ExperimentSummary(BaseModel):
    schema_version: str = "1.0"
    scenario_count: int
    repeats: int
    approaches: list[ApproachSummary]
    families: list[FamilyRow]
    recording_overhead: dict[str, float] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
```

`experiments/suite.py` — run pytest, call git, drive testmon, delete folders safely on Windows. It does **not** import the engine.
**`experiments/suite.py`**

```python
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
```
Why `rmtree_force`: on Windows git object files are read-only and plain `shutil.rmtree` raises `PermissionError`.
Why `PYTHONDONTWRITEBYTECODE=1`: scripted edits can happen within the same second as a previous run; stale `.pyc` files would then hide the change.

## 5. Step 3 (Week 1–2) — mutation catalogue, families, replay
**Catalogue** (each external edit with declared effects — this is your ground-truth source):
**`experiments/generator/catalogue.py`**

```python
"""Mutation catalogue: a fixed list of edits to the toy repo, each with DECLARED semantics.

This is the "predefined mutation catalogue" used for ground truth. Every entry says
  - which exact text to replace,
  - which symbols really change (file::symbol),
  - which tests are semantically affected (declared by hand, then sanity-checked in tests),
  - whether the edit is format-only (no semantic change).
Truth therefore measures consistency with these declared semantics, not real-world truth.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Mutation(BaseModel):
    name: str
    path: str
    old: Optional[str] = None
    new: Optional[str] = None
    content: Optional[str] = None          # new-file content
    op: str = "replace"                    # replace | write | delete
    changed: list[str] = Field(default_factory=list)
    affects: list[str] = Field(default_factory=list)   # test node ids (declared)
    format_only: bool = False


T = "tests/"
CART = [T + "test_cart.py::test_total"]
PRICING_ALL = [T + "test_pricing.py::test_price_includes_tax", T + "test_cart.py::test_total"]

MUTATIONS: dict[str, Mutation] = {m.name: m for m in [
    Mutation(name="tax_rate", path="shop/config.py", old="return 0.10", new="return 0.12",
             changed=["shop/config.py::tax_rate"], affects=PRICING_ALL),
    Mutation(name="discount_value", path="shop/pricing.py", old="return 100", new="return 150",
             changed=["shop/pricing.py::discount"],
             affects=[T + "test_pricing.py::test_book_discount", T + "test_pricing.py::test_price_includes_tax",
                      T + "test_cart.py::test_total"]),
    Mutation(name="base_price_body", path="shop/pricing.py", old='return item["price_cents"]',
             new='return item["price_cents"] + 1', changed=["shop/pricing.py::base_price"],
             affects=[T + "test_pricing.py::test_base_price", T + "test_pricing.py::test_price_includes_tax",
                      T + "test_cart.py::test_total"]),
    Mutation(name="pricing_comment", path="shop/pricing.py", old="def base_price(item):",
             new="# the price before discounts\ndef base_price(item):", format_only=True),
    Mutation(name="pricing_blank_lines", path="shop/pricing.py", old="\n\ndef discount(item):",
             new="\n\n\n\ndef discount(item):", format_only=True),
    Mutation(name="auth_admins", path="shop/auth.py", old='ADMINS = {"alice"}', new='ADMINS = {"alice", "bob"}',
             changed=["shop/auth.py::ADMINS"], affects=[T + "test_auth.py::test_admin"]),
    Mutation(name="auth_password", path="shop/auth.py", old='"bob": "secret"', new='"bob": "s3cret"',
             changed=["shop/auth.py::USERS"], affects=[T + "test_auth.py::test_login"]),
    Mutation(name="utils_format", path="shop/utils.py", old='"${:d}.{:02d}"', new='"${:d},{:02d}"',
             changed=["shop/utils.py::format_money"],
             affects=[T + "test_utils.py::test_format_money", T + "test_payment.py::test_charge_receipt"]),
    Mutation(name="inventory_stock", path="shop/inventory.py", old='"A1": 3', new='"A1": 0',
             changed=["shop/inventory.py::STOCK"], affects=[T + "test_inventory.py::test_in_stock"]),
    Mutation(name="payment_card_len", path="shop/payment.py", old="== 16", new="== 15",
             changed=["shop/payment.py::validate_card"],
             affects=[T + "test_payment.py::test_validate_card", T + "test_payment.py::test_charge_receipt"]),
    # global-dependency mutation: constants are only used at import time
    Mutation(name="constants_max_items", path="shop/constants.py", old="MAX_ITEMS = 5", new="MAX_ITEMS = 3",
             changed=["shop/constants.py::MAX_ITEMS"], affects=[T + "test_cart.py::test_cart_limit"]),
    # fixture change: tests use fixtures from conftest
    Mutation(name="conftest_pen_price", path="tests/conftest.py", old='"price_cents": 200', new='"price_cents": 250',
             changed=["tests/conftest.py::pen"],
             affects=[T + "test_pricing.py::test_base_price", T + "test_cart.py::test_total",
                      T + "test_cart.py::test_cart_limit"]),
    # blind spot: coverage.py cannot see a non-Python data file
    Mutation(name="loyalty_json", path="shop/loyalty.json", old='"gold": 3', new='"gold": 4',
             changed=["shop/loyalty.json::<file>"], affects=[T + "test_loyalty.py::test_gold_multiplier"]),
    Mutation(name="notes_edit", path="docs/notes.md", old="Notes for developers.", new="Notes for developers. Updated."),
    Mutation(name="new_file", path="shop/shipping.py", op="write",
             content="def shipping_cents(weight):\n    return 500 + 10 * weight\n"),
    Mutation(name="delete_inventory", path="shop/inventory.py", op="delete",
             changed=["shop/inventory.py::<file>"], affects=[T + "test_inventory.py::test_in_stock"]),
]}


def get(name: str) -> Mutation:
    return MUTATIONS[name]
```
**Families** (the 10 scenario families, 41 scenarios, deterministic):
**`experiments/generator/families.py`**

```python
"""Scenario families 1-10. Deterministic: no randomness, so `generate` always writes the same scenarios.

A scenario = what the scripted agent does + what an "external developer" does while it is away.
Each external step comes from the mutation catalogue, so its true effect is declared in one place.
"""
from __future__ import annotations

from experiments.generator.catalogue import get
from experiments.models import AgentStep, ExternalStep, ResumeWrite, Scenario

# agent edits (path, old, new, touched symbols)
EDITS = {
    "cart_count": ("shop/cart.py", "    return len(cart)\n", "    return len(list(cart))\n", ["shop/cart.py::count"]),
    "cart_add": ("shop/cart.py", 'raise ValueError("cart is full")', 'raise ValueError("cart is full!")',
                 ["shop/cart.py::add_item"]),
    "utils_fmt": ("shop/utils.py", "cents // 100", "(cents // 100)", ["shop/utils.py::format_money"]),
    "auth_admin_fn": ("shop/auth.py", "return user in ADMINS", "return user in ADMINS or False",
                      ["shop/auth.py::is_admin"]),
    "pricing_discount": ("shop/pricing.py", 'if item.get("category") == "book":',
                         'if item.get("category") in ("book", "dvd"):', ["shop/pricing.py::discount"]),
}

# which test files exercise which source file (used for the "was this edit tested" truth)
TESTS_FOR = {
    "shop/cart.py": ["tests/test_cart.py"],
    "shop/pricing.py": ["tests/test_pricing.py", "tests/test_cart.py"],
    "shop/utils.py": ["tests/test_utils.py", "tests/test_payment.py"],
    "shop/auth.py": ["tests/test_auth.py"],
}


def R(path, symbols=None):
    return AgentStep(op="read", path=path, symbols=symbols or [])


def W(key):
    path, old, new, touches = EDITS[key]
    return AgentStep(op="write", path=path, old=old, new=new, touches=touches)


def T(tests=None):
    return AgentStep(op="run_tests", tests=tests)


def X(name, **kw):
    m = get(name)
    if m.op == "delete":
        return ExternalStep(op="delete", path=m.path, mutation=m.name, changed=m.changed, affects=m.affects)
    if m.op == "write":
        return ExternalStep(op="write", path=m.path, content=m.content, mutation=m.name,
                            changed=m.changed, affects=m.affects)
    return ExternalStep(op="replace", path=m.path, old=m.old, new=m.new, mutation=m.name,
                        changed=m.changed, affects=m.affects, format_only=m.format_only)


def _sc(fam, variant, desc, agent, external, **kw):
    return Scenario(scenario_id=f"{fam}_{variant}", family=fam, variant=variant, description=desc,
                    agent_steps=agent, external_steps=external, **kw)


def build_scenarios() -> list[Scenario]:
    s: list[Scenario] = []
    base = lambda *reads: [*reads, W("cart_count"), T()]          # standard agent: read, edit cart, full tests

    # 1 read_changed
    f = "01_read_changed"
    s += [
        _sc(f, "tax_rate", "Agent read config.py and pricing.price; developer changes the tax rate.",
            base(R("shop/config.py"), R("shop/pricing.py", ["price"])), [X("tax_rate")]),
        _sc(f, "discount_other_symbol", "Agent relied on pricing.price only; developer changes pricing.discount.",
            base(R("shop/pricing.py", ["price"])), [X("discount_value")]),
        _sc(f, "base_price_body", "Agent relied on pricing.base_price; developer changes its body.",
            base(R("shop/pricing.py", ["base_price"])), [X("base_price_body")]),
        _sc(f, "comment_only", "Agent read pricing.py; developer only adds a comment.",
            base(R("shop/pricing.py")), [X("pricing_comment")]),
        _sc(f, "format_money", "Agent relied on utils.format_money; developer changes it.",
            base(R("shop/utils.py", ["format_money"])), [X("utils_format")]),
        _sc(f, "auth_admins", "Agent read auth.py whole; developer changes ADMINS.",
            base(R("shop/auth.py")), [X("auth_admins")]),
        _sc(f, "constants_whole", "Agent read constants.py; developer lowers MAX_ITEMS.",
            base(R("shop/constants.py")), [X("constants_max_items")]),
        _sc(f, "inventory_other_symbol", "Agent relied on inventory.in_stock; developer changes STOCK.",
            base(R("shop/inventory.py", ["in_stock"])), [X("inventory_stock")]),
    ]
    # 2 untested_edit
    f = "02_untested_edit"
    s += [
        _sc(f, "edit_after_tests", "Agent ran tests, then edited utils.py and never re-ran them. No outside change.",
            [R("shop/utils.py"), T(), W("utils_fmt")], []),
        _sc(f, "partial_tests_notes", "Agent edited auth.py but only ran the cart tests; developer edits notes.",
            [R("shop/auth.py"), W("auth_admin_fn"), T(["tests/test_cart.py"])], [X("notes_edit")]),
        _sc(f, "untested_plus_dep", "Agent edited utils.py without re-testing; developer changes the tax rate.",
            [T(), W("utils_fmt")], [X("tax_rate")]),
    ]
    # 3 test_dep_changed (agent read nothing relevant)
    f = "03_test_dep_changed"
    for name, desc in [
        ("tax_rate", "Developer changes config.tax_rate used by pricing tests."),
        ("constants_max_items", "Developer changes MAX_ITEMS (an import-time global dependency)."),
        ("conftest_pen_price", "Developer changes a shared fixture in conftest.py."),
        ("loyalty_json", "Developer changes loyalty.json (a data file coverage.py cannot see)."),
        ("payment_card_len", "Developer changes payment.validate_card."),
        ("inventory_stock", "Developer changes inventory.STOCK."),
        ("discount_value", "Developer changes pricing.discount."),
        ("base_price_body", "Developer changes pricing.base_price."),
    ]:
        s.append(_sc(f, name, desc, [R("shop/cart.py"), W("cart_count"), T()], [X(name)]))
    # 4 overlap
    f = "04_overlap"
    s += [
        _sc(f, "same_symbol", "Agent and developer both change pricing.discount.",
            [R("shop/pricing.py"), W("pricing_discount"), T()], [X("discount_value")],
            resume_writes=[ResumeWrite(path="shop/pricing.py")]),
        _sc(f, "same_file_disjoint", "Agent changes pricing.discount; developer changes pricing.base_price.",
            [R("shop/pricing.py"), W("pricing_discount"), T()], [X("base_price_body")],
            resume_writes=[ResumeWrite(path="shop/pricing.py")]),
        _sc(f, "auth_disjoint", "Agent changes auth.is_admin; developer changes auth.ADMINS.",
            [R("shop/auth.py"), W("auth_admin_fn"), T()], [X("auth_admins")],
            resume_writes=[ResumeWrite(path="shop/auth.py")]),
        _sc(f, "other_file", "Agent edits cart.py; developer changes config.py (no overlap).",
            [W("cart_add"), T()], [X("tax_rate")]),
    ]
    # 5 revert_dup
    f = "05_revert_dup"
    s += [
        _sc(f, "revert", "Developer reverts the agent's edit to cart.py.",
            [R("shop/cart.py"), W("cart_count"), T()],
            [ExternalStep(op="restore", path="shop/cart.py", mutation="revert_agent_edit",
                          changed=["shop/cart.py::count"])]),
        _sc(f, "revert_utils", "Developer reverts the agent's edit to utils.py.",
            [W("utils_fmt"), T()],
            [ExternalStep(op="restore", path="shop/utils.py", mutation="revert_agent_edit",
                          changed=["shop/utils.py::format_money"])]),
        _sc(f, "duplicate", "Developer makes the identical edit; the file ends up byte-identical (no change).",
            [R("shop/cart.py"), W("cart_count"), T()],
            [ExternalStep(op="replace", path="shop/cart.py", old="return len(list(cart))",
                          new="return len(list(cart))", mutation="duplicate_agent_edit")]),
    ]
    # 6 unobserved
    f = "06_unobserved"
    s += [
        _sc(f, "flagged", "Agent edited pricing.py outside the recorder and flagged it (mark_untracked).",
            [R("shop/cart.py"), AgentStep(op="silent_write", path=EDITS["pricing_discount"][0],
                                          old=EDITS["pricing_discount"][1], new=EDITS["pricing_discount"][2],
                                          touches=EDITS["pricing_discount"][3]),
             AgentStep(op="untracked", path="shop/pricing.py"), T()], []),
        _sc(f, "silent", "Agent edited pricing.py outside the recorder and told nobody (looks external).",
            [R("shop/cart.py"), AgentStep(op="silent_write", path=EDITS["pricing_discount"][0],
                                          old=EDITS["pricing_discount"][1], new=EDITS["pricing_discount"][2],
                                          touches=EDITS["pricing_discount"][3]), T()], []),
    ]
    # 7 irrelevant
    f = "07_irrelevant"
    s += [
        _sc(f, "notes", "Developer edits docs/notes.md.", base(R("shop/cart.py")), [X("notes_edit")]),
        _sc(f, "unrelated_partial", "Agent only ran cart tests; developer changes auth.py.",
            [R("shop/cart.py"), W("cart_count"), T(["tests/test_cart.py"])], [X("auth_password")]),
        _sc(f, "format_blank_lines", "Developer only adds blank lines to pricing.py.",
            base(R("shop/cart.py")), [X("pricing_blank_lines")]),
        _sc(f, "no_change", "Nothing changes while the agent is away (control).", base(R("shop/cart.py")), []),
        _sc(f, "unrelated_inventory", "Agent only ran cart tests; developer changes inventory.py.",
            [R("shop/cart.py"), W("cart_count"), T(["tests/test_cart.py"])], [X("inventory_stock")]),
    ]
    # 8 new_deleted
    f = "08_new_deleted"
    s += [
        _sc(f, "new_file", "Developer adds shop/shipping.py (nothing imports it).", base(R("shop/cart.py")),
            [X("new_file")]),
        _sc(f, "deleted_tested", "Developer deletes inventory.py; its test was recorded.",
            base(R("shop/cart.py")), [X("delete_inventory")]),
        _sc(f, "deleted_unrelated", "Developer deletes inventory.py; agent only ran cart tests.",
            [R("shop/cart.py"), W("cart_count"), T(["tests/test_cart.py"])], [X("delete_inventory")]),
    ]
    # 9 multi
    f = "09_multi"
    six = ["tax_rate", "auth_admins", "utils_format", "inventory_stock", "payment_card_len", "loyalty_json"]
    s += [
        _sc(f, "six_changes", "Six files change (above the mass-change threshold).", base(R("shop/cart.py")),
            [X(n) for n in six]),
        _sc(f, "two_changes", "Two unrelated files change.", base(R("shop/cart.py")),
            [X("tax_rate"), X("auth_admins")]),
        _sc(f, "five_changes", "Five files change (exactly at the threshold, not above).",
            base(R("shop/cart.py")), [X(n) for n in six[:5]]),
    ]
    # 10 incomplete_ledger
    f = "10_incomplete_ledger"
    pre = AgentStep(op="silent_write", path=EDITS["utils_fmt"][0], old=EDITS["utils_fmt"][1],
                    new=EDITS["utils_fmt"][2], touches=EDITS["utils_fmt"][3], note="done before recording began")
    s += [
        _sc(f, "late_start_change", "Recording started late; developer changes the tax rate.",
            [pre, R("shop/cart.py"), W("cart_count"), T()], [X("tax_rate")], late_start=True),
        _sc(f, "late_start_notes", "Recording started late; developer only edits notes.",
            [pre, R("shop/cart.py"), W("cart_count"), T()], [X("notes_edit")], late_start=True),
    ]
    return s
```
**Replay** (the same code applies steps to a repo for truth and for every approach, so everyone sees identical files):
**`experiments/generator/play.py`**

```python
"""Replays a Scenario on disk: the scripted agent, then the external developer.

The same code builds the repo for every approach and for the truth run, so everyone sees identical files.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from experiments.models import AgentStep, ExternalStep, Scenario


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def replace_in(repo: Path, rel: str, old: str, new: str) -> None:
    text = read_text(repo / rel)
    if old not in text:
        raise ValueError(f"scenario bug: {old!r} not found in {rel}")
    write_text(repo / rel, text.replace(old, new, 1))


def split_prefix(sc: Scenario) -> tuple[list[AgentStep], list[AgentStep]]:
    """For late_start scenarios the leading silent writes happen BEFORE recording starts."""
    if not sc.late_start:
        return [], sc.agent_steps
    i = 0
    while i < len(sc.agent_steps) and sc.agent_steps[i].op == "silent_write":
        i += 1
    return sc.agent_steps[:i], sc.agent_steps[i:]


def apply_agent_step(repo: Path, step: AgentStep, rec) -> None:
    """`rec` is a Recorder, or None to just change files (truth run)."""
    if step.op == "read":
        if rec:
            rec.read_file(step.path, step.symbols)
    elif step.op == "write":
        text = read_text(repo / step.path)
        if step.old not in text:
            raise ValueError(f"scenario bug: {step.old!r} not in {step.path}")
        new_text = text.replace(step.old, step.new, 1)
        if rec:
            rec.write_file(step.path, new_text)
        else:
            write_text(repo / step.path, new_text)
    elif step.op == "silent_write":
        replace_in(repo, step.path, step.old, step.new)          # never goes through the recorder
    elif step.op == "run_tests":
        if rec:
            rec.run_tests(step.tests)
    elif step.op == "untracked":
        if rec:
            rec.mark_untracked(step.note or f"unrecorded change near {step.path}")


def apply_external_step(repo: Path, step: ExternalStep, base_repo: Path) -> None:
    target = repo / step.path
    if step.op == "replace":
        replace_in(repo, step.path, step.old, step.new)
    elif step.op == "write":
        write_text(target, step.content or "")
    elif step.op == "delete":
        target.unlink()
    elif step.op == "restore":                       # put the file back to its BASE content
        write_text(target, read_text(base_repo / step.path))
```
Design rule: scenarios that are *irrelevant for attribution* (family 7, partial test runs) are included on purpose so the experiment is not built only from cases that favour ChangeGuard.

## 6. Step 4 (Week 2) — ground truth and the oracle
`truth.py` replays a scenario three ways (BASE, EXPECTED = recorded steps only, FINAL = + silent writes + external edits), compares file contents, runs the full suite at the start and the end **twice** (flakiness check), and computes stale tests = (tests the agent recorded) ∩ (tests declared affected by the semantic external edits). Observations are stale when the changed symbols intersect the symbols the agent relied on.
**`experiments/generator/truth.py`**

```python
"""Builds truth.json for a scenario. Approaches never import or read this module's output."""
from __future__ import annotations

import tempfile
from pathlib import Path

from experiments import oracle
from experiments.generator.families import TESTS_FOR
from experiments.generator.play import apply_agent_step, apply_external_step, read_text, split_prefix
from experiments.models import Scenario, Truth, TruthChange
from experiments.suite import TOY_REPO, copy_repo, rmtree_force, run_suite

IGNORE = {".git", "__pycache__", ".changeguard", ".pytest_cache", ".coverage", ".testmondata"}

# declared semantic effect of the silent (unrecorded) agent edits used by the scenarios
SILENT_AFFECTS = {
    "shop/pricing.py::discount": ["tests/test_pricing.py::test_book_discount",
                                  "tests/test_pricing.py::test_price_includes_tax", "tests/test_cart.py::test_total"],
    "shop/utils.py::format_money": ["tests/test_utils.py::test_format_money",
                                    "tests/test_payment.py::test_charge_receipt"],
}


def tree(repo: Path) -> dict[str, str]:
    out = {}
    for p in repo.rglob("*"):
        rel = p.relative_to(repo)
        if p.is_file() and not (set(rel.parts) & IGNORE) and p.suffix != ".pyc":
            out[rel.as_posix()] = read_text(p)
    return out


def covered(step_tests, src_file: str, all_ids: list[str]) -> bool:
    if step_tests is None:
        return True
    return any(t.startswith(f) for t in step_tests for f in TESTS_FOR.get(src_file, []))


def build_truth(sc: Scenario) -> Truth:
    tmp = Path(tempfile.mkdtemp(prefix="cg-truth-"))
    try:
        base, expected, final = tmp / "base", tmp / "expected", tmp / "final"
        copy_repo(TOY_REPO, base)
        base_out1, _ = run_suite(base)
        base_out2, _ = run_suite(base)
        all_ids = sorted(base_out1)
        prefix, rest = split_prefix(sc)
        copy_repo(base, expected)
        for st in prefix:
            apply_agent_step(expected, st, None)
        # EXPECTED = what the ledger believes: recorded steps only (silent writes are not recorded)
        run_base = tmp / "start"
        copy_repo(expected, run_base)
        for st in rest:
            if st.op in ("write",):
                apply_agent_step(expected, st, None)
        copy_repo(expected, final)
        silent = [st for st in rest if st.op == "silent_write"]
        for st in silent:
            apply_agent_step(final, st, None)
        for ex in sc.external_steps:
            apply_external_step(final, ex, run_base)
        t_exp, t_fin = tree(expected), tree(final)
        silent_files = {st.path for st in silent}
        changes = []
        for f in sorted(set(t_exp) | set(t_fin)):
            if t_exp.get(f) == t_fin.get(f):
                continue
            kind = "added" if f not in t_exp else "deleted" if f not in t_fin else "modified"
            ext = [e for e in sc.external_steps if e.path == f]
            fmt = bool(ext) and all(e.format_only for e in ext) and f not in silent_files
            changes.append(TruthChange(file=f, kind=kind, actor="agent" if f in silent_files and not ext else "external",
                                       format_only=fmt))
        final_out1, dur = run_suite(final)
        final_out2, _ = run_suite(final)
        flaky = base_out1 != base_out2 or final_out1 != final_out2
        # facts about the agent
        writes = [(i, s) for i, s in enumerate(rest) if s.op == "write"]
        agent_edited = sorted({s.path for _, s in writes})
        touches = {s.path: set(s.touches) for _, s in writes}
        reads = [s for s in rest if s.op == "read"]
        recorded: set[str] = set()
        for s in rest:
            if s.op == "run_tests":
                recorded |= set(all_ids) if s.tests is None else {i for i in all_ids if any(i.startswith(t) for t in s.tests)}
        untested = []
        for i, s in writes:
            if not any(r.op == "run_tests" and j > i and covered(r.tests, s.path, all_ids)
                       for j, r in enumerate(rest)):
                untested.append(s.path)
        sem = [e for e in sc.external_steps if not e.format_only and e.op != "restore" and
               (e.changed or e.op == "delete")]
        sem_files = sorted({e.path for e in sem} | {s.path for s in silent})
        ext_changed = {c for e in sem for c in e.changed}
        affects = {t for e in sem for t in e.affects}
        for s in silent:
            for tch in s.touches:
                affects.update(SILENT_AFFECTS.get(tch, []))
        stale_tests = sorted(recorded & affects)
        stale_obs = []
        for r in reads:
            fs = {c for c in ext_changed if c.startswith(r.path + "::")}
            if r.symbols:
                rel = {f"{r.path}::{s}" for s in r.symbols} | {r.path + "::<file>"}
                hit = bool(fs & rel)
            else:
                hit = bool(fs)
            if hit and r.path not in stale_obs:
                stale_obs.append(r.path)
        overlap, disjoint, reverted = [], [], []
        for e in sc.external_steps:
            if e.path in agent_edited:
                if e.op == "restore":
                    reverted.append(e.path)
                elif e.changed and not e.format_only:
                    (overlap if set(e.changed) & touches[e.path] else disjoint).append(e.path)
        truth = Truth(
            scenario_id=sc.scenario_id, family=sc.family, variant=sc.variant, late_start=sc.late_start,
            unobserved_agent_activity=sc.late_start or any(s.op == "untracked" for s in rest) or bool(silent),
            interruption_changes=changes, agent_edited_files=agent_edited, overlap_files=sorted(set(overlap)),
            disjoint_external_on_agent_files=sorted(set(disjoint)), semantic_external_files=sem_files,
            mass_change=len(changes) > 5, reverted_files=sorted(set(reverted)),
            reread_needed_files=sorted(stale_obs), untested_edit_files=sorted(set(untested)),
            recorded_tests=sorted(recorded), stale_tests=stale_tests,
            all_observations=sorted({r.path for r in reads}), stale_observations=sorted(stale_obs),
            resume_write_files=[w.path for w in sc.resume_writes], expected_decision="", expected_reason_codes=[],
            full_suite_seconds=round(dur, 3), full_suite_count=len(final_out1), flaky=flaky)
        truth.expected_decision = oracle.expected_decision(truth)
        truth.expected_reason_codes = sorted({c for g in oracle.required_codes(truth) for c in g})
        return truth
    finally:
        rmtree_force(tmp)
```
**`experiments/oracle.py`**

```python
"""The fixed oracle: Truth facts -> expected decision and expected reason codes.

The oracle is a written-down rule set, identical for every approach. It encodes the project's
SAFETY SEMANTICS (what a careful human would want). It is not discovered real-world truth.
"""
from __future__ import annotations

from changeguard.constants import MASS_CHANGE_THRESHOLD
from experiments.models import Truth

INFORMATIONAL = {"FORMAT_ONLY", "NEW_OR_DELETED_FILE"}


def conditions(t: Truth) -> dict[str, bool]:
    """Which reason codes are TRUE for this scenario (from truth facts only)."""
    real = [c for c in t.interruption_changes if not c.format_only]
    return {
        "LEDGER_INCOMPLETE": t.unobserved_agent_activity and bool(real),
        "EDIT_OVERLAP": bool(t.overlap_files),
        "EDIT_REVERTED": bool(t.reverted_files),
        "MASS_CHANGE": len(t.interruption_changes) > MASS_CHANGE_THRESHOLD,
        "OBS_CHANGED": bool(t.stale_observations),          # OBS_SYMBOL_CHANGED (R2) or OBS_FILE_CHANGED (R1)
        "TEST_DEP_CHANGED": bool(t.stale_tests),
        "AGENT_EDIT_UNTESTED": bool(t.untested_edit_files),
        "DISJOINT_EDIT": bool(t.disjoint_external_on_agent_files),
    }


def expected_decision(t: Truth) -> str:
    c = conditions(t)
    if c["LEDGER_INCOMPLETE"] or c["EDIT_OVERLAP"] or c["EDIT_REVERTED"] or c["MASS_CHANGE"]:
        return "ESCALATE"
    if c["OBS_CHANGED"] or c["TEST_DEP_CHANGED"] or c["AGENT_EDIT_UNTESTED"] or c["DISJOINT_EDIT"]:
        return "REVALIDATE"
    return "CONTINUE"


def required_codes(t: Truth) -> list[list[str]]:
    """A list of any-of groups; every group must be satisfied by the approach's reason codes."""
    c, groups = conditions(t), []
    for code in ("LEDGER_INCOMPLETE", "EDIT_OVERLAP", "EDIT_REVERTED", "MASS_CHANGE",
                 "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED"):
        if c[code]:
            groups.append([code])
    if c["OBS_CHANGED"]:
        groups.append(["OBS_SYMBOL_CHANGED", "OBS_FILE_CHANGED"])
    if expected_decision(t) == "CONTINUE":
        groups.append(["NO_RELEVANT_CHANGE"])
    return groups


def allowed_codes(t: Truth) -> set[str]:
    """Codes that may appear without being wrong: everything required + informational ones."""
    allowed = set(INFORMATIONAL)
    for g in required_codes(t):
        allowed.update(g)
    # a disjoint external edit to an agent-edited file may be reported as a stale test / observation
    allowed.update({"TEST_DEP_CHANGED", "OBS_FILE_CHANGED", "OBS_SYMBOL_CHANGED"} if
                   conditions(t)["DISJOINT_EDIT"] else set())
    return allowed


def explanation_failures(t: Truth, reason_codes: list[str]) -> list[str]:
    got, fails = set(reason_codes), []
    for g in required_codes(t):
        if not got.intersection(g):
            fails.append("missing " + "/".join(g))
    for code in sorted(got - allowed_codes(t)):
        fails.append("unsupported " + code)
    return fails
```
**`experiments/generator/build.py`**

```python
"""`changeguard experiments generate`: writes experiments/scenarios/<id>/{scenario.json,truth.json}."""
from __future__ import annotations

import json
from pathlib import Path

from experiments.generator.families import build_scenarios
from experiments.generator.truth import build_truth

SCENARIO_DIR = Path(__file__).resolve().parent.parent / "scenarios"


def generate(out_dir: Path = SCENARIO_DIR, only: str | None = None) -> list[str]:
    ids = []
    for sc in build_scenarios():
        if only and only not in sc.scenario_id:
            continue
        d = out_dir / sc.scenario_id
        d.mkdir(parents=True, exist_ok=True)
        (d / "scenario.json").write_text(sc.model_dump_json(indent=2), encoding="utf-8")
        (d / "truth.json").write_text(build_truth(sc).model_dump_json(indent=2), encoding="utf-8")
        ids.append(sc.scenario_id)
    return ids
```
Generate: `changeguard experiments generate` → `experiments/scenarios/<id>/{scenario.json,truth.json}`. Takes ≈ 1 minute on the reference machine for 41 scenarios (it runs real test suites).
**Checks:** `truth.json` has `"flaky": false` for all (a flaky scenario must be fixed or excluded); the oracle's expected decision matches your hand reasoning for the first scenario: read `config.py` + tax rate change → REVALIDATE with `TEST_DEP_CHANGED` and an observation reason.

## 7. Step 5 (Week 2–3) — baselines
**`experiments/baselines/git_baseline.py`**

```python
"""Baseline A: Git only. Knows nothing about the ledger.

  no diff against the checkpoint commit                    -> CONTINUE
  a changed file is also a file the agent changed (by git) -> ESCALATE
  otherwise                                                -> REVALIDATE with a FULL test run
"""
from __future__ import annotations

from changeguard.models import Decision, RecoveryInput, Reason
from experiments.suite import git_changed_between, git_status_changes


class GitBaseline:
    name = "git"

    def decide(self, inp: RecoveryInput) -> Decision:
        repo = inp.repo_path
        changed = git_status_changes(repo)            # working tree vs checkpoint commit (HEAD)
        if not changed:
            return Decision(approach=self.name, decision="CONTINUE", summary="git: no diff since the checkpoint")
        agent_files = git_changed_between(repo, inp.base_commit, inp.checkpoint_commit) if inp.base_commit else set()
        overlap = sorted(set(changed) & agent_files)
        if overlap:
            return Decision(approach=self.name, decision="ESCALATE", reread_files=[],
                            summary="git: changed files overlap files the agent changed: " + ", ".join(overlap))
        return Decision(approach=self.name, decision="REVALIDATE", rerun_all=True,
                        summary=f"git: {len(changed)} changed file(s); rerun the full suite")
```
**`experiments/baselines/composition.py`**

```python
"""Baseline B: composition of off-the-shelf pieces: git status + file-hash checks + pytest-testmon.

  no diff                                              -> CONTINUE
  hash of an agent-edited file differs from its record -> ESCALATE
  a previously read file's hash differs                -> REVALIDATE
  testmon selects tests the agent had run              -> REVALIDATE (rerun exactly those)
  otherwise                                            -> CONTINUE

It reads RAW ledger facts (what was read / written / tested) through the LedgerReader interface,
but has no attribution, no symbols, and no coverage contexts. Run it on a COPY of the repo:
`pytest --testmon --collect-only` updates .testmondata.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from changeguard.ledger.db import Ledger
from changeguard.models import Decision, RecoveryInput
from experiments.suite import git_status_changes, testmon_select


def file_hash(repo: str, rel: str):
    p = Path(repo) / rel
    if not p.is_file():
        return None
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class CompositionBaseline:
    name = "composition"

    def decide(self, inp: RecoveryInput) -> Decision:
        repo = inp.repo_path
        if not git_status_changes(repo):
            return Decision(approach=self.name, decision="CONTINUE", summary="composition: no diff")
        ledger = Ledger(inp.ledger_path)
        try:
            written = ledger.agent_written_files(inp.run_id)
            read = ledger.read_files(inp.run_id)
            tested = set(ledger.tested_ids(inp.run_id))
        finally:
            ledger.close()
        bad = sorted(p for p, h in written.items() if file_hash(repo, p) != h)
        if bad:
            return Decision(approach=self.name, decision="ESCALATE",
                            summary="composition: agent-edited file(s) no longer match the record: " + ", ".join(bad))
        reread = sorted(p for p, h in read.items() if p not in written and file_hash(repo, p) != h)
        selected = [t for t in testmon_select(repo) if t in tested]   # only tests the agent had actually run
        if reread or selected:
            return Decision(approach=self.name, decision="REVALIDATE", reread_files=reread, tests_to_rerun=selected,
                            summary=f"composition: {len(reread)} read file(s) changed, testmon selects {len(selected)} test(s)")
        return Decision(approach=self.name, decision="CONTINUE",
                        summary="composition: nothing the agent read or tested was affected")
```
**`experiments/baselines/__init__.py`**

```python
from experiments.baselines.composition import CompositionBaseline
from experiments.baselines.git_baseline import GitBaseline


def get_approach(name: str):
    from changeguard.engine import ChangeGuardRecoverer
    if name == "git":
        return GitBaseline()
    if name == "composition":
        return CompositionBaseline()
    if name == "changeguard":
        return ChangeGuardRecoverer(level="R2")
    if name == "changeguard-r1":
        return ChangeGuardRecoverer(level="R1")
    if name == "mock":
        from experiments.baselines.mock import MockRecoverer
        return MockRecoverer()
    raise ValueError(f"unknown approach {name!r}")


APPROACHES = ["git", "composition", "changeguard", "changeguard-r1"]
```
Two things found by experiment that the code handles: (1) `pytest --testmon --collect-only` **modifies** `.testmondata`, so baseline B is always executed on a fresh copy (the runner does that); (2) testmon selects tests it has never seen, so B's selection is **intersected with tests the agent actually ran** (via `LedgerReader`).
**The baselines never import the oracle or truth** — a test enforces this (fairness).

## 8. Step 6 (Week 2–3) — runner
For each scenario and approach: copy the toy repo → git BASE commit → scripted agent through the Recorder → CHECKPOINT commit → (composition only: build testmon DB) → external edits → `decide()` on **fresh copies** × repeats (median time, determinism check) → run the tests the decision asks for and time them. The runner never opens `truth.json`.
**`experiments/runner.py`**

```python
"""Runs approaches on scenarios. An approach only ever sees a RecoveryInput and the repo folder.

Per scenario:  copy toy repo -> git BASE commit -> scripted agent (through the Recorder) -> git CHECKPOINT commit
               -> (composition only: build the testmon database) -> external developer edits -> decide() x repeats
               -> time the test run the decision asks for.
truth.json is never read here.
"""
from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Optional

from changeguard.models import RecoveryInput
from changeguard.recorder import Recorder
from experiments.baselines import APPROACHES, get_approach
from experiments.generator.build import SCENARIO_DIR
from experiments.generator.play import apply_agent_step, apply_external_step, split_prefix
from experiments.models import ApproachResult, Scenario
from experiments.suite import (TOY_REPO, copy_repo, git, git_init_commit, rmtree_force, run_suite, testmon_run)

RESULTS_DIR = Path(__file__).resolve().parent / "results"
EXCLUDES = ".changeguard/\n.testmondata*\n.coverage*\n__pycache__/\n.pytest_cache/\n"


def load_scenario(sid: str, scen_dir: Path = SCENARIO_DIR) -> Scenario:
    return Scenario.model_validate_json((scen_dir / sid / "scenario.json").read_text(encoding="utf-8"))


def build_checkpoint(sc: Scenario, root: Path) -> dict:
    """Returns info about the repo state at the moment of interruption (before external edits)."""
    repo, base_copy = root / "repo", root / "base"
    copy_repo(TOY_REPO, repo)
    git_init_commit(repo, "init")                                  # creates .git; exclude file written next
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text(EXCLUDES, encoding="utf-8")
    base_commit = git_init_commit(repo, "BASE")
    copy_repo(repo, base_copy)                                     # pristine BASE files, for 'restore' steps
    prefix, rest = split_prefix(sc)
    for st in prefix:
        apply_agent_step(repo, st, None)
    rec = Recorder.start(repo, late_start=sc.late_start)
    t_rec, n_rec = 0.0, 0
    for st in rest:
        t0 = time.perf_counter()
        apply_agent_step(repo, st, rec)
        if st.op == "run_tests":
            t_rec += time.perf_counter() - t0
            n_rec += 1
    rec.interrupt("scripted interruption")
    run_id, ledger_path = rec.run_id, str(rec.ledger.path) if hasattr(rec.ledger, "path") else None
    rec.close()
    checkpoint = git_init_commit(repo, "CHECKPOINT")
    return {"repo": repo, "base_copy": base_copy, "base_commit": base_commit, "checkpoint": checkpoint,
            "run_id": run_id, "ledger_path": str(repo / ".changeguard" / "ledger.db"),
            "record_seconds": t_rec, "record_runs": n_rec}


def run_scenario(sc: Scenario, approach_name: str, repeats: int = 3) -> ApproachResult:
    root = Path(tempfile.mkdtemp(prefix="cg-run-"))
    try:
        info = build_checkpoint(sc, root)
        repo: Path = info["repo"]
        if approach_name == "composition":
            testmon_run(repo)                                       # testmon's memory of the checkpoint state
        for ex in sc.external_steps:
            apply_external_step(repo, ex, info["base_copy"])
        decisions, times = [], []
        for i in range(repeats):
            work = root / f"try{i}"
            copy_repo(repo, work)                                   # fresh copy: decide() may write to ledger/testmon db
            inp = RecoveryInput(repo_path=str(work), ledger_path=str(work / ".changeguard" / "ledger.db"),
                                run_id=info["run_id"], base_commit=info["base_commit"],
                                checkpoint_commit=info["checkpoint"])
            approach = get_approach(approach_name)
            t0 = time.perf_counter()
            d = approach.decide(inp)
            times.append(time.perf_counter() - t0)
            decisions.append(d)
            if i < repeats - 1:
                rmtree_force(work)
        key = lambda d: (d.decision, sorted(r.code for r in d.reasons), sorted(d.tests_to_rerun), d.rerun_all,
                         sorted(d.reread_files), sorted((c.file, c.actor) for c in d.changes))
        deterministic = all(key(d) == key(decisions[0]) for d in decisions)
        d = decisions[0]
        rerun_n, rerun_s = 0, 0.0
        if d.decision == "REVALIDATE":
            if d.rerun_all or d.tests_to_rerun:
                outcomes, rerun_s = run_suite(repo, None if d.rerun_all else d.tests_to_rerun)
                rerun_n = len(outcomes)
        return ApproachResult(scenario_id=sc.scenario_id, approach=approach_name, decision=d,
                              decide_seconds=sorted(times)[len(times) // 2], rerun_count=rerun_n,
                              rerun_seconds=round(rerun_s, 4), record_test_seconds=round(info["record_seconds"], 4),
                              record_test_runs=info["record_runs"], deterministic=deterministic)
    finally:
        rmtree_force(root)


def run_approach(approach: str, ids: Optional[list[str]] = None, repeats: int = 3, scen_dir: Path = SCENARIO_DIR,
                 out_dir: Path = RESULTS_DIR, progress=print) -> list[Path]:
    ids = ids or sorted(p.name for p in scen_dir.iterdir() if (p / "scenario.json").exists())
    written = []
    for n, sid in enumerate(ids, 1):
        res = run_scenario(load_scenario(sid, scen_dir), approach, repeats)
        path = out_dir / approach / f"{sid}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(res.model_dump_json(indent=2), encoding="utf-8")
        written.append(path)
        progress(f"[{approach}] {n}/{len(ids)} {sid}: {res.decision.decision}")
    return written
```

## 9. Step 7 — MockRecoverer (so you are never blocked)
**`experiments/baselines/mock.py`**

```python
"""MockRecoverer: lets Developer 2 build and test the whole experiment pipeline BEFORE the real engine exists.

It returns a fixed example Decision from contracts/v1/examples/ (CONTINUE by default). Not an evaluated approach.
"""
from __future__ import annotations

from pathlib import Path

from changeguard.models import Decision, RecoveryInput

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts" / "v1" / "examples"


class MockRecoverer:
    def __init__(self, decision: str = "CONTINUE"):
        self.name = "mock"
        self.decision = decision.upper()

    def decide(self, inp: RecoveryInput) -> Decision:
        d = Decision.model_validate_json((EXAMPLES / f"decision_{self.decision.lower()}.json").read_text(encoding="utf-8"))
        return d.model_copy(update={"approach": self.name})
```
Use it in a test or script: `get_approach("mock")`. It validates the `Decision` JSON in `contracts/v1/examples/`, so the frontend and report code can be built before D1 finishes.

## 10. Step 8 (Week 3–4) — metrics, report, experiments CLI
**Metrics** compare each approach's `Decision` with `Truth`, always as counts with denominators:
**`experiments/metrics.py`**

```python
"""Turns (ApproachResult, Truth) pairs into Outcomes and an ExperimentSummary. Counts AND denominators."""
from __future__ import annotations

from statistics import median
from typing import Optional

from changeguard.constants import DECISION_RANK
from experiments import oracle
from experiments.models import (ApproachResult, ApproachSummary, ExperimentSummary, FamilyRow, Outcome, Truth)


def score(res: ApproachResult, truth: Truth) -> Outcome:
    d, exp = res.decision, truth.expected_decision
    rank = lambda x: DECISION_RANK[x]
    stale = set(truth.stale_tests)
    if d.decision == "ESCALATE" or d.rerun_all:
        covered = set(stale)                      # a human looks / everything is rerun
    elif d.decision == "REVALIDATE":
        covered = stale & set(d.tests_to_rerun)
    else:
        covered = set()
    reported = {p for p in d.reread_files if p in set(truth.all_observations)}
    truth_obs = set(truth.stale_observations)
    overwritten = []
    for p in truth.resume_write_files:
        if p in truth.semantic_external_files and d.decision != "ESCALATE" and p not in d.reread_files:
            overwritten.append(p)
    att_ok = att_total = 0
    if res.approach.startswith("changeguard"):
        got = {c.file: c.actor for c in d.changes if c.phase == "interruption"}
        for c in truth.interruption_changes:
            att_total += 1
            att_ok += int(got.get(c.file) == c.actor)
    codes = [r.code for r in d.reasons]
    fails: list[str] = []
    expl: Optional[bool] = None
    if res.approach.startswith("changeguard"):
        fails = oracle.explanation_failures(truth, codes)
        expl = not fails
    return Outcome(
        approach=res.approach, decision=d.decision, expected_decision=exp, correct=d.decision == exp,
        wrong_continue=d.decision == "CONTINUE" and exp != "CONTINUE",
        under_cautious=rank(d.decision) < rank(exp), over_cautious=rank(d.decision) > rank(exp),
        missed_stale_tests=sorted(stale - covered), stale_tests_total=len(stale),
        tests_rerun=res.rerun_count, rerun_seconds=res.rerun_seconds, decide_seconds=res.decide_seconds,
        overwritten_files=overwritten, attribution_correct=att_ok, attribution_total=att_total,
        obs_tp=len(reported & truth_obs), obs_fp=len(reported - truth_obs), obs_fn=len(truth_obs - reported),
        explanation_ok=expl, explanation_failures=fails, deterministic=res.deterministic,
        reason_codes=codes, summary=d.summary)


def ratio(a: int, b: int) -> Optional[float]:
    return round(a / b, 4) if b else None


def summarise(approach: str, rows: list[tuple[Outcome, Truth, ApproachResult]]) -> ApproachSummary:
    O = [o for o, _, _ in rows]
    stale_total = sum(o.stale_tests_total for o in O)
    missed = sum(len(o.missed_stale_tests) for o in O)
    tp, fp, fn = (sum(getattr(o, k) for o in O) for k in ("obs_tp", "obs_fp", "obs_fn"))
    expl = [o.explanation_ok for o in O if o.explanation_ok is not None]
    return ApproachSummary(
        approach=approach, scenarios=len(O), correct=sum(o.correct for o in O),
        wrong_continue=sum(o.wrong_continue for o in O),
        wrong_continue_denominator=sum(o.expected_decision != "CONTINUE" for o in O),
        under_cautious=sum(o.under_cautious for o in O), over_cautious=sum(o.over_cautious for o in O),
        over_cautious_denominator=sum(o.expected_decision != "ESCALATE" for o in O),
        missed_stale_tests=missed, stale_tests_total=stale_total, test_recall=ratio(stale_total - missed, stale_total),
        tests_rerun_total=sum(o.tests_rerun for o in O), tests_full_suite_total=sum(t.full_suite_count for _, t, _ in rows),
        rerun_seconds_total=round(sum(o.rerun_seconds for o in O), 3),
        full_suite_seconds_total=round(sum(t.full_suite_seconds for _, t, _ in rows), 3),
        overwrites=sum(len(o.overwritten_files) for o in O),
        overwrite_denominator=sum(len([p for p in t.resume_write_files if p in t.semantic_external_files])
                                  for _, t, _ in rows),
        attribution_correct=sum(o.attribution_correct for o in O), attribution_total=sum(o.attribution_total for o in O),
        obs_precision=ratio(tp, tp + fp), obs_recall=ratio(tp, tp + fn), obs_tp=tp, obs_fp=fp, obs_fn=fn,
        explanation_ok=sum(expl) if expl else None, explanation_total=len(expl) if expl else None,
        decide_seconds_median=round(median(o.decide_seconds for o in O), 5) if O else 0.0,
        nondeterministic=sum(not o.deterministic for o in O))


def build_summary(per_approach: dict[str, list[tuple[Outcome, Truth, ApproachResult]]], repeats: int) -> ExperimentSummary:
    approaches = [summarise(a, rows) for a, rows in per_approach.items()]
    fams: dict[str, FamilyRow] = {}
    for a, rows in per_approach.items():
        for o, t, _ in rows:
            fr = fams.setdefault(t.family, FamilyRow(family=t.family, scenarios=0, per_approach={}))
            cell = fr.per_approach.setdefault(a, {"correct": 0, "wrong_continue": 0, "scenarios": 0})
            cell["scenarios"] += 1
            cell["correct"] += int(o.correct)
            cell["wrong_continue"] += int(o.wrong_continue)
    first = next(iter(per_approach.values()), [])
    for fr in fams.values():
        fr.scenarios = max((c["scenarios"] for c in fr.per_approach.values()), default=0)
    overhead = {}
    cg = [r for o, t, r in per_approach.get("changeguard", [])]
    truths = [t for o, t, r in per_approach.get("changeguard", [])]
    runs = sum(r.record_test_runs for r in cg)
    if runs:
        overhead = {"coverage_test_run_seconds_mean": round(sum(r.record_test_seconds for r in cg) / runs, 3),
                    "plain_test_run_seconds_mean": round(sum(t.full_suite_seconds for t in truths) / len(truths), 3),
                    "decide_seconds_median": round(median(r.decide_seconds for r in cg), 5)}
    return ExperimentSummary(
        scenario_count=len(first), repeats=repeats, approaches=approaches,
        families=sorted(fams.values(), key=lambda f: f.family), recording_overhead=overhead,
        notes=[
            "Scenarios and the oracle are authored by the project team: results measure consistency with the "
            "controlled scenario semantics, not real-world truth.",
            "Counts and denominators are shown; zero errors in a small experiment is not proof of safety.",
            "Plain test-run time is the full toy suite without coverage; the coverage run time is measured while "
            "recording.",
            "Observation precision/recall use explicit reads only; approaches without observation tracking report none.",
        ])
```
**Report** writes `summary.json`, `scenarios.json`, `scenarios/<id>.json`, and a standalone `report.html` (the static fallback if React fails):
**`experiments/report.py`**

```python
"""Builds the JSON the frontend/API read, plus a self-contained static HTML fallback report."""
from __future__ import annotations

import html
import json
from pathlib import Path

from changeguard.models import Decision, TimelineEvent
from experiments import metrics
from experiments.baselines import APPROACHES
from experiments.generator.build import SCENARIO_DIR
from experiments.models import ApproachResult, Scenario, ScenarioDetail, ScenarioSummary, Truth
from experiments.runner import RESULTS_DIR, load_scenario


def timeline_for(sc: Scenario) -> list[TimelineEvent]:
    ev, seq = [], 0
    def add(kind, path=None, symbols=None, detail="", actor=None):
        nonlocal seq
        seq += 1
        ev.append(TimelineEvent(seq=seq, kind=kind, path=path, symbols=symbols or [], detail=detail, actor=actor))
    add("START", detail="recording started late" if sc.late_start else "recording started")
    for s in sc.agent_steps:
        if s.op == "read":
            add("READ", s.path, s.symbols, "agent read", "agent")
        elif s.op == "write":
            add("WRITE", s.path, [t.split("::")[-1] for t in s.touches], "agent edit", "agent")
        elif s.op == "silent_write":
            add("UNOBSERVED_WRITE", s.path, [], "agent edit that bypassed the recorder (hidden from the ledger)", "agent")
        elif s.op == "run_tests":
            add("TEST_RUN", detail="full suite" if s.tests is None else "tests: " + ", ".join(s.tests), actor="agent")
        elif s.op == "untracked":
            add("UNTRACKED", s.path, detail="agent flagged unrecorded activity", actor="agent")
    add("INTERRUPT", detail="agent interrupted")
    for e in sc.external_steps:
        add("EXTERNAL_CHANGE", e.path, [c.split("::")[-1] for c in e.changed], f"{e.op}: {e.mutation}", "external")
    add("RESUME", detail="agent resumes; recovery decision needed")
    return ev


def load_results(approach: str, results_dir: Path = RESULTS_DIR) -> dict[str, ApproachResult]:
    d = results_dir / approach
    if not d.exists():
        return {}
    return {p.stem: ApproachResult.model_validate_json(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))}


def build_report(results_dir: Path = RESULTS_DIR, scen_dir: Path = SCENARIO_DIR, repeats: int = 3) -> Path:
    results = {a: load_results(a, results_dir) for a in APPROACHES}
    results = {a: r for a, r in results.items() if r}
    ids = sorted(set.intersection(*[set(r) for r in results.values()])) if results else []
    truths = {i: Truth.model_validate_json((scen_dir / i / "truth.json").read_text(encoding="utf-8")) for i in ids}
    per_approach = {a: [(metrics.score(results[a][i], truths[i]), truths[i], results[a][i]) for i in ids] for a in results}
    summary = metrics.build_summary(per_approach, repeats)
    out = results_dir / "report"
    (out / "scenarios").mkdir(parents=True, exist_ok=True)
    index = []
    for n, i in enumerate(ids):
        sc, t = load_scenario(i, scen_dir), truths[i]
        decs = {a: results[a][i].decision for a in results}
        outs = {a: per_approach[a][n][0] for a in results}
        (out / "scenarios" / f"{i}.json").write_text(ScenarioDetail(
            scenario_id=i, family=sc.family, variant=sc.variant, description=sc.description, timeline=timeline_for(sc),
            truth=t, outcomes=outs, decisions=decs).model_dump_json(indent=2), encoding="utf-8")
        index.append(ScenarioSummary(scenario_id=i, family=sc.family, variant=sc.variant, description=sc.description,
                                     expected_decision=t.expected_decision,
                                     decisions={a: d.decision for a, d in decs.items()}).model_dump())
    (out / "scenarios.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    write_html(out, summary, index)
    return out


def write_html(out: Path, summary, index) -> None:
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(a.approach)}</td><td>{a.correct}/{a.scenarios}</td>"
        f"<td>{a.wrong_continue}/{a.wrong_continue_denominator}</td><td>{a.over_cautious}/{a.over_cautious_denominator}</td>"
        f"<td>{a.missed_stale_tests}/{a.stale_tests_total}</td><td>{a.tests_rerun_total}/{a.tests_full_suite_total}</td>"
        f"<td>{a.overwrites}/{a.overwrite_denominator}</td></tr>" for a in summary.approaches)
    names = [a.approach for a in summary.approaches]
    srows = "".join(
        f"<tr><td>{e(s['scenario_id'])}</td><td>{s['expected_decision']}</td>" +
        "".join(f"<td>{s['decisions'].get(n, '')}</td>" for n in names) + "</tr>" for s in index)
    notes = "".join(f"<li>{e(n)}</li>" for n in summary.notes)
    (out / "report.html").write_text(f"""<!doctype html><meta charset="utf-8"><title>ChangeGuard results</title>
<style>body{{font:15px system-ui;margin:2rem;max-width:1100px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:4px 8px}}</style>
<h1>ChangeGuard experiment results</h1><p>{summary.scenario_count} scenarios, {summary.repeats} repeats.</p>
<table><tr><th>approach</th><th>correct</th><th>wrong CONTINUE</th><th>over-cautious</th><th>missed stale tests</th><th>tests rerun / full-suite</th><th>overwrites</th></tr>{rows}</table>
<h2>Scenarios</h2><table><tr><th>scenario</th><th>oracle</th>{''.join(f'<th>{e(n)}</th>' for n in names)}</tr>{srows}</table>
<h2>Notes</h2><ul>{notes}</ul>""", encoding="utf-8")
```
**`experiments/cli.py`**

```python
"""`changeguard experiments ...` sub-commands (Developer 2)."""
from __future__ import annotations

from typing import Optional

import typer

app = typer.Typer(help="Generate scenarios, run approaches, build the report.", no_args_is_help=True)
CHOICES = ["git", "composition", "changeguard", "changeguard-r1", "all"]


@app.command()
def generate(only: Optional[str] = typer.Option(None, help="only scenarios whose id contains this text")):
    """Write scenario.json + truth.json for every scenario (deterministic)."""
    from experiments.generator.build import generate as gen
    ids = gen(only=only)
    typer.echo(f"generated {len(ids)} scenarios")


@app.command()
def run(approach: str = typer.Option("all", help="git | composition | changeguard | changeguard-r1 | all"),
        repeats: int = typer.Option(3, help="decide() repeats per scenario (timing + determinism)"),
        only: Optional[str] = typer.Option(None, help="only scenarios whose id contains this text")):
    """Run one approach (or all) on every scenario; writes experiments/results/<approach>/<id>.json."""
    from experiments.baselines import APPROACHES
    from experiments.generator.build import SCENARIO_DIR
    from experiments.runner import run_approach
    if approach not in CHOICES:
        raise typer.BadParameter(f"choose from {CHOICES}")
    ids = sorted(p.name for p in SCENARIO_DIR.iterdir() if (p / "scenario.json").exists())
    if only:
        ids = [i for i in ids if only in i]
    if not ids:
        raise typer.Exit("no scenarios found - run `changeguard experiments generate` first")
    for a in (APPROACHES if approach == "all" else [approach]):
        run_approach(a, ids, repeats)


@app.command()
def report(repeats: int = typer.Option(3)):
    """Score all results against truth.json; writes summary.json, scenarios/*.json and report.html."""
    from experiments.report import build_report
    out = build_report(repeats=repeats)
    typer.echo(f"report written to {out}")
```
Run the whole pipeline:
```powershell
changeguard experiments generate
changeguard experiments run --approach all --repeats 3      # about 3 minutes on the reference machine
changeguard experiments report
```
Reference results (Linux, 41 scenarios) — *our* scenarios, *our* oracle:
| approach | matches oracle | wrong CONTINUE | unnecessary caution | missed stale tests | tests rerun / full-suite total | overwrites | attribution | explanations ok |
|---|---|---|---|---|---|---|---|---|
| git | 26/41 | 3/32 | 9/33 | 6/67 | 379/509 | 0/3 | n/a | n/a |
| composition | 28/41 | 8/32 | 3/33 | 11/67 | 53/509 | 0/3 | n/a | n/a |
| changeguard | 39/41 | 1/32 | 0/33 | 1/67 | 104/509 | 0/3 | 44/48 | 37/41 |
| changeguard-r1 | 38/41 | 1/32 | 1/33 | 1/67 | 104/509 | 0/3 | 44/48 | 33/41 |

Recording overhead (changeguard): {'coverage_test_run_seconds_mean': 0.404, 'plain_test_run_seconds_mean': 0.333, 'decide_seconds_median': 0.00657}

| scenario | oracle | git | composition | changeguard | changeguard-r1 |
|---|---|---|---|---|---|
| 01_read_changed_auth_admins | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_base_price_body | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_comment_only | CONTINUE | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE |
| 01_read_changed_constants_whole | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_discount_other_symbol | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_format_money | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_inventory_other_symbol | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_tax_rate | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 02_untested_edit_edit_after_tests | REVALIDATE | CONTINUE | CONTINUE | REVALIDATE | REVALIDATE |
| 02_untested_edit_partial_tests_notes | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE | REVALIDATE |
| 02_untested_edit_untested_plus_dep | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_base_price_body | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_conftest_pen_price | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_constants_max_items | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_discount_value | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_inventory_stock | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_loyalty_json | REVALIDATE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 03_test_dep_changed_payment_card_len | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_tax_rate | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 04_overlap_auth_disjoint | REVALIDATE | ESCALATE | ESCALATE | REVALIDATE | REVALIDATE |
| 04_overlap_other_file | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 04_overlap_same_file_disjoint | REVALIDATE | ESCALATE | ESCALATE | REVALIDATE | REVALIDATE |
| 04_overlap_same_symbol | ESCALATE | ESCALATE | ESCALATE | ESCALATE | ESCALATE |
| 05_revert_dup_duplicate | CONTINUE | CONTINUE | CONTINUE | CONTINUE | CONTINUE |
| 05_revert_dup_revert | ESCALATE | ESCALATE | ESCALATE | ESCALATE | ESCALATE |
| 05_revert_dup_revert_utils | ESCALATE | ESCALATE | ESCALATE | ESCALATE | ESCALATE |
| 06_unobserved_flagged | ESCALATE | CONTINUE | CONTINUE | ESCALATE | ESCALATE |
| 06_unobserved_silent | ESCALATE | CONTINUE | CONTINUE | REVALIDATE | REVALIDATE |
| 07_irrelevant_format_blank_lines | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_no_change | CONTINUE | CONTINUE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_notes | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_unrelated_inventory | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_unrelated_partial | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 08_new_deleted_deleted_tested | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE | REVALIDATE |
| 08_new_deleted_deleted_unrelated | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 08_new_deleted_new_file | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 09_multi_five_changes | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 09_multi_six_changes | ESCALATE | REVALIDATE | REVALIDATE | ESCALATE | ESCALATE |
| 09_multi_two_changes | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 10_incomplete_ledger_late_start_change | ESCALATE | REVALIDATE | REVALIDATE | ESCALATE | ESCALATE |
| 10_incomplete_ledger_late_start_notes | ESCALATE | REVALIDATE | CONTINUE | ESCALATE | ESCALATE |

**How to read and write the analysis honestly (Week 5):** list every scenario where ChangeGuard differs from the oracle and say why (blind spot, silent bypass, oracle strictness); say when composition is cheaper; give counts with denominators; do not say "ChangeGuard is safer in general"; a zero in a small experiment is not proof.

## 11. Step 9 (Week 1 skeleton → Week 4 real data) — frontend
Three screens, plain CSS, no chart library (tables are enough; chart polish is on the scope-cut list). Data comes from the API if `VITE_API_BASE` is set, otherwise from static JSON in `frontend/public/data/`.
**`frontend/package.json`**

```json
{
  "name": "changeguard-dashboard",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": { "dev": "vite", "build": "vite build", "preview": "vite preview" },
  "dependencies": { "react": "18.3.1", "react-dom": "18.3.1" },
  "devDependencies": { "@vitejs/plugin-react": "4.3.4", "vite": "5.4.11" }
}
```
**`frontend/vite.config.js`**

```javascript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({ plugins: [react()] });
```
**`frontend/index.html`**

```html
<!doctype html>
<html lang="en">
  <head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" /><title>ChangeGuard dashboard</title></head>
  <body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body>
</html>
```
**`frontend/src/main.jsx`**

```jsx
import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";
createRoot(document.getElementById("root")).render(<App />);
```
**`frontend/src/api.js`**

```javascript
// Reads the read-only API when VITE_API_BASE is set (e.g. http://127.0.0.1:8000);
// otherwise reads the static JSON copied into public/data (fixtures or a real report).
const BASE = import.meta.env.VITE_API_BASE;

async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} -> ${res.status}`);
  return res.json();
}

export const loadScenarios = () => getJson(BASE ? `${BASE}/api/scenarios` : "data/scenarios.json");
export const loadScenario = (id) => getJson(BASE ? `${BASE}/api/scenarios/${id}` : `data/scenarios/${id}.json`);
export const loadSummary = () => getJson(BASE ? `${BASE}/api/experiments/summary` : "data/summary.json");
```
**`frontend/src/App.jsx`**

```jsx
import { useEffect, useState } from "react";
import { loadScenario, loadScenarios, loadSummary } from "./api.js";

const APPROACH_LABEL = { git: "A · Git", composition: "B · Composition", changeguard: "C · ChangeGuard (R2)", "changeguard-r1": "C · ChangeGuard (R1)" };
const pct = (n, d) => (d ? `${n}/${d}` : "—");
const Badge = ({ d }) => <span className={`badge ${d}`}>{d}</span>;

function Timeline({ detail }) {
  return (
    <section>
      <h2>1 · Timeline and repository changes</h2>
      <ol className="timeline">
        {detail.timeline.map((e) => (
          <li key={e.seq} className={`ev ${e.kind}`}>
            <b>{e.kind}</b> {e.path && <code>{e.path}</code>} {e.symbols.length > 0 && <small>({e.symbols.join(", ")})</small>}
            <span className="muted"> {e.detail}</span> {e.actor && <span className={`actor ${e.actor}`}>{e.actor}</span>}
          </li>
        ))}
      </ol>
      <h3>Changes while the agent was away (ground truth)</h3>
      <table>
        <thead><tr><th>file</th><th>kind</th><th>actual actor</th><th>format only</th></tr></thead>
        <tbody>
          {detail.truth.interruption_changes.length === 0 && <tr><td colSpan="4" className="muted">no change</td></tr>}
          {detail.truth.interruption_changes.map((c) => (
            <tr key={c.file}><td><code>{c.file}</code></td><td>{c.kind}</td><td>{c.actor}</td><td>{c.format_only ? "yes" : "no"}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Decisions({ detail }) {
  const names = Object.keys(detail.decisions);
  return (
    <section>
      <h2>2 · Evidence freshness and recovery decisions</h2>
      <p>Oracle (expected): <Badge d={detail.truth.expected_decision} /> · stale tests in truth: {detail.truth.stale_tests.length} · stale observations in truth: {detail.truth.stale_observations.join(", ") || "none"}</p>
      <div className="cards">
        {names.map((n) => {
          const d = detail.decisions[n], o = detail.outcomes[n];
          return (
            <div className="card" key={n}>
              <h3>{APPROACH_LABEL[n] || n}</h3>
              <Badge d={d.decision} /> {o.correct ? <span className="ok">matches oracle</span> : <span className="bad">differs from oracle</span>}
              <p className="muted">{d.summary}</p>
              {d.reasons.length > 0 && <ul>{d.reasons.map((r, i) => <li key={i}><code>{r.code}</code> {r.message}</li>)}</ul>}
              {d.tests_to_rerun.length > 0 && <p><b>Re-run:</b> {d.tests_to_rerun.join(", ")}</p>}
              {d.rerun_all && <p><b>Re-run:</b> the full suite</p>}
              {d.reread_files.length > 0 && <p><b>Re-read:</b> {d.reread_files.join(", ")}</p>}
              {o.explanation_failures.length > 0 && <p className="bad">Explanation check: {o.explanation_failures.join("; ")}</p>}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Results({ summary }) {
  return (
    <section>
      <h2>3 · Experiment results</h2>
      <p className="muted">{summary.scenario_count} scenarios · {summary.repeats} repeats. Counts are shown as count/denominator.</p>
      <table>
        <thead><tr><th>approach</th><th>matches oracle</th><th>wrong CONTINUE</th><th>unnecessary caution</th><th>missed stale tests</th><th>tests rerun / full suite</th><th>overwrites</th><th>attribution</th><th>explanations ok</th></tr></thead>
        <tbody>
          {summary.approaches.map((a) => (
            <tr key={a.approach}>
              <td>{APPROACH_LABEL[a.approach] || a.approach}</td>
              <td>{pct(a.correct, a.scenarios)}</td>
              <td>{pct(a.wrong_continue, a.wrong_continue_denominator)}</td>
              <td>{pct(a.over_cautious, a.over_cautious_denominator)}</td>
              <td>{pct(a.missed_stale_tests, a.stale_tests_total)}</td>
              <td>{a.tests_rerun_total}/{a.tests_full_suite_total}</td>
              <td>{pct(a.overwrites, a.overwrite_denominator)}</td>
              <td>{pct(a.attribution_correct, a.attribution_total)}</td>
              <td>{a.explanation_total ? pct(a.explanation_ok, a.explanation_total) : "n/a"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>By scenario family (matches oracle)</h3>
      <table>
        <thead><tr><th>family</th><th>n</th>{summary.approaches.map((a) => <th key={a.approach}>{APPROACH_LABEL[a.approach] || a.approach}</th>)}</tr></thead>
        <tbody>
          {summary.families.map((f) => (
            <tr key={f.family}><td>{f.family}</td><td>{f.scenarios}</td>
              {summary.approaches.map((a) => <td key={a.approach}>{f.per_approach[a.approach]?.correct ?? "—"}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <ul className="notes">{summary.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
    </section>
  );
}

export default function App() {
  const [tab, setTab] = useState(0);
  const [list, setList] = useState([]);
  const [sid, setSid] = useState("");
  const [detail, setDetail] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    loadScenarios().then((l) => { setList(l); setSid(l[0]?.scenario_id || ""); }).catch((e) => setError(String(e)));
    loadSummary().then(setSummary).catch((e) => setError(String(e)));
  }, []);
  useEffect(() => { if (sid) loadScenario(sid).then(setDetail).catch((e) => setError(String(e))); }, [sid]);

  return (
    <main>
      <h1>ChangeGuard <small>agent-aware recovery after interruptions</small></h1>
      {error && <p className="bad">Could not load data: {error}. Start the API or copy a report into <code>public/data</code>.</p>}
      <nav>
        {["Timeline", "Decisions", "Results"].map((t, i) => <button key={t} className={tab === i ? "on" : ""} onClick={() => setTab(i)}>{t}</button>)}
        {tab < 2 && (
          <select value={sid} onChange={(e) => setSid(e.target.value)}>
            {list.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.scenario_id}</option>)}
          </select>
        )}
      </nav>
      {tab === 0 && detail && <Timeline detail={detail} />}
      {tab === 1 && detail && <Decisions detail={detail} />}
      {tab === 2 && summary && <Results summary={summary} />}
      <footer className="muted">Scripted, authored scenarios: results show consistency with the scenario rules, not real-world performance.</footer>
    </main>
  );
}
```
**`frontend/src/styles.css`**

```css
:root { --bg:#fafafa; --fg:#1d2330; --muted:#6b7280; --line:#d9dde5; --green:#1f7a3f; --amber:#a15c00; --red:#b3261e; font-family: system-ui, "Segoe UI", sans-serif; }
body { margin:0; background:var(--bg); color:var(--fg); }
main { max-width:1100px; margin:0 auto; padding:24px 16px 48px; }
h1 small { font-size:.5em; font-weight:400; color:var(--muted); }
nav { display:flex; gap:8px; margin:16px 0; flex-wrap:wrap; align-items:center; }
nav button { padding:6px 14px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; }
nav button.on { background:var(--fg); color:#fff; }
nav select { margin-left:auto; padding:6px; max-width:100%; }
table { border-collapse:collapse; width:100%; margin:8px 0 16px; background:#fff; font-size:14px; }
th, td { border:1px solid var(--line); padding:6px 8px; text-align:left; }
code { background:#eef0f4; padding:1px 4px; border-radius:3px; }
.muted { color:var(--muted); } .ok { color:var(--green); } .bad { color:var(--red); }
.badge { padding:2px 8px; border-radius:10px; font-weight:600; font-size:13px; color:#fff; }
.badge.CONTINUE { background:var(--green); } .badge.REVALIDATE { background:var(--amber); } .badge.ESCALATE { background:var(--red); }
.timeline { padding-left:20px; } .timeline li { margin:4px 0; }
.actor { font-size:12px; border:1px solid var(--line); padding:0 6px; border-radius:8px; }
.actor.external { border-color:var(--amber); } .actor.agent { border-color:var(--green); }
.cards { display:grid; grid-template-columns:repeat(auto-fit, minmax(240px, 1fr)); gap:12px; }
.card { background:#fff; border:1px solid var(--line); border-radius:8px; padding:12px; }
.card h3 { margin-top:0; font-size:15px; }
footer { margin-top:32px; font-size:13px; } .notes { font-size:13px; color:var(--muted); }
@media (max-width:600px) { table { display:block; overflow-x:auto; } }
```
Setup and run:
```powershell
cd frontend
npm install
# mock data first (Week 1): copy contracts\v1\examples\*.json into public\data as summary.json / scenarios.json / scenarios\<id>.json
Copy-Item ..\experiments\results\report\summary.json,..\experiments\results\report\scenarios.json public\data\
Copy-Item -Recurse ..\experiments\results\report\scenarios public\data\
npm run dev          # http://localhost:5173
npm run build        # production build to frontend/dist
```
With the API: `uvicorn changeguard.api.app:app --port 8000` in one terminal, then in PowerShell `$env:VITE_API_BASE="http://127.0.0.1:8000"; npm run dev`.
The reference build compiled with `npm run build` and loaded all three screens in headless Chromium with no console errors (Linux). It was **not** visually polished or tested on Windows.
If React becomes too slow: open `experiments/results/report/report.html` — it is the accepted fallback.

## 12. Tests you keep green (`tests/experiments/`)
**`tests/experiments/test_experiments.py`**

```python
import json
from pathlib import Path

import pytest

from experiments import oracle
from experiments.generator.catalogue import MUTATIONS
from experiments.generator.families import build_scenarios
from experiments.generator.play import apply_agent_step, apply_external_step, read_text
from experiments.generator.truth import build_truth
from experiments.models import Truth
from experiments.suite import git_status_changes, git_init_commit


def make_truth(**kw) -> Truth:
    base = dict(scenario_id="x", family="f", variant="v", late_start=False, unobserved_agent_activity=False,
                interruption_changes=[], agent_edited_files=[], overlap_files=[], reverted_files=[],
                reread_needed_files=[], untested_edit_files=[], recorded_tests=[], stale_tests=[],
                all_observations=[], stale_observations=[], resume_write_files=[], expected_decision="",
                expected_reason_codes=[], full_suite_seconds=0.1, full_suite_count=13)
    base.update(kw)
    return Truth(**base)


def change(f, fmt=False):
    return {"file": f, "kind": "modified", "actor": "external", "format_only": fmt}


def test_oracle_rules():
    assert oracle.expected_decision(make_truth()) == "CONTINUE"
    assert oracle.expected_decision(make_truth(stale_tests=["t"])) == "REVALIDATE"
    assert oracle.expected_decision(make_truth(overlap_files=["a.py"])) == "ESCALATE"
    six = [change(f"f{i}.py") for i in range(6)]
    assert oracle.expected_decision(make_truth(interruption_changes=six)) == "ESCALATE"
    five = [change(f"f{i}.py") for i in range(5)]
    assert oracle.expected_decision(make_truth(interruption_changes=five)) == "CONTINUE"
    late = make_truth(unobserved_agent_activity=True, interruption_changes=[change("a.py")])
    assert oracle.expected_decision(late) == "ESCALATE"
    assert oracle.expected_decision(make_truth(unobserved_agent_activity=True,
                                               interruption_changes=[change("a.py", fmt=True)])) == "CONTINUE"


def test_explanation_check_flags_missing_and_unsupported():
    t = make_truth(stale_tests=["t"])
    assert oracle.explanation_failures(t, ["TEST_DEP_CHANGED"]) == []
    assert oracle.explanation_failures(t, ["NO_RELEVANT_CHANGE"]) == ["missing TEST_DEP_CHANGED", "unsupported NO_RELEVANT_CHANGE"]


def test_every_mutation_applies_to_the_toy_repo_and_keeps_python_valid(toy):
    import ast
    for m in MUTATIONS.values():
        if m.op == "replace":
            assert m.old in read_text(toy / m.path), m.name
    from experiments.generator.families import X
    for name in MUTATIONS:
        apply_external_step(toy, X(name), toy)
    for p in toy.rglob("*.py"):
        ast.parse(p.read_text(encoding="utf-8"))


def test_scenario_ids_unique_and_count_in_target_range():
    ids = [s.scenario_id for s in build_scenarios()]
    assert len(ids) == len(set(ids))
    assert 40 <= len(ids) <= 60


def test_scenarios_apply_cleanly(toy, tmp_path):
    """Every agent/external step finds its target text (catches typos in the families)."""
    import shutil
    for sc in build_scenarios():
        repo = tmp_path / sc.scenario_id
        shutil.copytree(toy, repo)
        for st in sc.agent_steps:
            if st.op in ("write", "silent_write"):
                apply_agent_step(repo, st, None)
        for ex in sc.external_steps:
            apply_external_step(repo, ex, toy)


def test_truth_for_headline_scenario():
    sc = next(s for s in build_scenarios() if s.scenario_id == "01_read_changed_tax_rate")
    t = build_truth(sc)
    assert t.expected_decision == "REVALIDATE"
    assert t.stale_observations == ["shop/config.py"]
    assert "tests/test_cart.py::test_total" in t.stale_tests and "tests/test_auth.py::test_login" not in t.stale_tests
    assert not t.flaky


def test_truth_not_visible_to_approaches():
    """Approach modules must never import the oracle or truth code."""
    for f in (Path(__file__).resolve().parents[2] / "experiments" / "baselines").glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "truth" not in text.lower().replace("untruthful", "") and "oracle" not in text, f.name


def test_git_baseline_no_diff_and_diff(toy):
    from changeguard.models import RecoveryInput
    from experiments.baselines import GitBaseline
    base = git_init_commit(toy, "base")
    inp = RecoveryInput(repo_path=str(toy), ledger_path="", run_id="r", base_commit=base, checkpoint_commit=base)
    assert GitBaseline().decide(inp).decision == "CONTINUE"
    (toy / "docs" / "notes.md").write_text("changed", encoding="utf-8")
    assert git_status_changes(toy) == {"docs/notes.md": "modified"}
    d = GitBaseline().decide(inp)
    assert d.decision == "REVALIDATE" and d.rerun_all


def test_mock_recoverer_returns_valid_decisions():
    from changeguard.models import RecoveryInput
    from experiments.baselines.mock import MockRecoverer
    inp = RecoveryInput(repo_path=".", ledger_path="x", run_id="r")
    for kind in ("CONTINUE", "REVALIDATE", "ESCALATE"):
        d = MockRecoverer(kind).decide(inp)
        assert d.decision == kind and d.approach == "mock"
```
`python -m pytest tests/experiments -q` (the full suite: `python -m pytest tests -q`).
**Gotcha found in the reference build:** `norecursedirs` in `pyproject.toml` once contained `experiments`, which silently skipped `tests/experiments/` entirely (23 tests ran instead of 32). Always check the number of collected tests: `python -m pytest tests --collect-only -q | tail -3`.
Reference run of the whole project's tests:
```text
============================== 32 passed in 6.42s ==============================
```

## 13. Troubleshooting
| Symptom | Fix |
|---|---|
| `scenario bug: '...' not found in shop/x.py` | the replacement text in the catalogue/families does not match the file; edit text or file (whitespace!) |
| generate is slow | it runs real suites; use `--only <part of id>` while developing |
| composition always CONTINUE | testmon DB not built on the checkpoint, or selection not intersected with `tested_ids` |
| `PermissionError` removing temp dirs on Windows | use `rmtree_force`; close editors/AV; retry |
| `git: 'user.name' unknown` | `suite.git()` passes `-c user.name` itself; check `git --version` and PATH |
| Report empty | `run` must finish for **all** approaches (report uses the intersection of scenarios present for every approach) |
| `flaky: true` in a truth file | the scenario or toy test is nondeterministic (time, order); fix it before trusting results |
| Frontend "Could not load data" | copy report JSON into `public/data` or start the API and set `VITE_API_BASE` |
| Node/Vite errors | use Node 22 LTS; delete `node_modules` and `npm install` again |

## 14. Git collaboration
As in Developer 1's guide §16: branches `d2/<topic>`, PR review by D1 for anything in `contracts/` or `experiments/models.py`, `git pull --rebase` before push, tags `contracts-v1`, `policy-frozen`, `v1.0`. Do not commit `experiments/results/`, `experiments/scenarios/` (regenerated, git-ignored) or `frontend/node_modules`. **Commit only your final analysis** (a Markdown copy of the table + notes in `docs/`).

## 15. Week-by-week checklist for Developer 2
| Week | Do | Done when |
|---|---|---|
| 1 | §3 toy repo, §4 models/helpers, first scenario, §11 skeleton on mock JSON, contract freeze, Windows smoke test | toy tests pass; `npm run build` OK; page shows example data |
| 2 | §5–§6 generator + truth + oracle, §8 runner, Git baseline, MockRecoverer | generate + run `--approach git` work; one scenario with the real engine |
| 3 | §7 Baseline B, §10 metrics, families 2,4,5,8 | both baselines run on all scenarios; metrics with denominators |
| 4 | families 6,9,10, `report.py`, frontend on real data | three screens show real data |
| 5 | final run (40–60 scenarios, repeats 3), analysis, optional FreshCtx plan | frozen run, written analysis listing every disagreement |
| 6 | README, demo, limitations | clean-clone run on Windows |

**Acceptance criteria (Developer 2):** `changeguard experiments generate/run/report` work on Windows from a clean clone; 40–60 scenarios, three repeats, no `flaky` or `nondeterministic` entries (or they are listed and explained); every approach scored against the same truth; tables show counts + denominators; baselines never read truth; the dashboard's three screens work from the API and from static JSON; the analysis includes limitations and no universal claims.
