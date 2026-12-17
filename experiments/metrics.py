"""Turns (ApproachResult, Truth) pairs into Outcomes and an ExperimentSummary. Counts AND denominators."""
from __future__ import annotations

from statistics import median
from typing import Optional

from changeguard.constants import DECISION_RANK
from experiments import oracle
from experiments.models import (ApproachResult, ApproachSummary, ExperimentSummary, FamilyRow, Outcome, Truth)


def score(res: ApproachResult, truth: Truth) -> Outcome:
    d, exp = res.decision, truth.expected_decision
    rank = lambda x: DECISION_RANK[x]
    stale = set(truth.stale_tests)
    if d.decision == "ESCALATE" or d.rerun_all:
        covered = set(stale)                      # a human looks / everything is rerun
    elif d.decision == "REVALIDATE":
        covered = stale & set(d.tests_to_rerun)
    else:
        covered = set()
    reported = {p for p in d.reread_files if p in set(truth.all_observations)}
    truth_obs = set(truth.stale_observations)
    overwritten = []
    for p in truth.resume_write_files:
        if p in truth.semantic_external_files and d.decision != "ESCALATE" and p not in d.reread_files:
            overwritten.append(p)
    att_ok = att_total = 0
    if res.approach.startswith("changeguard"):
        got = {c.file: c.actor for c in d.changes if c.phase == "interruption"}
        for c in truth.interruption_changes:
            att_total += 1
            att_ok += int(got.get(c.file) == c.actor)
    codes = [r.code for r in d.reasons]
    fails: list[str] = []
    expl: Optional[bool] = None
    if res.approach.startswith("changeguard"):
        fails = oracle.explanation_failures(truth, codes)
        expl = not fails
    return Outcome(
        approach=res.approach, decision=d.decision, expected_decision=exp, correct=d.decision == exp,
        wrong_continue=d.decision == "CONTINUE" and exp != "CONTINUE",
        under_cautious=rank(d.decision) < rank(exp), over_cautious=rank(d.decision) > rank(exp),
        missed_stale_tests=sorted(stale - covered), stale_tests_total=len(stale),
        tests_rerun=res.rerun_count, rerun_seconds=res.rerun_seconds, decide_seconds=res.decide_seconds,
        overwritten_files=overwritten, attribution_correct=att_ok, attribution_total=att_total,
        obs_tp=len(reported & truth_obs), obs_fp=len(reported - truth_obs), obs_fn=len(truth_obs - reported),
        explanation_ok=expl, explanation_failures=fails, deterministic=res.deterministic,
        reason_codes=codes, summary=d.summary)


def ratio(a: int, b: int) -> Optional[float]:
    return round(a / b, 4) if b else None


def summarise(approach: str, rows: list[tuple[Outcome, Truth, ApproachResult]]) -> ApproachSummary:
    O = [o for o, _, _ in rows]
    stale_total = sum(o.stale_tests_total for o in O)
    missed = sum(len(o.missed_stale_tests) for o in O)
    tp, fp, fn = (sum(getattr(o, k) for o in O) for k in ("obs_tp", "obs_fp", "obs_fn"))
    expl = [o.explanation_ok for o in O if o.explanation_ok is not None]
    return ApproachSummary(
        approach=approach, scenarios=len(O), correct=sum(o.correct for o in O),
        wrong_continue=sum(o.wrong_continue for o in O),
        wrong_continue_denominator=sum(o.expected_decision != "CONTINUE" for o in O),
        under_cautious=sum(o.under_cautious for o in O), over_cautious=sum(o.over_cautious for o in O),
        over_cautious_denominator=sum(o.expected_decision != "ESCALATE" for o in O),
        missed_stale_tests=missed, stale_tests_total=stale_total, test_recall=ratio(stale_total - missed, stale_total),
        tests_rerun_total=sum(o.tests_rerun for o in O), tests_full_suite_total=sum(t.full_suite_count for _, t, _ in rows),
        rerun_seconds_total=round(sum(o.rerun_seconds for o in O), 3),
        full_suite_seconds_total=round(sum(t.full_suite_seconds for _, t, _ in rows), 3),
        overwrites=sum(len(o.overwritten_files) for o in O),
        overwrite_denominator=sum(len([p for p in t.resume_write_files if p in t.semantic_external_files])
                                  for _, t, _ in rows),
        attribution_correct=sum(o.attribution_correct for o in O), attribution_total=sum(o.attribution_total for o in O),
        obs_precision=ratio(tp, tp + fp), obs_recall=ratio(tp, tp + fn), obs_tp=tp, obs_fp=fp, obs_fn=fn,
        explanation_ok=sum(expl) if expl else None, explanation_total=len(expl) if expl else None,
        decide_seconds_median=round(median(o.decide_seconds for o in O), 5) if O else 0.0,
        nondeterministic=sum(not o.deterministic for o in O))


def build_summary(per_approach: dict[str, list[tuple[Outcome, Truth, ApproachResult]]], repeats: int) -> ExperimentSummary:
    approaches = [summarise(a, rows) for a, rows in per_approach.items()]
    fams: dict[str, FamilyRow] = {}
    for a, rows in per_approach.items():
        for o, t, _ in rows:
            fr = fams.setdefault(t.family, FamilyRow(family=t.family, scenarios=0, per_approach={}))
            cell = fr.per_approach.setdefault(a, {"correct": 0, "wrong_continue": 0, "scenarios": 0})
            cell["scenarios"] += 1
            cell["correct"] += int(o.correct)
            cell["wrong_continue"] += int(o.wrong_continue)
    first = next(iter(per_approach.values()), [])
    for fr in fams.values():
        fr.scenarios = max((c["scenarios"] for c in fr.per_approach.values()), default=0)
    overhead = {}
    cg = [r for o, t, r in per_approach.get("changeguard", [])]
    truths = [t for o, t, r in per_approach.get("changeguard", [])]
    runs = sum(r.record_test_runs for r in cg)
    if runs:
        overhead = {"coverage_test_run_seconds_mean": round(sum(r.record_test_seconds for r in cg) / runs, 3),
                    "plain_test_run_seconds_mean": round(sum(t.full_suite_seconds for t in truths) / len(truths), 3),
                    "decide_seconds_median": round(median(r.decide_seconds for r in cg), 5)}
    return ExperimentSummary(
        scenario_count=len(first), repeats=repeats, approaches=approaches,
        families=sorted(fams.values(), key=lambda f: f.family), recording_overhead=overhead,
        notes=[
            "Scenarios and the oracle are authored by the project team: results measure consistency with the "
            "controlled scenario semantics, not real-world truth.",
            "Counts and denominators are shown; zero errors in a small experiment is not proof of safety.",
            "Plain test-run time is the full toy suite without coverage; the coverage run time is measured while "
            "recording.",
            "Observation precision/recall use explicit reads only; approaches without observation tracking report none.",
        ])
