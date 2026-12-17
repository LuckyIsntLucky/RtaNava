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
