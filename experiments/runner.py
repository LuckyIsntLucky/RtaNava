"""Runs approaches on scenarios. An approach only ever sees a RecoveryInput and the repo folder.

Per scenario:  copy toy repo -> git BASE commit -> scripted agent (through the Recorder) -> git CHECKPOINT commit
               -> (composition only: build the testmon database) -> external developer edits -> decide() x repeats
               -> time the test run the decision asks for.
truth.json is never read here.
"""
from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Optional

from changeguard.models import RecoveryInput
from changeguard.recorder import Recorder
from experiments.baselines import APPROACHES, get_approach
from experiments.generator.build import SCENARIO_DIR
from experiments.generator.play import apply_agent_step, apply_external_step, split_prefix
from experiments.models import ApproachResult, Scenario
from experiments.suite import (TOY_REPO, copy_repo, git, git_init_commit, rmtree_force, run_suite, testmon_run)

RESULTS_DIR = Path(__file__).resolve().parent / "results"
EXCLUDES = ".changeguard/\n.testmondata*\n.coverage*\n__pycache__/\n.pytest_cache/\n"


def load_scenario(sid: str, scen_dir: Path = SCENARIO_DIR) -> Scenario:
    return Scenario.model_validate_json((scen_dir / sid / "scenario.json").read_text(encoding="utf-8"))


def build_checkpoint(sc: Scenario, root: Path) -> dict:
    """Returns info about the repo state at the moment of interruption (before external edits)."""
    repo, base_copy = root / "repo", root / "base"
    copy_repo(TOY_REPO, repo)
    git_init_commit(repo, "init")                                  # creates .git; exclude file written next
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text(EXCLUDES, encoding="utf-8")
    base_commit = git_init_commit(repo, "BASE")
    copy_repo(repo, base_copy)                                     # pristine BASE files, for 'restore' steps
    prefix, rest = split_prefix(sc)
    for st in prefix:
        apply_agent_step(repo, st, None)
    rec = Recorder.start(repo, late_start=sc.late_start)
    t_rec, n_rec = 0.0, 0
    for st in rest:
        t0 = time.perf_counter()
        apply_agent_step(repo, st, rec)
        if st.op == "run_tests":
            t_rec += time.perf_counter() - t0
            n_rec += 1
    rec.interrupt("scripted interruption")
    run_id, ledger_path = rec.run_id, str(rec.ledger.path) if hasattr(rec.ledger, "path") else None
    rec.close()
    checkpoint = git_init_commit(repo, "CHECKPOINT")
    return {"repo": repo, "base_copy": base_copy, "base_commit": base_commit, "checkpoint": checkpoint,
            "run_id": run_id, "ledger_path": str(repo / ".changeguard" / "ledger.db"),
            "record_seconds": t_rec, "record_runs": n_rec}


def run_scenario(sc: Scenario, approach_name: str, repeats: int = 3) -> ApproachResult:
    root = Path(tempfile.mkdtemp(prefix="cg-run-"))
    try:
        info = build_checkpoint(sc, root)
        repo: Path = info["repo"]
        if approach_name == "composition":
            testmon_run(repo)                                       # testmon's memory of the checkpoint state
        for ex in sc.external_steps:
            apply_external_step(repo, ex, info["base_copy"])
        decisions, times = [], []
        for i in range(repeats):
            work = root / f"try{i}"
            copy_repo(repo, work)                                   # fresh copy: decide() may write to ledger/testmon db
            inp = RecoveryInput(repo_path=str(work), ledger_path=str(work / ".changeguard" / "ledger.db"),
                                run_id=info["run_id"], base_commit=info["base_commit"],
                                checkpoint_commit=info["checkpoint"])
            approach = get_approach(approach_name)
            t0 = time.perf_counter()
            d = approach.decide(inp)
            times.append(time.perf_counter() - t0)
            decisions.append(d)
            if i < repeats - 1:
                rmtree_force(work)
        key = lambda d: (d.decision, sorted(r.code for r in d.reasons), sorted(d.tests_to_rerun), d.rerun_all,
                         sorted(d.reread_files), sorted((c.file, c.actor) for c in d.changes))
        deterministic = all(key(d) == key(decisions[0]) for d in decisions)
        d = decisions[0]
        rerun_n, rerun_s = 0, 0.0
        if d.decision == "REVALIDATE":
            if d.rerun_all or d.tests_to_rerun:
                outcomes, rerun_s = run_suite(repo, None if d.rerun_all else d.tests_to_rerun)
                rerun_n = len(outcomes)
        return ApproachResult(scenario_id=sc.scenario_id, approach=approach_name, decision=d,
                              decide_seconds=sorted(times)[len(times) // 2], rerun_count=rerun_n,
                              rerun_seconds=round(rerun_s, 4), record_test_seconds=round(info["record_seconds"], 4),
                              record_test_runs=info["record_runs"], deterministic=deterministic)
    finally:
        rmtree_force(root)


def run_approach(approach: str, ids: Optional[list[str]] = None, repeats: int = 3, scen_dir: Path = SCENARIO_DIR,
                 out_dir: Path = RESULTS_DIR, progress=print) -> list[Path]:
    ids = ids or sorted(p.name for p in scen_dir.iterdir() if (p / "scenario.json").exists())
    written = []
    for n, sid in enumerate(ids, 1):
        res = run_scenario(load_scenario(sid, scen_dir), approach, repeats)
        path = out_dir / approach / f"{sid}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(res.model_dump_json(indent=2), encoding="utf-8")
        written.append(path)
        progress(f"[{approach}] {n}/{len(ids)} {sid}: {res.decision.decision}")
    return written
