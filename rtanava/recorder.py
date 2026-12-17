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
