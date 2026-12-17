import json
from pathlib import Path

import pytest

from experiments import oracle
from experiments.generator.catalogue import MUTATIONS
from experiments.generator.families import build_scenarios
from experiments.generator.play import apply_agent_step, apply_external_step, read_text
from experiments.generator.truth import build_truth
from experiments.models import Truth
from experiments.suite import git_status_changes, git_init_commit


def make_truth(**kw) -> Truth:
    base = dict(scenario_id="x", family="f", variant="v", late_start=False, unobserved_agent_activity=False,
                interruption_changes=[], agent_edited_files=[], overlap_files=[], reverted_files=[],
                reread_needed_files=[], untested_edit_files=[], recorded_tests=[], stale_tests=[],
                all_observations=[], stale_observations=[], resume_write_files=[], expected_decision="",
                expected_reason_codes=[], full_suite_seconds=0.1, full_suite_count=13)
    base.update(kw)
    return Truth(**base)


def change(f, fmt=False):
    return {"file": f, "kind": "modified", "actor": "external", "format_only": fmt}


def test_oracle_rules():
    assert oracle.expected_decision(make_truth()) == "CONTINUE"
    assert oracle.expected_decision(make_truth(stale_tests=["t"])) == "REVALIDATE"
    assert oracle.expected_decision(make_truth(overlap_files=["a.py"])) == "ESCALATE"
    six = [change(f"f{i}.py") for i in range(6)]
    assert oracle.expected_decision(make_truth(interruption_changes=six)) == "ESCALATE"
    five = [change(f"f{i}.py") for i in range(5)]
    assert oracle.expected_decision(make_truth(interruption_changes=five)) == "CONTINUE"
    late = make_truth(unobserved_agent_activity=True, interruption_changes=[change("a.py")])
    assert oracle.expected_decision(late) == "ESCALATE"
    assert oracle.expected_decision(make_truth(unobserved_agent_activity=True,
                                               interruption_changes=[change("a.py", fmt=True)])) == "CONTINUE"


def test_explanation_check_flags_missing_and_unsupported():
    t = make_truth(stale_tests=["t"])
    assert oracle.explanation_failures(t, ["TEST_DEP_CHANGED"]) == []
    assert oracle.explanation_failures(t, ["NO_RELEVANT_CHANGE"]) == ["missing TEST_DEP_CHANGED", "unsupported NO_RELEVANT_CHANGE"]


def test_every_mutation_applies_to_the_toy_repo_and_keeps_python_valid(toy):
    import ast
    for m in MUTATIONS.values():
        if m.op == "replace":
            assert m.old in read_text(toy / m.path), m.name
    from experiments.generator.families import X
    for name in MUTATIONS:
        apply_external_step(toy, X(name), toy)
    for p in toy.rglob("*.py"):
        ast.parse(p.read_text(encoding="utf-8"))


def test_scenario_ids_unique_and_count_in_target_range():
    ids = [s.scenario_id for s in build_scenarios()]
    assert len(ids) == len(set(ids))
    assert 40 <= len(ids) <= 60


def test_scenarios_apply_cleanly(toy, tmp_path):
    """Every agent/external step finds its target text (catches typos in the families)."""
    import shutil
    for sc in build_scenarios():
        repo = tmp_path / sc.scenario_id
        shutil.copytree(toy, repo)
        for st in sc.agent_steps:
            if st.op in ("write", "silent_write"):
                apply_agent_step(repo, st, None)
        for ex in sc.external_steps:
            apply_external_step(repo, ex, toy)


def test_truth_for_headline_scenario():
    sc = next(s for s in build_scenarios() if s.scenario_id == "01_read_changed_tax_rate")
    t = build_truth(sc)
    assert t.expected_decision == "REVALIDATE"
    assert t.stale_observations == ["shop/config.py"]
    assert "tests/test_cart.py::test_total" in t.stale_tests and "tests/test_auth.py::test_login" not in t.stale_tests
    assert not t.flaky


def test_truth_not_visible_to_approaches():
    """Approach modules must never import the oracle or truth code."""
    for f in (Path(__file__).resolve().parents[2] / "experiments" / "baselines").glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "truth" not in text.lower().replace("untruthful", "") and "oracle" not in text, f.name


def test_git_baseline_no_diff_and_diff(toy):
    from changeguard.models import RecoveryInput
    from experiments.baselines import GitBaseline
    base = git_init_commit(toy, "base")
    inp = RecoveryInput(repo_path=str(toy), ledger_path="", run_id="r", base_commit=base, checkpoint_commit=base)
    assert GitBaseline().decide(inp).decision == "CONTINUE"
    (toy / "docs" / "notes.md").write_text("changed", encoding="utf-8")
    assert git_status_changes(toy) == {"docs/notes.md": "modified"}
    d = GitBaseline().decide(inp)
    assert d.decision == "REVALIDATE" and d.rerun_all


def test_mock_recoverer_returns_valid_decisions():
    from changeguard.models import RecoveryInput
    from experiments.baselines.mock import MockRecoverer
    inp = RecoveryInput(repo_path=".", ledger_path="x", run_id="r")
    for kind in ("CONTINUE", "REVALIDATE", "ESCALATE"):
        d = MockRecoverer(kind).decide(inp)
        assert d.decision == kind and d.approach == "mock"
