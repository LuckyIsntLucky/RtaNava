# Eco AI – ChangeGuard: Master Project Guide and Complete Project Reference

**Purpose of this file.** It is the single source of truth for the project. You can give it, alone, to any AI assistant (ChatGPT, Claude, …) and the assistant will understand what ChangeGuard is, how it works, what each developer builds, how the pieces connect, how it is tested and evaluated, what is decided and what is optional.

**Companion documents** (all describe the same project and use the same terms):

| File | Audience | Content |
|---|---|---|
| This file | everyone, and any AI assistant | the whole project, contracts, decisions, rules for AI assistants |
| Developer 1 Guide | Developer 1 | implementation manual for the backend and recovery engine |
| Developer 2 Guide | Developer 2 | implementation manual for experiments, baselines, API-facing report, frontend |
| Shared Integration Guide | both | contracts, fixtures, how and when the two halves are connected |
| Six-Week Development Roadmap | both | week-by-week plan, milestones, acceptance criteria, scope cuts |

---

## 0. Read this first: what is real and what is not

This guide is accompanied by a **reference repository** (`eco-ai-changeguard/`) that was built and tested while the guides were written. Facts about it:

* It was run on **Linux** (Python 3.12.3, Node 22, git 2.43). **It has NOT been run on Windows 10.** Every Windows command in these documents is standard but unverified by the author. Week 1 contains a **Windows smoke test** (§9.4) whose purpose is to find Windows problems early. If it fails, treat that as the first bug to fix.
* All numbers quoted in this guide (32 project tests pass, 41 scenarios, the result table in §7.9) come from real runs of that reference repository on Linux. They are **not** predictions about the developers' own implementation.
* The experiment scenarios and the oracle are **authored by us**. The results show agreement with *our* scenario rules. They do not show ChangeGuard is better than other tools in the real world (§7.10).
* The reference repository is an **answer key and a worked example**, not a substitute for the developers' own work. The developers write their own code following the guides; the reference code is what the guides' code listings are taken from.
* Nothing was run against FreshCtx, Totem, StateWise, TDAD or any real AI agent. The FreshCtx comparison is a *plan* (§7.8), not a result.

---

## 1. Project overview

### 1.1 Name and one-sentence purpose
**Eco AI – ChangeGuard: Agent-Aware Recovery after Interruptions.** ChangeGuard is a recovery layer that sits between an interrupted AI coding agent and its repository. When the agent resumes, ChangeGuard says **CONTINUE**, **REVALIDATE** or **ESCALATE**, and explains why with reason codes.

### 1.2 The problem
An AI coding agent reads files, edits files, runs tests, and decides things based on what it saw. Then it is interrupted (session ended, process crashed). While it is away, a human changes the repository. When the agent resumes it may:

* rely on **outdated observations** ("`pricing.py` has function `price`, I know how it works"),
* reuse **stale test results** ("tests passed" — but they ran against code that has since changed),
* **conflict** with the human's changes, or **overwrite** them,
* continue although its **activity history is incomplete** (it did things nobody recorded).

Example: the agent reads `cart.py` and `pricing.py`, edits `cart.py`, runs tests (all pass), and is interrupted. A developer edits `pricing.py`. On resume the agent still "knows" `pricing.py` and still believes its tests passed.

### 1.3 Why it matters
Silent reuse of stale context produces wrong code that *looks* verified. Git tells you *that* files changed, not *which of the agent's beliefs became unreliable*. Test-selection tools (pytest-testmon) tell you which tests to rerun, not whether the agent's *reads* or *edits* are affected, nor whether the *agent itself* made the change.

### 1.4 The solution, end to end
1. The agent (or a script acting for it) performs file reads, file writes and test runs **through a recording interface** (the Recorder). ChangeGuard stores them in a SQLite **activity ledger**, plus hash snapshots and per-test file dependencies.
2. The agent is interrupted. Time passes. Files may change.
3. On resume, ChangeGuard compares three states: **BASE** (repo when the run started), **EXPECTED** (BASE plus the agent's recorded writes) and **CURRENT** (disk now).
4. It attributes each difference, checks which recorded observations and test results are now stale, applies a deterministic **policy**, and prints a decision with reason codes and an explanation.

### 1.4a What it does and does not do
| Does | Does NOT |
|---|---|
| Record agent reads/edits/test runs that go through its interface | Build or run an AI coding agent |
| Detect file changes by SHA-256 (line endings normalised) | Prove *who* changed a file from hashes alone |
| Classify changes as agent / external / unknown *under stated rules* | Claim universal automatic attribution |
| Find stale observations (file level R1, Python symbol level R2) | Analyse non-Python files at symbol level; see non-Python deps via coverage (blind spot, §7.10) |
| Find stale test results using coverage.py per-test contexts | Run tests selected by a model/LLM |
| Make deterministic, rule-based decisions, no LLM, no network | Use any paid API or hosted service |
| Show everything in a CLI, a read-only API and a read-only dashboard | Edit the repository or resume the agent for you |

### 1.5 Position relative to existing work (do not overclaim)
FreshCtx already offers evidence freshness, dependency tracking, selective invalidation and policy-based revalidation. Totem, StateWise, pytest-testmon, Ekstazi, TDAD and SWE-Shift/SWE-Touch are related. **We do not claim to have invented evidence freshness, to be first to detect stale agent context, that others cannot detect changed files, or that no other tool has recovery policies.** Our *potential engineering contribution* is the specific **combination** of: (1) recording agent activity for recovery, (2) distinguishing agent / external / unknown changes where observable, (3) tracking observation **and** test-result freshness, (4) explainable CONTINUE/REVALIDATE/ESCALATE decisions, (5) evaluating recovery quality against simpler baselines. It is not a proven breakthrough and not established superiority.

---

## 2. Architecture

### 2.1 Components

```
                       ┌────────────────────────── Developer 1 (changeguard/) ──────────────────────────┐
 scripted / real agent │                                                                                  │
   (or CLI `record`)   │  Recorder ──► Ledger (SQLite)         snapshot.py   (SHA-256 + AST hashes)       │
        │              │     │            ▲  ▲                  symbols.py   (AST symbol hashes)          │
        ▼              │     │            │  │                  testdeps.py  (pytest-cov contexts)        │
   read_file           │     └─ run_tests─┘  │                                                            │
   write_file          │                     │                                                            │
   run_tests           │   RecoveryInput ──► engine.ChangeGuardRecoverer.decide()                         │
   mark_untracked      │        │               ├─ attribution.py   (BASE→EXPECTED→CURRENT, overlap/revert)│
                       │        │               ├─ freshness/observations.py (R1/R2)                       │
                       │        │               ├─ freshness/results.py      (test-result freshness)       │
                       │        │               ├─ policy.py        (rules → decision + reason codes)      │
                       │        │               └─ explain.py       (human-readable text)                  │
                       │        ▼                                                                         │
                       │     Decision (JSON)      cli.py (Typer)    api/app.py (FastAPI, read-only)       │
                       └──────────┬───────────────────────────────────────────────────────────────────────┘
                                  │  SHARED CONTRACT: changeguard/models.py, interfaces.py, contracts/v1/
                       ┌──────────▼────────────────────── Developer 2 (experiments/, frontend/) ──────────┐
                       │ toy_repo ─► generator (families, catalogue) ─► scenario.json + truth.json        │
                       │ runner: builds each scenario, runs approaches via Recoverer.decide()              │
                       │   baselines: A git · B composition (git+hash+testmon)   C = Dev 1's engine         │
                       │ oracle.py ─► metrics.py ─► report.py ─► summary.json, scenarios/*.json, report.html│
                       │ frontend (React+Vite, plain CSS): 3 screens reading the API or static JSON        │
                       └──────────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Data flow of one recovery

```
 START            agent works through Recorder                    interruption          RESUME
  │                       │                                            │                   │
  ▼                       ▼                                            ▼                   ▼
BASE snapshot ──► events: READ/WRITE/TEST_RUN ─► EXPECTED = BASE + recorded writes     CURRENT = disk now
  (hashes)         test_results + test_deps (coverage contexts)                              │
                                                                                            ▼
        ┌─────────────────────────────── decide(RecoveryInput) ────────────────────────────────┐
        │ 1 attribution: BASE→EXPECTED = "agent" (phase agent)                                   │
        │                EXPECTED→CURRENT = "external" (ledger complete) or "unknown" (incomplete)│
        │ 2 conflicts:   external change on a symbol the agent edited = overlap; restored = revert│
        │ 3 observations: each READ is fresh/stale (R1 file hash, R2 symbol AST hash)            │
        │ 4 test results: stale if a file the test executed changed outside the agent's writes   │
        │                 or the agent edited a file after the tests that cover it ran           │
        │ 5 policy → decision + reasons + tests_to_rerun + reread_files → explanation            │
        └────────────────────────────────────────────────────────────────────────────────────────┘
```

### 2.3 The three states and attribution (core idea)
* **BASE**: snapshot at run start. **EXPECTED**: BASE + the agent's *recorded* writes. **CURRENT**: disk at resume.
* BASE→EXPECTED differences: `actor=agent`, `phase=agent`.
* EXPECTED→CURRENT differences: `phase=interruption`; `actor=external` if the ledger is complete, `unknown` if it is incomplete (a late start or `mark_untracked`).
* **Hashes cannot prove who changed a file.** The labels mean "not made through the recorded agent-write interface." If an agent bypasses the interface silently, ChangeGuard sees an "external" change — this limitation is measured (scenario `06_unobserved_silent`) and must always be stated.

### 2.4 Technology
| Item | Version used (pinned) | Why |
|---|---|---|
| Python | 3.12 (tested 3.12.3) | everything |
| pytest / pytest-cov / coverage | 9.2.0 / 7.1.0 / 7.18.0 | tests; coverage *dynamic contexts* give per-test file execution |
| pytest-testmon | 2.4.2 | Baseline B only |
| Pydantic | 2.14.4 | shared data models and JSON Schema |
| Typer (+ click) | 0.29.3 (8.5.1) | CLI |
| FastAPI / Uvicorn / httpx | 0.168.1 / 0.57.0 / 0.29.0 | read-only API; httpx for API tests |
| SQLite, hashlib, ast, pathlib, subprocess | stdlib | ledger, hashing, symbols, files, running pytest |
| Node.js LTS + React 18.3.1 + Vite 5.4.11 + plain CSS | Node 22 tested | dashboard |

Everything is free and local. No LLM, no network at runtime. (`pip install` and `npm install` need internet once.)

### 2.5 Database design (SQLite, `.changeguard/ledger.db` inside the repo being watched)
| Table | Columns (main) | Meaning |
|---|---|---|
| `runs` | run_id PK, repo_path, created_at, ledger_complete, incomplete_note | one agent run |
| `events` | seq PK, run_id, kind, ts, path, symbols(JSON), hash_before, hash_after, data(JSON) | ordered log: START, READ, WRITE, TEST_RUN, UNTRACKED, INTERRUPT, DECISION |
| `snapshots` | run_id, label, manifest(JSON) | "base" snapshot: path → {sha, ast} |
| `blobs` | sha PK, content | Python file contents by hash, so symbols can be compared later |
| `test_results` | run_id, seq, test_id, outcome | outcome of each test in each recorded run |
| `test_deps` | run_id, seq, test_id, file, is_global | files each test executed; `is_global` = executed only at import time |
| `decisions` | run_id, created_at, approach, decision JSON | every decision made |

### 2.6 CLI architecture (Typer, entry point `changeguard`)
`changeguard start [--late-start]` · `record read PATH [--symbol/-s NAME]…` · `record edit PATH` · `record test [NODEID…]` · `record untracked [--note]` · `snapshot [--label]` · `decide [--level R1|R2] [--json]` · `explain` · `experiments generate | run --approach {git,composition,changeguard,changeguard-r1,all} | report`.
(The brief proposed `changeguard snapshot/record/decide/explain/experiments …`; the syntax was refined, nothing removed.)

### 2.7 API architecture (FastAPI, read-only)
The API only serves JSON produced by `changeguard experiments report`; it never writes and never touches the repository or ledger.

| Endpoint | Returns | Schema |
|---|---|---|
| `GET /api/health` | `{status, schema_version, report_present}` | – |
| `GET /api/scenarios` | list of `ScenarioSummary` | `contracts/v1/schemas/ScenarioSummary.schema.json` |
| `GET /api/scenarios/{sid}` | `ScenarioDetail` (timeline, truth, outcomes, decisions per approach) | `ScenarioDetail.schema.json` |
| `GET /api/experiments/summary` | `ExperimentSummary` | `ExperimentSummary.schema.json` |

*Decision log note:* an earlier draft had a longer endpoint list; it was simplified to these four because the three screens need nothing else (and static JSON files with the same names are the FastAPI-cut fallback).

### 2.8 Frontend architecture
React 18 + Vite + plain CSS, three screens in one page: **Timeline** (events + ground-truth changes), **Decisions** (per-approach decision cards with reason codes, re-read / re-run lists), **Results** (metric table with counts and denominators, per-family table, honesty notes). `src/api.js` reads the API when `VITE_API_BASE` is set, otherwise static files under `public/data/`. Fallback: `report.html` generated by Python.

### 2.9 Recovery decision workflow (policy, exact)
```
ESCALATE    ledger incomplete AND at least one non-format-only change during the interruption  -> LEDGER_INCOMPLETE
            external change overlaps (same symbol of) a file the agent edited                  -> EDIT_OVERLAP
            external change restored a file the agent edited to its BASE content               -> EDIT_REVERTED
            more than MASS_CHANGE_THRESHOLD (=5) files changed during the interruption         -> MASS_CHANGE
REVALIDATE  a recorded observation is stale (symbol R2 / file R1)                              -> OBS_SYMBOL_CHANGED / OBS_FILE_CHANGED
            a recorded test result is stale because a file it executed changed outside the
            agent's writes                                                                     -> TEST_DEP_CHANGED
            the agent edited a Python file and no later test run executed it                   -> AGENT_EDIT_UNTESTED
CONTINUE    none of the above                                                                  -> NO_RELEVANT_CHANGE
informational (never change the decision alone): FORMAT_ONLY, NEW_OR_DELETED_FILE
```
All applicable reasons are reported; the decision is the most cautious applicable one. The threshold lives in `contracts/v1/constants.json`. **It must be frozen before the final experiment (Week 5).**

---

## 3. Features (purpose · inputs · outputs · dependencies · interactions)

| # | Feature | Module | Purpose | Input → Output | Depends on / feeds |
|---|---|---|---|---|---|
| A | Activity ledger | `ledger/db.py`, `recorder.py` | durable record of what the agent read, wrote and tested | Recorder calls → SQLite rows | feeds attribution, freshness; read via `LedgerReader` |
| B | Snapshots & change detection | `snapshot.py` | hash every tracked file (SHA-256, CRLF→LF; AST hash for `.py`), diff two snapshots | repo folder → `Snapshot`; two snapshots → {path: added/modified/deleted} | feeds attribution |
| C | Attribution | `attribution.py` | BASE/EXPECTED/CURRENT → `Change` objects with actor & phase; overlap and revert detection | ledger + snapshots + disk → `list[Change]` | needs A,B; feeds policy |
| D1 | Observation freshness R1 | `freshness/observations.py` | read file hash ≠ current hash ⇒ stale (`OBS_FILE_CHANGED`) | READ events + changes → `Evidence` | |
| D2 | Observation freshness R2 | same + `symbols.py` | compare AST hash of the symbols the agent relied on; ignore comments/whitespace/docstrings (`OBS_SYMBOL_CHANGED`; format-only ⇒ fresh) | | Python only; R3 (one-hop dependencies) optional, **not implemented** |
| E | Test-result freshness | `testdeps.py`, `freshness/results.py` | stale if a file the test executed changed outside agent writes, or the agent edited a covered file after the run | test_deps + changes → `Evidence`, tests to rerun | coverage contexts; blind to non-Python files; "global" files (import-time only) count as a dependency of every test |
| F | Recovery policy | `policy.py` | deterministic rules → decision | changes + evidence → `Decision` | |
| G | Explanations | `explain.py` | readable text: decision, reasons with files/evidence/changes, next steps | `Decision` → text | |
| H | CLI | `cli.py`, `experiments/cli.py` | primary interface | | |
| I | Dashboard | `frontend/` | read-only view of timeline, decisions, results | JSON → UI | needs report JSON |
| J | Evaluation | `experiments/` | scenarios, truth, baselines, metrics | | uses `Recoverer.decide()` only |

### 3.1 Reason codes (contract, frozen)
| Code | Meaning | Level |
|---|---|---|
| `OBS_FILE_CHANGED` | an observed file changed (R1) | REVALIDATE |
| `OBS_SYMBOL_CHANGED` | an observed symbol changed (R2) | REVALIDATE |
| `TEST_DEP_CHANGED` | a recorded test executed a file that changed outside the agent's recorded work | REVALIDATE |
| `AGENT_EDIT_UNTESTED` | agent edited Python code that no later test run executed (own code, distinct from the above) | REVALIDATE |
| `EDIT_OVERLAP` | external change touches what the agent edited | ESCALATE |
| `EDIT_REVERTED` | external change restored the file to its original content | ESCALATE |
| `LEDGER_INCOMPLETE` | recording was late or flagged incomplete and relevant changes exist | ESCALATE |
| `MASS_CHANGE` | more than 5 changed files | ESCALATE |
| `FORMAT_ONLY` | only formatting/comments changed (ignored) | info |
| `NEW_OR_DELETED_FILE` | file added/deleted | info |
| `NO_RELEVANT_CHANGE` | nothing relevant | CONTINUE |

---

## 4. Who builds what

### 4.1 Developer 1 — backend and recovery engine (`changeguard/`, `tests/engine/`)
Builds: `constants.py`, `models.py`, `interfaces.py` (shared, co-owned), `snapshot.py`, `symbols.py`, `ledger/db.py`, `recorder.py`, `testdeps.py`, `pytest_plugin.py`, `attribution.py`, `freshness/*`, `policy.py`, `explain.py`, `engine.py`, `cli.py` (core commands), `api/app.py`, `export_contracts.py`, `tests/engine/`.
Needs from Developer 2: nothing to start; later the report JSON for the API (or the example files from `contracts/v1/examples/`).
Delivers to Developer 2: `Recoverer.decide()` (the engine), `Recorder` (to replay agent steps), the pytest plugin, schemas/examples.
**Detail: Developer 1 Guide.**

### 4.2 Developer 2 — experiments, baselines, frontend (`experiments/`, `frontend/`, `tests/experiments/`)
Builds: `toy_repo/`, `suite.py`, `models.py`, `generator/*` (catalogue, families, play, truth, build), `baselines/*`, `oracle.py`, `runner.py`, `metrics.py`, `report.py`, `cli.py` (experiments sub-app), `frontend/`, `tests/experiments/`, and Week-6 README/demo.
Needs from Developer 1: the `Recoverer` and `Recorder` interfaces (agreed Week 1, mocked until real code exists), the pytest plugin and `Decision` model.
Delivers to Developer 1: `summary.json`/scenario JSON for the API, scenarios that expose engine bugs.
**Detail: Developer 2 Guide.**

### 4.3 Independence
| Dev 2 can start with… | Dev 1 can start with… |
|---|---|
| a `MockRecoverer` returning fixed `Decision` JSON from `contracts/v1/examples/` | pure functions: hashing, symbols, snapshots — no experiment code needed |
| the toy repo and generator (no engine at all) | the toy repo copied into a temp folder (given in Week 1) |
| the frontend on example JSON | unit tests on hand-made repos |

### 4.4 Shared contracts (frozen at end of Week 1, version `v1`)
`changeguard/models.py` (Pydantic: `FileEntry, Snapshot, Change, Evidence, Reason, Decision, RecoveryInput, TimelineEvent`), `changeguard/interfaces.py` (`Recoverer`, `LedgerReader`, `RecorderLike`), `changeguard/constants.py` + `contracts/v1/constants.json`, `experiments/models.py` (`Scenario, Truth, ApproachResult, Outcome, ScenarioSummary, ScenarioDetail, ExperimentSummary`), JSON Schemas in `contracts/v1/schemas/`, examples in `contracts/v1/examples/`. Changing any of them needs **both** developers and a version note (see the Shared Integration Guide).

### 4.5 Interfaces (exact)
```python
class Recoverer(Protocol):
    name: str
    def decide(self, inp: RecoveryInput) -> Decision: ...

class LedgerReader(Protocol):          # raw facts; Baseline B uses it, the engine implements it
    def read_files(self, run_id) -> dict[str, str]: ...             # path -> hash at read time
    def agent_written_files(self, run_id) -> dict[str, str|None]: ... # path -> hash after last agent write
    def tested_ids(self, run_id) -> list[str]: ...                  # test node ids with a recorded result

class RecorderLike(Protocol):          # what a scripted agent calls
    def read_file(self, path, symbols=None) -> str: ...
    def write_file(self, path, content) -> None: ...
    def run_tests(self, tests=None) -> dict[str, str]: ...
    def mark_untracked(self, note="") -> None: ...
```
`RecoveryInput = {repo_path, ledger_path, run_id, base_commit, checkpoint_commit}`. An approach may look **only** at this input and the repo folder. `truth.json` is never accessible to an approach (a test enforces that baseline modules never mention the oracle or truth).

### 4.6 Concrete JSON example (a real REVALIDATE decision, abridged)
```json
{
  "schema_version": "1.0", "approach": "changeguard", "decision": "REVALIDATE", "ledger_complete": true,
  "reasons": [
    {"code": "OBS_SYMBOL_CHANGED", "files": ["shop/config.py"],
     "message": "Observation shop/config.py::* is stale: shop/config.py changed externally (symbols: tax_rate)."},
    {"code": "TEST_DEP_CHANGED", "files": ["shop/config.py"],
     "message": "2 recorded test result(s) were executed against files that changed outside the agent's recorded work ..."}
  ],
  "tests_to_rerun": ["tests/test_cart.py::test_total", "tests/test_pricing.py::test_price_includes_tax"],
  "rerun_all": false, "reread_files": ["shop/config.py"]
}
```
Full examples: `contracts/v1/examples/decision_{continue,revalidate,escalate}.json`, `scenario_detail.json`, `experiment_summary.json`, `scenarios_index.json`.

---

## 5. Evaluation design

### 5.1 Approaches (same scenarios, same truth)
* **Baseline A – Git:** no diff vs the checkpoint commit → CONTINUE; a changed file that the agent also changed (per git) → ESCALATE; otherwise REVALIDATE with a **full** test run.
* **Baseline B – Composition:** no diff → CONTINUE; hash of an agent-edited file differs from its record → ESCALATE; a previously read file's hash differs → REVALIDATE (re-read); pytest-testmon selects tests the agent had run → REVALIDATE (rerun those); otherwise CONTINUE. Uses raw ledger facts via `LedgerReader`, no attribution, no symbols, no coverage contexts. Implementation notes found by experiment: `testmon --collect-only` *modifies* `.testmondata`, so B runs on a per-approach **copy**; testmon also selects tests it has never seen, so B's selection is **intersected with the tests the agent actually ran**.
* **Approach C – ChangeGuard:** the engine. Reported at two levels: R2 (`changeguard`) and the R1 ablation (`changeguard-r1`).

### 5.2 Scenario design
Controlled toy repo `experiments/toy_repo/` (`shop/` library with 10 modules, 13 tests). **Ten families**, 41 scenarios (target 40–60) generated deterministically (no randomness):
1 read_changed (8) · 2 untested_edit (3) · 3 test_dep_changed (8, includes a fixture change, an import-time global constant and a JSON data file) · 4 overlap (4) · 5 revert_dup (3) · 6 unobserved (2: flagged and silent) · 7 irrelevant (5, incl. a no-change control) · 8 new_deleted (3) · 9 multi (3: 6, 2, 5 changes) · 10 incomplete_ledger (2, late start).
Attribution-irrelevant scenarios (family 7, many in 1/3/8) exist so that the evaluation is not built only from cases where ChangeGuard's extra information matters.

### 5.3 Ground truth (`truth.json`, one per scenario)
Generated from the scenario recipe plus a **mutation catalogue** (`generator/catalogue.py`): every external edit declares the symbols it really changes and the tests it semantically affects. Truth contains: real changes with actor (known from the recipe), full-suite outcomes at start and end run twice each (flakiness check), observations invalidated, stale tests (declared effect ∩ tests the agent recorded), untested edits, overlap/revert facts, and the **expected decision** from a fixed **oracle** (§2.9 semantics written as code in `experiments/oracle.py`). Explanation correctness: required any-of reason-code groups must appear, and codes outside the allowed set count as unsupported.
**Truth measures consistency with controlled scenario semantics (our rules), not universal real-world truth.**

### 5.4 Metrics (counts and denominators always reported)
1 wrong-CONTINUE (primary; denominator = scenarios where oracle ≠ CONTINUE) · 2 overwrites of developer edits (a pending agent write to a file with a semantic external change, not ESCALATED and not re-read; denominator = such resume writes) · 3 missed stale tests · 4 test-selection recall (= 1 − missed/stale) · 5 tests rerun and wall-clock · 6 unnecessary caution (decision more cautious than oracle; denominator = scenarios where oracle ≠ ESCALATE) · 7 attribution accuracy (ChangeGuard only) · 8 observation precision/recall (explicit reads only) · 9 explanation correctness (ChangeGuard only) · 10 ChangeGuard overhead (coverage run vs plain run, decide latency). Zero errors in a small experiment is **not** proof of safety.

### 5.5 FreshCtx comparison scope
Optional and **never a dependency**. Plan (Week 5, only if time): read FreshCtx's public docs, map its policy outcomes onto CONTINUE/REVALIDATE/ESCALATE, write an adapter implementing `Recoverer` that is *skipped when FreshCtx is not installed*, run on the same scenarios, and report only what the adapter can truthfully express. If an adapter cannot be written fairly in ≤ 1 session, report a feature comparison table instead and say so. **Not done in the reference build; no FreshCtx results exist.**

### 5.6 Results observed in the reference run (Linux, 41 scenarios, 3 repeats)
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

Reading these honestly:
* The oracle encodes ChangeGuard's own safety semantics (e.g. that a disjoint external edit to an agent-edited file needs REVALIDATE, and that late-start runs escalate). Agreement with it is partly by construction. The *meaningful* parts are the failures and the cost trade-off.
* Where ChangeGuard disagreed with the oracle: `03_test_dep_changed_loyalty_json` (**wrong CONTINUE**: coverage.py cannot see `loyalty.json`; a documented blind spot) and `06_unobserved_silent` (REVALIDATE instead of ESCALATE: a silent agent edit looks external — attribution cannot detect bypass).
* Composition reran fewer tests (53 vs 104) but missed more stale ones (11/67 vs 1/67) and gave 8 wrong CONTINUEs; the cost saving comes with a safety cost in these scenarios.
* 4 ChangeGuard explanation mismatches (37/41 ok): the loyalty case, the silent case, and two where extra reasons (e.g. `AGENT_EDIT_UNTESTED`, `OBS_SYMBOL_CHANGED` after a revert) are arguably correct but not allowed by the authored oracle. They were **not** tuned away.
* All overwrites 0/3 for every approach: the denominator is too small to say anything.
* Recording overhead: coverage test run ≈ 0.40 s vs ≈ 0.33 s plain (toy suite of 13 tests); decide ≈ 7 ms median. These numbers do not generalise to real projects.

### 5.7 Known limitations
Authored scenarios and oracle (bias risk); toy repo only; scripted agent, not a real agent; attribution only distinguishes "through the interface" vs "not"; non-Python files invisible to coverage; file-level test dependencies (a test is flagged if any executed file changed, even an unrelated function: `test_base_price` is flagged when `discount` changes); R3 not implemented, so a changed callee of an observed function is not detected at the symbol level; Linux-only verification; tiny denominators for some metrics; no real-world user study.

---

## 6. Six-week roadmap (summary; details in the Roadmap document)
| Week | Dev 1 | Dev 2 | Integration checkpoint |
|---|---|---|---|
| 1 Foundations | repo, env, models, hashing, ledger schema, Recorder, early **coverage spike** | toy repo, tests, first scenario, frontend skeleton on mock JSON | **freeze contracts v1**, Windows smoke test |
| 2 Attribution & first demo | BASE/EXPECTED/CURRENT attribution, snapshot compare | generator, truth, runner, Git baseline | one end-to-end scenario with the real engine |
| 3 Test freshness & baselines | coverage dependency extraction, policy v1, reason codes | testmon baseline, metrics, more scenarios | engine decides all Week-3 scenarios |
| 4 Observation freshness & integration | R1+R2, incomplete ledger, read-only API | remaining scenarios, frontend on real data | API ↔ frontend connected |
| 5 Final experiments | bug fixes, **freeze thresholds** | 40–60 scenarios × 3 repeats, dashboard, analysis | frozen run |
| 6 Finalisation | tests, docs, demo | README, demo, honest limitations | acceptance checklist |

**Scope-cut order** (if time runs short): R3 → chart polish → FastAPI (serve static JSON) → scenario families 9–10 → R2. Never cut the core evaluation.
**Technical risks and fallbacks:** coverage contexts unreliable → planned fallback (NOT implemented or tested; the spike passed so it was never needed): treat every recorded test as depending on every Python file in the repo, i.e. any Python change ⇒ rerun all recorded tests, and document the loss of precision; testmon instability → run it on a copy and fall back to reporting "selected = all recorded tests" with a note; Windows path/line-ending issues → posix relative paths and CRLF→LF normalisation are already in the design; React too slow → `report.html`.

---

## 7. Setup and execution reference (Windows 10)
### 7.1 Software
| Tool | Version | Source |
|---|---|---|
| Python | 3.12.x (64-bit) | https://www.python.org/downloads/windows/ — tick "Add python.exe to PATH" |
| Git for Windows | latest | https://git-scm.com/download/win |
| Node.js LTS | 22.x (the pinned Vite 5.4.11 supports Node 18, 20 and 22; tested here with Node 22) | https://nodejs.org |
| VS Code (optional) | latest | https://code.visualstudio.com |

### 7.2 Environment (PowerShell, from the repository root)
```powershell
git config --global core.autocrlf false        # recommended; ChangeGuard normalises CRLF anyway
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1                     # if blocked: Set-ExecutionPolicy -Scope Process Bypass
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
changeguard --help
```
(cmd.exe: `.venv\Scripts\activate.bat`.) **Always use the venv's Python**: in the reference build a global Python without pytest-cov broke the coverage run with a confusing usage error.

### 7.3 Run commands
```powershell
python -m pytest tests -q                          # all project tests (32 in the reference build)
changeguard experiments generate                   # writes experiments/scenarios/*/{scenario,truth}.json
changeguard experiments run --approach all --repeats 3
changeguard experiments report                     # writes experiments/results/report/
python -m changeguard.export_contracts --examples  # refresh schemas and examples
uvicorn changeguard.api.app:app --port 8000        # API
cd frontend; npm install; npm run dev              # dashboard at http://localhost:5173
```
Frontend data: set `VITE_API_BASE=http://127.0.0.1:8000` (PowerShell: `$env:VITE_API_BASE="http://127.0.0.1:8000"`) or copy `experiments/results/report/*` into `frontend/public/data/`. A full generate+run took about 4 minutes on the Linux reference machine; Windows will probably be slower (antivirus).

### 7.4 Windows smoke test (run in Week 1, expect to fix things)
1. `python -m pytest tests -q` → all pass. 2. `changeguard experiments generate --only 01_read_changed_tax_rate` → "generated 1 scenarios". 3. `changeguard experiments run --approach all --only 01_read_changed_tax_rate --repeats 1`. 4. `changeguard experiments report`. Typical Windows failures: PowerShell script policy, `PermissionError` deleting `.git` files (handled by `rmtree_force`), long paths, antivirus locking SQLite files, CRLF in test fixtures.

### 7.5 Structure
```
eco-ai-changeguard/
  README.md  requirements.txt  pyproject.toml
  contracts/v1/{constants.json, schemas/, examples/}
  changeguard/        (Dev 1)  models.py interfaces.py constants.py snapshot.py symbols.py recorder.py testdeps.py
                       attribution.py policy.py explain.py engine.py cli.py pytest_plugin.py export_contracts.py
                       ledger/db.py  freshness/{observations,results}.py  api/app.py
  experiments/        (Dev 2)  models.py suite.py oracle.py runner.py metrics.py report.py cli.py
                       toy_repo/  generator/{catalogue,families,play,truth,build}.py  baselines/  scenarios/  results/
  frontend/           (Dev 2)  src/{App.jsx,api.js,main.jsx,styles.css}  public/data/
  tests/{engine,experiments,integration}/
  docs/
```
Brief's structure was kept; additions: `contracts/v1/constants.json`, `experiments/{models,suite}.py`, `generator/{catalogue,families,play,truth,build}.py`, `docs/`.
`freshness/tests.py` from the brief was renamed `freshness/results.py` because pytest would collect a module named `tests.py`.

---

## 8. Decision log and project status
### 8.1 Finalised (do not change without discussion and a written reason)
Central idea (agent-aware recovery); three decisions and their meanings; reason-code list; BASE/EXPECTED/CURRENT model; attribution rule and its honesty statement; deterministic policy with threshold 5 in `constants.json`; SQLite ledger; SHA-256 with CRLF normalisation; coverage.py contexts for test dependencies; scripted agent first; Baselines A/B definitions; oracle semantics; per-scenario `truth.json` never visible to approaches; the 10 metrics with denominators; Python 3.12 + the pinned dependency set; CLI + read-only dashboard; no LLM, no paid service; the four-endpoint API.
### 8.2 Optional
FreshCtx adapter; R3 one-hop analysis; CI on `windows-latest`; chart polish; extra scenario families; `--level R1` ablation reporting (implemented).
### 8.3 Deferred
Real agent integration (Claude Agent SDK / OpenHands hooks); multi-language symbol analysis; watching non-Python dependencies; git-based automatic attribution of commits; multi-repo runs.
### 8.4 Explicitly excluded
Building a full coding agent; LLM-based decisions or explanations; hosted infrastructure; any novelty-over-FreshCtx claim; claiming universal safety or attribution.
### 8.5 Technical findings that shaped the design (all observed in the reference build)
1. coverage contexts work per test (`tests/x.py::test|run`), import-time lines fall in context `''` → treated as **global** dependencies. 2. testmon selects only affected tests, ignores comment-only edits, and `--collect-only -q` lists the selection but mutates its database → per-approach copies. 3. coverage.py cannot see JSON/data files → documented blind spot. 4. `PYTHONDONTWRITEBYTECODE=1` is required for subprocess runs, because a file rewritten within the same second can be served from a stale `.pyc`. 5. pytest-cov must come from the project venv. 6. `starlette.testclient` emits a deprecation warning about httpx; harmless (tests run with `-W ignore` in the reference build); do not upgrade pins mid-project.
### 8.6 Not done in the reference build
Windows verification; FreshCtx adapter; R3; CI file; a real-agent demo; the Windows-specific parts of the guides' commands are unexecuted.

---

## 9. How an AI Assistant Should Work on This Project

If you are an AI assistant reading this file, follow these rules.

1. **Understand first.** Read this whole guide before suggesting anything. Summarise to yourself: purpose, BASE/EXPECTED/CURRENT, the three decisions, the 11 reason codes, the two baselines, the oracle, the contracts.
2. **Do not redesign or replace ChangeGuard.** No new project direction, no new competitor research unless asked, no "better architecture". The idea is final.
3. **Do not change finalised decisions (§8.1) without explaining why** in plain language, naming the cost, and asking the developers to confirm.
4. **Decide whose task it is.** Anything under `changeguard/`, `tests/engine/` → Developer 1. Anything under `experiments/`, `frontend/`, `tests/experiments/` → Developer 2. Shared: `changeguard/models.py`, `interfaces.py`, `constants.py`, `experiments/models.py`, `contracts/`. Say which developer the task belongs to.
5. **Check the other developer's side before touching a shared interface.** List what depends on it (see §4.4–4.5 and the Shared Integration Guide), what would break, and propose a versioned change plus updated schemas/examples/tests.
6. **Respect the contracts.** Same field names, enums, reason codes, JSON shapes. If a change is unavoidable, regenerate schemas (`python -m changeguard.export_contracts --examples`) — the test `test_schema_files_are_current` will fail otherwise.
7. **Do not edit the other developer's modules unnecessarily.** Prefer a mock, an adapter or an issue note over a cross-boundary edit.
8. **The project's own files are the source of truth.** If the developers paste code, errors or outputs, use them over anything in this guide; if they conflict, say so.
9. **Never invent** completed features, test results, benchmark numbers or "it works on Windows". Say "I have not run this" when you have not. Numbers in this guide come from the reference build and must be labelled as such.
10. **Explain simply.** Both developers are beginners: define a term before using it, explain *why*, keep steps small.
11. **Give exact Windows commands and a verification step** (what to run, what output to expect). Use PowerShell and the project venv.
12. **State dependencies and integration effects before suggesting a change:** which files, which tests, which JSON, which developer.
13. **Honesty rules for claims:** never claim novelty over FreshCtx/Totem/StateWise/testmon; never claim universal attribution or universal safety; always report counts with denominators; remind that the oracle is authored.
14. **Scope control.** If asked for something outside §8.1–8.3, say it is scope expansion and point to the scope-cut order (R3 → chart polish → FastAPI → families 9–10 → R2). Do not remove the core evaluation.
15. **Small, tested steps.** Prefer changes that keep `python -m pytest tests -q` green; add a test with every behaviour change.

---

## 10. Glossary
**Agent** an AI coding assistant (here: scripted). **Ledger** SQLite activity record. **Observation** a file (and optionally symbols) the agent read. **Evidence** an observation or a test result whose freshness is judged. **Stale/fresh** evidence that may/may not still be valid. **Symbol** function, class, method, simple top-level assignment, or `<module>`. **Format-only** change with identical AST (comments, whitespace, docstrings). **Global dependency** file executed only at import time, treated as a dependency of every test. **Checkpoint** git commit of the agent's work at interruption (used by Baseline A/B). **Oracle** the fixed rule set producing the expected decision. **Mutation catalogue** list of external edits with declared semantic effects.
