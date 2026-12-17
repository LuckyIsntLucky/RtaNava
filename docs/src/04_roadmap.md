# Eco AI – ChangeGuard: Six-Week Development Roadmap

Companion to the Master Project Guide. Two beginner developers, Windows 10, ₹0 budget, about 3–4 hours per session. **The number of sessions per week is not fixed**, so every week is defined by *outcomes* and *checkpoints*, not days. Rule of thumb for planning: if you only get 2 sessions in a week, finish the **Must** items and move the **Should** items forward (see §8).

Roles: **D1** = Developer 1 (backend/engine, `changeguard/`), **D2** = Developer 2 (experiments, frontend, `experiments/`, `frontend/`).
Priority tags: **Must** (week is not done without it) · **Should** · **Could**.

> Honesty note: the reference repository was built and tested on Linux. Estimates below are planning guesses for beginners, not measurements of how long a beginner takes. Windows has never been run by the author — Week 1 contains the Windows smoke test.

## Dependency map (what can run in parallel)
```
Week 1: D1 hashing/symbols/ledger/Recorder      ║  D2 toy repo, first scenario, frontend on mock JSON
            └──────── freeze contracts v1 (joint, end of week 1) ────────┘
Week 2: D1 attribution (needs Recorder)         ║  D2 generator + truth + runner + Git baseline (uses MockRecoverer)
            └──────── checkpoint 2: ONE real scenario end to end ────────┘
Week 3: D1 test freshness + policy + reason codes ║ D2 testmon baseline + metrics + more scenarios
Week 4: D1 observations R1/R2 + incomplete ledger + API ║ D2 remaining scenarios + frontend on real data
Week 5: D1 bug fixes, FREEZE policy           ║  D2 final run (40–60 scenarios × 3), dashboard, analysis
Week 6: both: integration, docs, demo, limitations
```
D2 is never blocked by D1: until the real engine exists D2 uses `MockRecoverer` (returns example JSON from `contracts/v1/examples/`). D1 is never blocked by D2: D1 tests on a temp copy of the toy repo that D2 delivers in Week 1 (or the copy in the Master Guide's reference repo).

---
## Week 1 — Foundations
| | D1 | D2 |
|---|---|---|
| Must | Repo + venv + pinned installs; `constants.py`, `models.py`, `interfaces.py` drafted with D2; `snapshot.py` (SHA-256, CRLF→LF), `symbols.py`; ledger schema; `Recorder` (read/write/run_tests/untracked); **coverage.py per-test-contexts spike** | Toy repo (10 modules, ~13 tests, one conftest, one JSON data file); `suite.py` helpers; `Scenario`/`Truth` models; first scenario (agent reads `config.py`, edits `cart.py`, tests; developer edits `config.py`); frontend skeleton on example JSON |
| Should | pytest tests for snapshot + symbols | scenario catalogue (list of mutations) |
| Joint | **Contract freeze v1**: models, interfaces, reason codes, `constants.json`, example JSON. **Windows smoke test** (both machines). | |

**Acceptance (Week 1):** (D1) `pytest tests/engine` green; the spike prints, for each toy test, the files it executed (e.g. `test_login` → only `shop/auth.py`) — or the fallback is chosen and written down; (D2) `cd experiments/toy_repo && python -m pytest` shows all tests passing; `npm run build` succeeds and the page shows example data; (joint) both developers ran the Windows smoke test and recorded failures in `docs/windows-notes.md`; `contracts/v1/` committed and tagged `contracts-v1`.
**Risks:** Windows PowerShell policy; coverage contexts (fallback in Master Guide §6); line endings.

## Week 2 — Attribution and first working demonstration
| | D1 | D2 |
|---|---|---|
| Must | BASE/EXPECTED/CURRENT attribution (`attribution.py`); `engine.decide()` v0 that returns CONTINUE/REVALIDATE from file-level changes; CLI `start/record/snapshot/decide` | Scenario generator (families 1,3,7 first), `truth.json` builder, `play.py` (apply agent/external steps), `runner.py`, Git baseline A, `MockRecoverer` |
| Should | overlap / revert detection | `oracle.py` |
| Joint | **Checkpoint 2:** run ONE scenario through the real engine and Git baseline; compare to truth by eye. | |

**Acceptance:** `changeguard experiments generate` creates scenarios + truth; `changeguard experiments run --approach git` writes results; the headline scenario gives REVALIDATE from the engine and shows `shop/config.py` as an *external* change.

## Week 3 — Test freshness and baselines
| | D1 | D2 |
|---|---|---|
| Must | per-test dependencies from coverage (global files handled); `freshness/results.py`; policy v1; all 11 reason codes; `explain.py` | Baseline B (testmon + hash + rules, on a repo copy, intersected with tests the agent ran); `metrics.py`; families 2,4,5,8 |
| Should | `AGENT_EDIT_UNTESTED` as its own code | per-family tables |
| Could | `--level R1` plumbing | |

**Acceptance:** `test_login` is **not** in `tests_to_rerun` when only `pricing.py`-related files changed; metrics print counts **with denominators**; both baselines run on all current scenarios.

## Week 4 — Observation freshness and integration
| | D1 | D2 |
|---|---|---|
| Must | R1 + R2 observation freshness; incomplete-ledger handling (`--late-start`, `mark_untracked`); read-only API (4 endpoints) + API tests | families 6,9,10; `report.py` (summary.json, scenarios/*.json, report.html); frontend connected to real data |
| Should | explanation wording | frontend Decisions and Results screens |
| Joint | **Checkpoint 4:** `uvicorn` + `npm run dev` show a real report. Scope decision: cut list (§8). | |

**Acceptance:** with `VITE_API_BASE` set, all three screens show real data; format-only change at R2 → CONTINUE with `FORMAT_ONLY`; R1 → REVALIDATE (the ablation difference is visible).

## Week 5 — Final experiments
| | D1 | D2 |
|---|---|---|
| Must | fix engine bugs found by scenarios; **freeze policy thresholds** (`MASS_CHANGE_THRESHOLD`) *before* the final run; tag `policy-frozen` | final run: 40–60 scenarios, `--repeats 3`; check determinism and flakiness fields; dashboard; written analysis |
| Should | | FreshCtx comparison **plan or adapter** (never a dependency; skip if not fair/feasible) |
| Could | R3 | chart polish |

**Acceptance:** final report generated from a clean checkout; the analysis lists every disagreement with the oracle; results are described as "consistency with authored scenarios".
**Rule:** after `policy-frozen`, do not edit policy or oracle to improve numbers. Bugs that are real bugs (crash, wrong attribution) may be fixed and the run repeated, with the change logged.

## Week 6 — Finalisation
Both: integration tests on a clean clone (Windows), README, `docs/limitations.md`, demo script (§below), clean up, tag `v1.0`. Acceptance: `python -m pytest tests -q` green on both machines; the demo runs in < 10 minutes with the commands from the README; README states what is NOT proven.

**Demo script (5 steps):** (1) `changeguard start`, record reads/edit/tests; (2) edit `shop/config.py` by hand; (3) `changeguard decide` → REVALIDATE with reasons; (4) `changeguard experiments report` + dashboard Results screen; (5) read the limitations aloud.

---
## 7. Integration checkpoints
| When | Check | Who |
|---|---|---|
| End W1 | contracts frozen, Windows smoke test | both |
| End W2 | 1 scenario real end to end | both |
| End W3 | engine and both baselines on ≥ 25 scenarios | both |
| End W4 | API ↔ frontend; scope-cut decision | both |
| Mid W5 | policy frozen | D1 proposes, both agree |
| End W5 | frozen final run + analysis | D2 runs, D1 reviews |
| End W6 | acceptance checklist in the Integration Guide | both |

## 8. Scope-cut order and triggers
If at a checkpoint a **Must** is more than one session behind, cut the next item, in this order: **1 R3** (never started in the reference build) → **2 chart polish** → **3 FastAPI** (copy `report/*.json` to `frontend/public/data`) → **4 scenario families 9–10** → **5 R2 symbol-level** (keep R1). The core evaluation (families 1–8, baselines A/B, metrics, truth) is never cut.

## 9. Risk register
| Risk | Likelihood | Fallback |
|---|---|---|
| Windows quirks (paths, PowerShell, file locks) | high | smoke test in W1; `rmtree_force`; use cmd.exe if PowerShell blocks scripts |
| coverage contexts unreliable | low (spike passed on Linux) | any Python change ⇒ rerun all recorded tests (documented, untested fallback) |
| testmon instability | medium | run on copies; pin 2.4.2; if broken, B reports "rerun all recorded tests" and the report says so |
| One developer unavailable | medium | contracts + mocks make each half self-contained; pair on integration only |
| Time overrun | medium | §8 |
| Scenario bias | certain | disclosed; report disagreements; never tune oracle after freeze |
