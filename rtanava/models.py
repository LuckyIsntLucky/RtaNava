"""SHARED CONTRACT (v1). Changing this file needs BOTH developers to approve.

Every object that crosses the Dev 1 / Dev 2 boundary is defined here.
`python -m changeguard.export_contracts` turns these into JSON Schemas and
example files under contracts/v1/.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

DecisionKind = Literal["CONTINUE", "REVALIDATE", "ESCALATE"]
Actor = Literal["agent", "external", "unknown"]
ChangeKind = Literal["added", "modified", "deleted"]
Phase = Literal["agent", "interruption"]
EvidenceKind = Literal["observation", "test_result"]
ReasonCode = Literal[
    "OBS_FILE_CHANGED", "OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED",
    "EDIT_OVERLAP", "EDIT_REVERTED", "FORMAT_ONLY", "LEDGER_INCOMPLETE", "MASS_CHANGE",
    "NEW_OR_DELETED_FILE", "NO_RELEVANT_CHANGE",
]


class FileEntry(BaseModel):
    sha: str                      # SHA-256 of content (line endings normalised)
    ast: Optional[str] = None     # SHA-256 of the normalised AST (python files only)


class Snapshot(BaseModel):
    files: dict[str, FileEntry] = Field(default_factory=dict)   # posix relative path -> entry


class Change(BaseModel):
    change_id: str
    file: str
    kind: ChangeKind
    actor: Actor
    phase: Phase                  # "agent" = base->checkpoint, "interruption" = checkpoint->now
    base_hash: Optional[str] = None
    current_hash: Optional[str] = None
    symbols: list[str] = Field(default_factory=list)
    format_only: bool = False


class Evidence(BaseModel):
    evidence_id: str              # obs-<n> (explicit read), wobs-<n> (agent write), test-<testid>
    kind: EvidenceKind
    subject: str                  # "pkg/file.py::sym1,sym2" or "pkg/file.py::*" or a pytest node id
    status: Literal["fresh", "stale"]
    reason_codes: list[ReasonCode] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)


class Reason(BaseModel):
    code: ReasonCode
    message: str
    files: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    change_ids: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    schema_version: str = "1.0"
    approach: str
    decision: DecisionKind
    ledger_complete: bool = True
    changes: list[Change] = Field(default_factory=list)
    stale_evidence: list[Evidence] = Field(default_factory=list)
    fresh_evidence: list[Evidence] = Field(default_factory=list)
    tests_to_rerun: list[str] = Field(default_factory=list)
    rerun_all: bool = False
    reread_files: list[str] = Field(default_factory=list)
    reasons: list[Reason] = Field(default_factory=list)
    summary: str = ""


class RecoveryInput(BaseModel):
    """Everything an approach may look at when the agent resumes."""
    repo_path: str
    ledger_path: str
    run_id: str
    base_commit: Optional[str] = None        # git commit before the agent started
    checkpoint_commit: Optional[str] = None  # git commit holding the agent's work at interruption


class TimelineEvent(BaseModel):
    seq: int
    kind: str          # START READ WRITE TEST_RUN UNTRACKED INTERRUPT EXTERNAL_CHANGE RESUME
    path: Optional[str] = None
    symbols: list[str] = Field(default_factory=list)
    detail: str = ""
    actor: Optional[Actor] = None
