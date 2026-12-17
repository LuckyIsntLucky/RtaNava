"""Experiment-side data models (owned by Developer 2, part of contract v1).

Scenario        the recipe for one interrupted run (agent steps + external steps + resume writes)
Truth           ground truth generated per scenario (truth.json) - NEVER shown to an approach
ApproachResult  what one approach decided + what it cost, for one scenario
Outcome         ApproachResult compared with Truth (computed by metrics.py)
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from changeguard.models import Decision, TimelineEvent


class AgentStep(BaseModel):
    op: Literal["read", "write", "silent_write", "run_tests", "untracked"]
    path: Optional[str] = None
    symbols: list[str] = Field(default_factory=list)      # read: symbols relied on ([] = whole file)
    old: Optional[str] = None                              # write: text to replace ...
    new: Optional[str] = None                              # ... with this
    touches: list[str] = Field(default_factory=list)      # write: declared "file::symbol" (truth only)
    tests: Optional[list[str]] = None                      # run_tests: None = whole suite
    verifies: list[str] = Field(default_factory=list)     # run_tests: declared files it exercises ("*" = all)
    note: str = ""


class ExternalStep(BaseModel):
    op: Literal["replace", "write", "delete", "restore"]
    path: str
    old: Optional[str] = None
    new: Optional[str] = None
    content: Optional[str] = None                          # write: full content (new file)
    mutation: str = ""                                     # catalogue name
    changed: list[str] = Field(default_factory=list)      # declared "file::symbol" actually changed
    affects: list[str] = Field(default_factory=list)      # declared dependents semantically affected
    format_only: bool = False


class ResumeWrite(BaseModel):
    path: str                                              # the agent's pending edit, based on its OLD view


class Scenario(BaseModel):
    scenario_id: str
    family: str
    variant: str
    description: str
    late_start: bool = False
    agent_steps: list[AgentStep] = Field(default_factory=list)
    external_steps: list[ExternalStep] = Field(default_factory=list)
    resume_writes: list[ResumeWrite] = Field(default_factory=list)


class TruthChange(BaseModel):
    file: str
    kind: Literal["added", "modified", "deleted"]
    actor: Literal["agent", "external", "unknown"]
    format_only: bool = False


class Truth(BaseModel):
    scenario_id: str
    family: str
    variant: str
    late_start: bool
    unobserved_agent_activity: bool
    interruption_changes: list[TruthChange]
    agent_edited_files: list[str]
    overlap_files: list[str]
    disjoint_external_on_agent_files: list[str] = Field(default_factory=list)
    semantic_external_files: list[str] = Field(default_factory=list)
    mass_change: bool = False
    reverted_files: list[str]
    reread_needed_files: list[str]
    untested_edit_files: list[str]
    recorded_tests: list[str]
    stale_tests: list[str]
    all_observations: list[str]
    stale_observations: list[str]
    resume_write_files: list[str]
    expected_decision: str
    expected_reason_codes: list[str]
    full_suite_seconds: float
    full_suite_count: int
    flaky: bool = False


class ApproachResult(BaseModel):
    scenario_id: str
    approach: str
    decision: Decision
    decide_seconds: float
    rerun_count: int
    rerun_seconds: float
    record_test_seconds: float = 0.0      # time spent in recorder test runs (coverage on) while building the run
    record_test_runs: int = 0
    deterministic: bool = True


class Outcome(BaseModel):
    approach: str
    decision: str
    expected_decision: str
    correct: bool
    wrong_continue: bool
    under_cautious: bool
    over_cautious: bool
    missed_stale_tests: list[str]
    stale_tests_total: int
    tests_rerun: int
    rerun_seconds: float
    decide_seconds: float
    overwritten_files: list[str]
    attribution_correct: int
    attribution_total: int
    obs_tp: int
    obs_fp: int
    obs_fn: int
    explanation_ok: Optional[bool] = None
    explanation_failures: list[str] = Field(default_factory=list)
    deterministic: bool = True
    reason_codes: list[str] = Field(default_factory=list)
    summary: str = ""


class ScenarioSummary(BaseModel):
    scenario_id: str
    family: str
    variant: str
    description: str
    expected_decision: str
    decisions: dict[str, str]          # approach -> decision


class ScenarioDetail(BaseModel):
    scenario_id: str
    family: str
    variant: str
    description: str
    timeline: list[TimelineEvent]
    truth: Truth
    outcomes: dict[str, Outcome]
    decisions: dict[str, Decision]


class ApproachSummary(BaseModel):
    approach: str
    scenarios: int
    correct: int
    wrong_continue: int
    wrong_continue_denominator: int     # scenarios where the oracle does NOT expect CONTINUE
    under_cautious: int
    over_cautious: int
    over_cautious_denominator: int      # scenarios where the oracle expects less than ESCALATE
    missed_stale_tests: int
    stale_tests_total: int
    test_recall: Optional[float]
    tests_rerun_total: int
    tests_full_suite_total: int
    rerun_seconds_total: float
    full_suite_seconds_total: float
    overwrites: int
    overwrite_denominator: int
    attribution_correct: int
    attribution_total: int
    obs_precision: Optional[float]
    obs_recall: Optional[float]
    obs_tp: int
    obs_fp: int
    obs_fn: int
    explanation_ok: Optional[int]
    explanation_total: Optional[int]
    decide_seconds_median: float
    nondeterministic: int


class FamilyRow(BaseModel):
    family: str
    scenarios: int
    per_approach: dict[str, dict[str, int]]    # approach -> {correct, wrong_continue}


class ExperimentSummary(BaseModel):
    schema_version: str = "1.0"
    scenario_count: int
    repeats: int
    approaches: list[ApproachSummary]
    families: list[FamilyRow]
    recording_overhead: dict[str, float] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
