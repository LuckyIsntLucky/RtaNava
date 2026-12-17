"""Builds the JSON the frontend/API read, plus a self-contained static HTML fallback report."""
from __future__ import annotations

import html
import json
from pathlib import Path

from changeguard.models import Decision, TimelineEvent
from experiments import metrics
from experiments.baselines import APPROACHES
from experiments.generator.build import SCENARIO_DIR
from experiments.models import ApproachResult, Scenario, ScenarioDetail, ScenarioSummary, Truth
from experiments.runner import RESULTS_DIR, load_scenario


def timeline_for(sc: Scenario) -> list[TimelineEvent]:
    ev, seq = [], 0
    def add(kind, path=None, symbols=None, detail="", actor=None):
        nonlocal seq
        seq += 1
        ev.append(TimelineEvent(seq=seq, kind=kind, path=path, symbols=symbols or [], detail=detail, actor=actor))
    add("START", detail="recording started late" if sc.late_start else "recording started")
    for s in sc.agent_steps:
        if s.op == "read":
            add("READ", s.path, s.symbols, "agent read", "agent")
        elif s.op == "write":
            add("WRITE", s.path, [t.split("::")[-1] for t in s.touches], "agent edit", "agent")
        elif s.op == "silent_write":
            add("UNOBSERVED_WRITE", s.path, [], "agent edit that bypassed the recorder (hidden from the ledger)", "agent")
        elif s.op == "run_tests":
            add("TEST_RUN", detail="full suite" if s.tests is None else "tests: " + ", ".join(s.tests), actor="agent")
        elif s.op == "untracked":
            add("UNTRACKED", s.path, detail="agent flagged unrecorded activity", actor="agent")
    add("INTERRUPT", detail="agent interrupted")
    for e in sc.external_steps:
        add("EXTERNAL_CHANGE", e.path, [c.split("::")[-1] for c in e.changed], f"{e.op}: {e.mutation}", "external")
    add("RESUME", detail="agent resumes; recovery decision needed")
    return ev


def load_results(approach: str, results_dir: Path = RESULTS_DIR) -> dict[str, ApproachResult]:
    d = results_dir / approach
    if not d.exists():
        return {}
    return {p.stem: ApproachResult.model_validate_json(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))}


def build_report(results_dir: Path = RESULTS_DIR, scen_dir: Path = SCENARIO_DIR, repeats: int = 3) -> Path:
    results = {a: load_results(a, results_dir) for a in APPROACHES}
    results = {a: r for a, r in results.items() if r}
    ids = sorted(set.intersection(*[set(r) for r in results.values()])) if results else []
    truths = {i: Truth.model_validate_json((scen_dir / i / "truth.json").read_text(encoding="utf-8")) for i in ids}
    per_approach = {a: [(metrics.score(results[a][i], truths[i]), truths[i], results[a][i]) for i in ids] for a in results}
    summary = metrics.build_summary(per_approach, repeats)
    out = results_dir / "report"
    (out / "scenarios").mkdir(parents=True, exist_ok=True)
    index = []
    for n, i in enumerate(ids):
        sc, t = load_scenario(i, scen_dir), truths[i]
        decs = {a: results[a][i].decision for a in results}
        outs = {a: per_approach[a][n][0] for a in results}
        (out / "scenarios" / f"{i}.json").write_text(ScenarioDetail(
            scenario_id=i, family=sc.family, variant=sc.variant, description=sc.description, timeline=timeline_for(sc),
            truth=t, outcomes=outs, decisions=decs).model_dump_json(indent=2), encoding="utf-8")
        index.append(ScenarioSummary(scenario_id=i, family=sc.family, variant=sc.variant, description=sc.description,
                                     expected_decision=t.expected_decision,
                                     decisions={a: d.decision for a, d in decs.items()}).model_dump())
    (out / "scenarios.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    write_html(out, summary, index)
    return out


def write_html(out: Path, summary, index) -> None:
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(a.approach)}</td><td>{a.correct}/{a.scenarios}</td>"
        f"<td>{a.wrong_continue}/{a.wrong_continue_denominator}</td><td>{a.over_cautious}/{a.over_cautious_denominator}</td>"
        f"<td>{a.missed_stale_tests}/{a.stale_tests_total}</td><td>{a.tests_rerun_total}/{a.tests_full_suite_total}</td>"
        f"<td>{a.overwrites}/{a.overwrite_denominator}</td></tr>" for a in summary.approaches)
    names = [a.approach for a in summary.approaches]
    srows = "".join(
        f"<tr><td>{e(s['scenario_id'])}</td><td>{s['expected_decision']}</td>" +
        "".join(f"<td>{s['decisions'].get(n, '')}</td>" for n in names) + "</tr>" for s in index)
    notes = "".join(f"<li>{e(n)}</li>" for n in summary.notes)
    (out / "report.html").write_text(f"""<!doctype html><meta charset="utf-8"><title>ChangeGuard results</title>
<style>body{{font:15px system-ui;margin:2rem;max-width:1100px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:4px 8px}}</style>
<h1>ChangeGuard experiment results</h1><p>{summary.scenario_count} scenarios, {summary.repeats} repeats.</p>
<table><tr><th>approach</th><th>correct</th><th>wrong CONTINUE</th><th>over-cautious</th><th>missed stale tests</th><th>tests rerun / full-suite</th><th>overwrites</th></tr>{rows}</table>
<h2>Scenarios</h2><table><tr><th>scenario</th><th>oracle</th>{''.join(f'<th>{e(n)}</th>' for n in names)}</tr>{srows}</table>
<h2>Notes</h2><ul>{notes}</ul>""", encoding="utf-8")
