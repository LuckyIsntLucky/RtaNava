# Shared contract change proposal: Developer 1 to Developer 2

**Status:** For Developer 2 review and agreement. D1 has not edited shared contract files yet.

## Why we need this change

The audits found two honesty gaps and one Windows bug in the current contract:

1. `Actor = "external"` claims more than the evidence proves. A hash only shows that a file changed without going through the Recorder. It cannot prove who changed it.
2. New files that pytest or Python load automatically (for example a root `conftest.py`) can make recorded tests stale, but the contract has no honesty label for the real scenario origin and no field to warn the agent before a whole-file write.
3. On Windows an open SQLite connection blocks deletion of the temp folder. `LedgerReader` needs `close()`.

## Requested changes in shared files

| File | Change | Meaning and impact |
|---|---|---|
| `rtanava/models.py` | `Actor`: replace `"external"` with `"outside_recorder"` | `outside_recorder` means: the change did not go through the Recorder, and the ledger was not flagged incomplete. It does not claim a human made the change. `unknown` stays for an incomplete ledger (`--late-start` or `mark_untracked`). This changes `Change.actor`, reason messages, Decision JSON, schemas and examples. |
| `rtanava/models.py` | Add `Origin = Literal["agent", "external_developer", "agent_unrecorded"]` | Ground truth only, for the scenario recipe and report. It records what really happened. The engine never reads or sets it. |
| `rtanava/models.py` | `TimelineEvent`: replace `actor: Optional[Actor]` with `origin: Optional[Origin]`; add event kind `UNOBSERVED_WRITE` | The timeline is built from the scenario recipe, so it must show the true origin, not the engine's evidence label. `UNOBSERVED_WRITE` marks an agent edit that bypassed the Recorder. |
| `rtanava/models.py` | `Decision.write_guard_files: list[str] = []` | New additive field. Lists files changed outside the Recorder (not added) that the agent read or wrote. Applies to any decision, including `CONTINUE`. The explanation says: re-read these files before writing them as a whole file. It is a warning, not proof that a write is safe. |
| `rtanava/interfaces.py` | Add `close()` to `LedgerReader` | Frees the SQLite file. Windows cannot delete a temp folder while the file is open. `Ledger` already has `close()`. |

These changes follow the audited Master Guide and Developer 1 Guide. No API route changes.

## Impact on Developer 2 code

D1 will not edit these files. D2 owns the updates after agreement.

| Area | Impact |
|---|---|
| `experiments/models.py` | `TruthChange.actor` becomes `origin` (using `Origin`) plus `expected_label` (the correct engine `Actor` label, such as `outside_recorder`). `ScenarioDetail` already uses shared `TimelineEvent` and `Decision`, so it picks up the new fields. `ScenarioDetail.decisions["changeguard"]` must validate with `write_guard_files`. |
| `experiments/generator/truth.py` | Build `TruthChange.origin` from the recipe (developer step vs agent silent write) and set `expected_label` (`agent`, `outside_recorder`, or `unknown` when the ledger is incomplete). |
| `experiments/metrics.py` | Compare engine `Change.actor` with truth `expected_label`, not with the real origin. Keep or add a separate count for agent writes that bypassed the Recorder, so the honesty limit stays visible. Overwrite scoring should also consider files listed in `write_guard_files` if the scenario tests a resume write. |
| `experiments/report.py` | `timeline_for` must set `origin=`: `agent` for normal agent steps, `agent_unrecorded` for `silent_write` (`UNOBSERVED_WRITE`), `external_developer` for external steps. Remove the old `actor=` argument. |
| `experiments/baselines/composition.py` | Use `rtanava.ledger.db.open_reader(inp.ledger_path)` instead of importing `Ledger`, and call `close()` in `finally`. This matches the `LedgerReader.close()` protocol and the D1/D2 import rule. Any fake reader in D2 tests also needs `close()`. |
| `experiments/runner.py` | Include `write_guard_files` in the determinism key, because it is part of the decision. |
| `experiments/baselines/mock.py` and examples | Check any mock `Decision` or example that uses `actor="external"` or expects `write_guard_files`. Examples and schemas will be regenerated, not hand-edited. |
| `frontend/src/App.jsx`, `frontend/src/styles.css` | Timeline shows `e.origin` instead of `e.actor`; style `external_developer`, `agent_unrecorded`, and `UNOBSERVED_WRITE`. Ground-truth changes table shows `c.origin` and `c.expected_label` instead of "actual actor". Decision cards show `write_guard_files` when present, with the "re-read before whole-file write" warning. Rename CSS classes from `.actor.external` to the new origin names. |

## Compatibility and order

- `write_guard_files` is additive and defaults to `[]`.
- Removing `Actor = "external"` and `TimelineEvent.actor` breaks old saved JSON and old schemas. The project is still before the contract freeze, so we keep `contracts/v1/` and regenerate all schemas and examples after agreement.
- D1 will regenerate with `python -m rtanava.export_contracts --examples`, then run `python -m pytest -q`.
- D2 updates the files above, regenerates or refreshes report data, and runs the experiments and frontend build.

## Request

Please reply with one of:

- **Agree** — D1 may implement the shared changes above.
- **Agree with changes** — say which field or meaning must change.
- **Questions** — ask before agreeing.

D1 will not edit `rtanava/models.py` or `rtanava/interfaces.py` until you agree.
