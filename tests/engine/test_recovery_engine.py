"""End-to-end engine tests on a copy of the toy repo (they run real pytest + coverage inside the copy)."""
import pytest

from rtanava.engine import ChangeGuardRecoverer
from rtanava.models import RecoveryInput
from rtanava.recorder import Recorder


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


# ---------------- new / deleted files ----------------
def test_deleted_file_the_agent_read_makes_the_observation_stale(run):
    toy, rec = run
    (toy / "shop" / "config.py").unlink()
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE" and "OBS_FILE_CHANGED" in codes(d)


def test_deleted_file_the_agent_edited_escalates(toy):
    rec = Recorder.start(toy)
    rec.write_file("shop/utils.py", (toy / "shop/utils.py").read_text(encoding="utf-8").replace(
        "cents // 100", "cents // 10 // 10"))
    rec.run_tests()
    (toy / "shop" / "utils.py").unlink()
    d = decide(toy, rec)
    assert d.decision == "ESCALATE" and "EDIT_OVERLAP" in codes(d)


def test_deleted_file_a_recorded_test_executed_is_a_stale_test(run):
    toy, rec = run
    (toy / "shop" / "inventory.py").unlink()
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE" and "TEST_DEP_CHANGED" in codes(d)
    assert "tests/test_inventory.py::test_in_stock" in d.tests_to_rerun


@pytest.mark.parametrize("action", ["add_docs", "delete_docs", "add_unreferenced_module"])
def test_irrelevant_new_or_deleted_files_do_not_change_the_decision(run, action):
    toy, rec = run
    if action == "add_docs":
        (toy / "docs" / "extra.md").write_text("x", encoding="utf-8")
    elif action == "delete_docs":
        (toy / "docs" / "notes.md").unlink()
    else:
        (toy / "shop" / "shipping.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    d = decide(toy, rec)
    assert d.decision == "CONTINUE"
    assert "NEW_OR_DELETED_FILE" in codes(d)


def test_new_root_conftest_that_changes_behaviour_forces_revalidation(run):
    toy, rec = run
    (toy / "conftest.py").write_text("import pytest\n", encoding="utf-8")
    d = decide(toy, rec)
    assert d.decision == "REVALIDATE" and "NEW_OR_DELETED_FILE" in codes(d)
    assert len(d.tests_to_rerun) == 13


def test_relevance_rules_unit():
    from rtanava.relevance import added_file_relevance as rel
    assert rel("conftest.py", []) and rel("tests/conftest.py", []) and rel("pytest.ini", [])
    assert rel("json.py", []) and rel("tests/random.py", ["tests"])
    assert rel("shop/json.py", ["tests"]) is None
    assert rel("shop/shipping.py", ["tests"]) is None and rel("docs/x.md", []) is None


def test_coverage_paths_with_backslashes_are_normalised(tmp_path):
    from rtanava.testdeps import _norm

    assert _norm("shop\\cart.py", tmp_path) == "shop/cart.py"
    assert _norm(".\\tests\\conftest.py", tmp_path) == "tests/conftest.py"


def test_shared_conftest_fixture_is_attributed_to_every_test_that_uses_it(toy):
    """Regression: Python 3.15 default coverage tracer drops repeated fixture contexts."""
    from rtanava.testdeps import pytest_env, run_pytest

    assert pytest_env()["COVERAGE_CORE"] == "ctrace"

    res = run_pytest(toy, coverage=True)
    assert res.returncode == 0

    fixture_users = {
        "tests/test_cart.py::test_total",
        "tests/test_cart.py::test_count",
        "tests/test_cart.py::test_cart_limit",
        "tests/test_pricing.py::test_base_price",
        "tests/test_pricing.py::test_book_discount",
        "tests/test_pricing.py::test_price_includes_tax",
    }
    with_conftest = {
        test for test, files in res.deps.items() if "tests/conftest.py" in files
    }
    assert with_conftest == fixture_users


def test_non_ascii_test_output_does_not_break_the_runner(toy):
    """The runner should handle non-ASCII pytest output on Windows."""
    (toy / "tests" / "test_unicode.py").write_text(
        "def test_unicode():\n    print('caf\\u00e9 \\u2713 \\u4e2d\\u6587')\n    assert True\n",
        encoding="utf-8",
    )

    rec = Recorder.start(toy)
    outcomes = rec.run_tests(["tests/test_unicode.py"])
    rec.close()

    assert outcomes == {"tests/test_unicode.py::test_unicode": "passed"}


def test_open_reader_reads_raw_facts_and_rejects_a_missing_ledger(tmp_path):
    from rtanava.ledger.db import Ledger, open_reader

    path = tmp_path / "ledger.db"
    ledger = Ledger(path)
    ledger.create_run("run-1", tmp_path)
    ledger.add_event("run-1", "READ", path="shop/auth.py", hash_after="abc")
    ledger.add_event("run-1", "WRITE", path="shop/cart.py", hash_after="def")
    ledger.close()

    reader = open_reader(path)
    try:
        assert reader.run_exists("run-1")
        assert reader.read_files("run-1") == {"shop/auth.py": "abc"}
        assert reader.agent_written_files("run-1") == {"shop/cart.py": "def"}
        assert reader.tested_ids("run-1") == []
    finally:
        reader.close()

    with pytest.raises(FileNotFoundError):
        open_reader(tmp_path / "missing.db")
