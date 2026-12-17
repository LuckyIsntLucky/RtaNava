"""Replays a Scenario on disk: the scripted agent, then the external developer.

The same code builds the repo for every approach and for the truth run, so everyone sees identical files.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from experiments.models import AgentStep, ExternalStep, Scenario


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def replace_in(repo: Path, rel: str, old: str, new: str) -> None:
    text = read_text(repo / rel)
    if old not in text:
        raise ValueError(f"scenario bug: {old!r} not found in {rel}")
    write_text(repo / rel, text.replace(old, new, 1))


def split_prefix(sc: Scenario) -> tuple[list[AgentStep], list[AgentStep]]:
    """For late_start scenarios the leading silent writes happen BEFORE recording starts."""
    if not sc.late_start:
        return [], sc.agent_steps
    i = 0
    while i < len(sc.agent_steps) and sc.agent_steps[i].op == "silent_write":
        i += 1
    return sc.agent_steps[:i], sc.agent_steps[i:]


def apply_agent_step(repo: Path, step: AgentStep, rec) -> None:
    """`rec` is a Recorder, or None to just change files (truth run)."""
    if step.op == "read":
        if rec:
            rec.read_file(step.path, step.symbols)
    elif step.op == "write":
        text = read_text(repo / step.path)
        if step.old not in text:
            raise ValueError(f"scenario bug: {step.old!r} not in {step.path}")
        new_text = text.replace(step.old, step.new, 1)
        if rec:
            rec.write_file(step.path, new_text)
        else:
            write_text(repo / step.path, new_text)
    elif step.op == "silent_write":
        replace_in(repo, step.path, step.old, step.new)          # never goes through the recorder
    elif step.op == "run_tests":
        if rec:
            rec.run_tests(step.tests)
    elif step.op == "untracked":
        if rec:
            rec.mark_untracked(step.note or f"unrecorded change near {step.path}")


def apply_external_step(repo: Path, step: ExternalStep, base_repo: Path) -> None:
    target = repo / step.path
    if step.op == "replace":
        replace_in(repo, step.path, step.old, step.new)
    elif step.op == "write":
        write_text(target, step.content or "")
    elif step.op == "delete":
        target.unlink()
    elif step.op == "restore":                       # put the file back to its BASE content
        write_text(target, read_text(base_repo / step.path))
