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
from .relevance import added_file_relevance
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
            results = ledger.latest_test_results(run)
            test_dirs = {t.split("::")[0].rsplit("/", 1)[0] if "/" in t.split("::")[0] else "."
                         for t in results}
            relevant = {c.file: why for c in changes if c.phase == "interruption" and c.kind == "added"
                        for why in [added_file_relevance(c.file, test_dirs)] if why}
            note = ledger.db.execute("SELECT incomplete_note FROM runs WHERE run_id=?", (run,)).fetchone()[0]
            decision = apply_policy(approach=self.name, ledger_complete=complete, incomplete_note=note or "",
                                    changes=changes, overlaps=overlaps, reverts=reverts,
                                    evidence=obs + tests, untested_files=untested,
                                    results=results, relevant_files=relevant)
            ledger.add_event(run, "DECISION", data={"decision": decision.decision, "note": decision.summary})
            ledger.save_decision(run, self.name, decision.decision, decision.model_dump_json())
            return decision
        finally:
            ledger.close()
