"""Observation freshness.

An observation is "the agent read file F (and relied on symbols S)".
The agent's own writes count as implicit whole-file observations ("wobs"):
after writing F the agent holds a belief about F's content.

R1 (file level):   stale if F changed at all after the checkpoint.
R2 (symbol level): stale only if a symbol the agent relied on changed
                   (or, when no symbols were declared, if any symbol changed).
                   Format-only changes (comments, whitespace, docstrings) are ignored.
R3 (one-hop dependencies) is NOT implemented: see the "stretch" section of the Dev 1 guide.
"""
from __future__ import annotations

from ..ledger.db import Ledger
from ..models import Change, Evidence


def _subject(path: str, symbols: list[str]) -> str:
    return f"{path}::{','.join(symbols) if symbols else '*'}"


def observation_evidence(ledger: Ledger, run_id: str, interruption: dict[str, Change],
                         level: str = "R2") -> list[Evidence]:
    latest: dict[tuple, tuple[str, int, list[str]]] = {}
    for ev in ledger.events(run_id, "READ"):
        latest[("obs", ev["path"], tuple(ev["symbols"]))] = (f"obs-{ev['seq']}", ev["seq"], ev["symbols"])
    for ev in ledger.events(run_id, "WRITE"):
        latest[("wobs", ev["path"], ())] = (f"wobs-{ev['seq']}", ev["seq"], [])

    out: list[Evidence] = []
    for (_, path, _), (eid, _seq, symbols) in sorted(latest.items(), key=lambda kv: kv[1][1]):
        ch = interruption.get(path)
        code = None
        if ch is not None:
            if level == "R1":
                code = "OBS_FILE_CHANGED"
            elif ch.format_only:
                code = None                                   # R2 ignores formatting-only edits
            elif ch.kind == "deleted" or not path.endswith(".py") or (ch.kind == "modified" and not ch.symbols):
                code = "OBS_FILE_CHANGED"                      # cannot compare symbols
            elif not symbols or set(symbols) & set(ch.symbols):
                code = "OBS_SYMBOL_CHANGED"
        out.append(Evidence(evidence_id=eid, kind="observation", subject=_subject(path, symbols),
                            status="stale" if code else "fresh",
                            reason_codes=[code] if code else [], files=[path]))
    return out
