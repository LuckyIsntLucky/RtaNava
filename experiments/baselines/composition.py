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
