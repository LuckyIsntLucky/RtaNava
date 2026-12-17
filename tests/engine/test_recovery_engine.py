"""End-to-end engine tests on a copy of the toy repo (they run real pytest + coverage inside the copy)."""
import pytest

from changeguard.engine import ChangeGuardRecoverer
from changeguard.models import RecoveryInput
from changeguard.recorder import Recorder


def decide(repo, rec, level="R2"):
    inp = RecoveryInput(repo_path=str(repo), ledger_path=str(rec.ledger.path), run_id=rec.run_id)
    return ChangeGuardRecoverer(level=level).decide(inp)


def edit(repo, rel, old, new):
    p = repo / rel
    p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8", newline="\n")


def codes(d):
    return {r.code for r in d.reasons}


@pytest.fixture
def run(toy):
    rec = Recorder.start(toy)
    rec.read_file("shop/config.py")
    rec.read_file("shop/pricing.py", ["price"])
    rec.write_file("shop/cart.py", (toy / "shop/cart.py").read_text(encoding="utf-8").replace(
        "    return len(cart)\n", "    return len(list(cart))\n"))
    rec.run_tests()
    rec.interrupt()
    return toy, rec


def test_no_change_continues(run):
    toy, rec = run
    d = decide(toy, rec)
    assert d.decision == "CONTINUE" and codes(d) == {"NO_RELEVANT_CHANGE"}


def test_changed_read_symbol_and_dependent_tests_revalidate(run):
    toy, rec = run
    edit(toy, "shop/config.py", "return 0.10", "return 0.12")
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE"
    assert {"OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED"} <= codes(d)
    assert "tests/test_cart.py::test_total" in d.tests_to_rerun
    assert "tests/test_auth.py::test_login" not in d.tests_to_rerun
    assert d.reread_files == ["shop/config.py"]
    assert {c.actor for c in d.changes if c.phase == "interruption"} == {"external"}
    assert {c.actor for c in d.changes if c.phase == "agent"} == {"agent"}


def test_comment_only_change_does_not_revalidate_at_r2(run):
    toy, rec = run
    edit(toy, "shop/pricing.py", "def base_price(item):", "# comment\ndef base_price(item):")
    d = decide(toy, rec)
    assert d.decision == "CONTINUE"
    assert decide(toy, rec, "R1").decision == "REVALIDATE"       # R1 is file-level, so it over-reacts


def test_overlap_escalates(run):
    toy, rec = run
    edit(toy, "shop/cart.py", "return len(list(cart))", "return len(cart) + 0")
    assert "EDIT_OVERLAP" in codes(decide(toy, rec))
    assert decide(toy, rec).decision == "ESCALATE"


def test_revert_escalates(run):
    toy, rec = run
    edit(toy, "shop/cart.py", "return len(list(cart))", "return len(cart)")
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "EDIT_REVERTED" in codes(d)


def test_mass_change_escalates(run):
    toy, rec = run
    for i in range(6):
        (toy / "shop" / f"extra{i}.py").write_text(f"X = {i}\n", encoding="utf-8")
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "MASS_CHANGE" in codes(d)


def test_untracked_marker_with_change_escalates(run):
    toy, rec = run
    rec.mark_untracked("edited outside the recorder")
    edit(toy, "shop/utils.py", "cents // 100", "cents // 10 // 10")
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "LEDGER_INCOMPLETE" in codes(d) and not d.ledger_complete


def test_untested_agent_edit_has_its_own_reason(toy):
    rec = Recorder.start(toy)
    rec.run_tests()
    rec.write_file("shop/utils.py", (toy / "shop/utils.py").read_text(encoding="utf-8").replace("cents // 100", "cents // 10 // 10"))
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE" and "AGENT_EDIT_UNTESTED" in codes(d)


def test_decide_is_deterministic(run):
    toy, rec = run
    edit(toy, "shop/config.py", "return 0.10", "return 0.12")
    a, b = decide(toy, rec), decide(toy, rec)
    assert a.model_dump() == b.model_dump()


def test_non_python_data_file_is_a_documented_blind_spot(toy):
    rec = Recorder.start(toy)
    rec.run_tests()
    edit(toy, "shop/loyalty.json", '"gold": 3', '"gold": 4')
    d = decide(toy, rec)
    assert d.decision == "CONTINUE"        # coverage.py cannot see JSON files: this limit is stated in the docs
