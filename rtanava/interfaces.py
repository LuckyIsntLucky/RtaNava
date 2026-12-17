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
