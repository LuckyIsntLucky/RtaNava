"""Builds truth.json for a scenario. Approaches never import or read this module's output."""
from __future__ import annotations

import tempfile
from pathlib import Path

from experiments import oracle
from experiments.generator.families import TESTS_FOR
from experiments.generator.play import apply_agent_step, apply_external_step, read_text, split_prefix
from experiments.models import Scenario, Truth, TruthChange
from experiments.suite import TOY_REPO, copy_repo, rmtree_force, run_suite

IGNORE = {".git", "__pycache__", ".changeguard", ".pytest_cache", ".coverage", ".testmondata"}

# declared semantic effect of the silent (unrecorded) agent edits used by the scenarios
SILENT_AFFECTS = {
    "shop/pricing.py::discount": ["tests/test_pricing.py::test_book_discount",
                                  "tests/test_pricing.py::test_price_includes_tax", "tests/test_cart.py::test_total"],
    "shop/utils.py::format_money": ["tests/test_utils.py::test_format_money",
                                    "tests/test_payment.py::test_charge_receipt"],
}


def tree(repo: Path) -> dict[str, str]:
    out = {}
    for p in repo.rglob("*"):
        rel = p.relative_to(repo)
        if p.is_file() and not (set(rel.parts) & IGNORE) and p.suffix != ".pyc":
            out[rel.as_posix()] = read_text(p)
    return out


def covered(step_tests, src_file: str, all_ids: list[str]) -> bool:
    if step_tests is None:
        return True
    return any(t.startswith(f) for t in step_tests for f in TESTS_FOR.get(src_file, []))


def build_truth(sc: Scenario) -> Truth:
    tmp = Path(tempfile.mkdtemp(prefix="cg-truth-"))
    try:
        base, expected, final = tmp / "base", tmp / "expected", tmp / "final"
        copy_repo(TOY_REPO, base)
        base_out1, _ = run_suite(base)
        base_out2, _ = run_suite(base)
        all_ids = sorted(base_out1)
        prefix, rest = split_prefix(sc)
        copy_repo(base, expected)
        for st in prefix:
            apply_agent_step(expected, st, None)
        # EXPECTED = what the ledger believes: recorded steps only (silent writes are not recorded)
        run_base = tmp / "start"
        copy_repo(expected, run_base)
        for st in rest:
            if st.op in ("write",):
                apply_agent_step(expected, st, None)
        copy_repo(expected, final)
        silent = [st for st in rest if st.op == "silent_write"]
        for st in silent:
            apply_agent_step(final, st, None)
        for ex in sc.external_steps:
            apply_external_step(final, ex, run_base)
        t_exp, t_fin = tree(expected), tree(final)
        silent_files = {st.path for st in silent}
        changes = []
        for f in sorted(set(t_exp) | set(t_fin)):
            if t_exp.get(f) == t_fin.get(f):
                continue
            kind = "added" if f not in t_exp else "deleted" if f not in t_fin else "modified"
            ext = [e for e in sc.external_steps if e.path == f]
            fmt = bool(ext) and all(e.format_only for e in ext) and f not in silent_files
            changes.append(TruthChange(file=f, kind=kind, actor="agent" if f in silent_files and not ext else "external",
                                       format_only=fmt))
        final_out1, dur = run_suite(final)
        final_out2, _ = run_suite(final)
        flaky = base_out1 != base_out2 or final_out1 != final_out2
        # facts about the agent
        writes = [(i, s) for i, s in enumerate(rest) if s.op == "write"]
        agent_edited = sorted({s.path for _, s in writes})
        touches = {s.path: set(s.touches) for _, s in writes}
        reads = [s for s in rest if s.op == "read"]
        recorded: set[str] = set()
        for s in rest:
            if s.op == "run_tests":
                recorded |= set(all_ids) if s.tests is None else {i for i in all_ids if any(i.startswith(t) for t in s.tests)}
        untested = []
        for i, s in writes:
            if not any(r.op == "run_tests" and j > i and covered(r.tests, s.path, all_ids)
                       for j, r in enumerate(rest)):
                untested.append(s.path)
        sem = [e for e in sc.external_steps if not e.format_only and e.op != "restore" and
               (e.changed or e.op == "delete")]
        sem_files = sorted({e.path for e in sem} | {s.path for s in silent})
        ext_changed = {c for e in sem for c in e.changed}
        affects = {t for e in sem for t in e.affects}
        for s in silent:
            for tch in s.touches:
                affects.update(SILENT_AFFECTS.get(tch, []))
        stale_tests = sorted(recorded & affects)
        stale_obs = []
        for r in reads:
            fs = {c for c in ext_changed if c.startswith(r.path + "::")}
            if r.symbols:
                rel = {f"{r.path}::{s}" for s in r.symbols} | {r.path + "::<file>"}
                hit = bool(fs & rel)
            else:
                hit = bool(fs)
            if hit and r.path not in stale_obs:
                stale_obs.append(r.path)
        overlap, disjoint, reverted = [], [], []
        for e in sc.external_steps:
            if e.path in agent_edited:
                if e.op == "restore":
                    reverted.append(e.path)
                elif e.changed and not e.format_only:
                    (overlap if set(e.changed) & touches[e.path] else disjoint).append(e.path)
        truth = Truth(
            scenario_id=sc.scenario_id, family=sc.family, variant=sc.variant, late_start=sc.late_start,
            unobserved_agent_activity=sc.late_start or any(s.op == "untracked" for s in rest) or bool(silent),
            interruption_changes=changes, agent_edited_files=agent_edited, overlap_files=sorted(set(overlap)),
            disjoint_external_on_agent_files=sorted(set(disjoint)), semantic_external_files=sem_files,
            mass_change=len(changes) > 5, reverted_files=sorted(set(reverted)),
            reread_needed_files=sorted(stale_obs), untested_edit_files=sorted(set(untested)),
            recorded_tests=sorted(recorded), stale_tests=stale_tests,
            all_observations=sorted({r.path for r in reads}), stale_observations=sorted(stale_obs),
            resume_write_files=[w.path for w in sc.resume_writes], expected_decision="", expected_reason_codes=[],
            full_suite_seconds=round(dur, 3), full_suite_count=len(final_out1), flaky=flaky)
        truth.expected_decision = oracle.expected_decision(truth)
        truth.expected_reason_codes = sorted({c for g in oracle.required_codes(truth) for c in g})
        return truth
    finally:
        rmtree_force(tmp)
