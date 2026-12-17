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
