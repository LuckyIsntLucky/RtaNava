"""CLI wiring tests: the experiments sub-app is attached when it imports, and a stub shows when it fails."""
import importlib
import sys

from typer.testing import CliRunner

from rtanava.cli import app

runner = CliRunner()


def test_experiments_sub_app_is_attached_when_import_works():
    result = runner.invoke(app, ["experiments", "--help"])
    assert result.exit_code == 0
    assert "generate" in result.output.lower()
    assert "unavailable" not in result.output.lower()


def test_experiments_command_shows_error_when_import_fails(monkeypatch):
    import rtanava.cli as cli

    monkeypatch.setitem(sys.modules, "experiments.cli", None)
    try:
        importlib.reload(cli)
        result = runner.invoke(cli.app, ["experiments"])
        assert result.exit_code == 1
        assert "experiments commands are unavailable" in result.output
        assert "ModuleNotFoundError" in result.output

        help_result = runner.invoke(cli.app, ["--help"])
        assert "experiments" in help_result.output
    finally:
        monkeypatch.undo()
        importlib.reload(cli)


def test_commands_without_a_run_stop_with_a_clear_message(tmp_path):
    for command in ("decide", "snapshot", "explain"):
        result = runner.invoke(app, [command, "--repo", str(tmp_path)])
        assert result.exit_code == 1
        assert "no run found - start one with `rtanava start` first" in result.output
        assert "Traceback" not in result.output


def test_unknown_run_id_stops_with_a_clear_message(tmp_path):
    for command in ("decide", "snapshot", "explain"):
        result = runner.invoke(app, [command, "--repo", str(tmp_path), "--run", "run-missing"])
        assert result.exit_code == 1
        assert "no run found - start one with `rtanava start` first" in result.output
        assert "Traceback" not in result.output


def test_cli_flow_decides_and_explains_on_the_toy_repo(toy):
    import json

    def run(*args):
        result = runner.invoke(app, [*args, "--repo", str(toy)])
        assert result.exit_code == 0, result.output
        return result.output

    run("start", "--run-id", "run-demo")
    run("record", "read", "shop/config.py", "--run", "run-demo")
    run("record", "read", "shop/pricing.py", "--symbol", "price", "--run", "run-demo")
    run("record", "test", "--run", "run-demo")
    cart = toy / "shop" / "cart.py"
    cart.write_text(cart.read_text(encoding="utf-8").replace("return len(cart)", "return len(list(cart))"),
                    encoding="utf-8", newline="\n")
    run("record", "edit", "shop/cart.py", "--run", "run-demo")
    config = toy / "shop" / "config.py"
    config.write_text(config.read_text(encoding="utf-8").replace("return 0.10", "return 0.12"),
                      encoding="utf-8", newline="\n")

    decision = json.loads(run("decide", "--run", "run-demo", "--json"))
    assert decision["decision"] == "REVALIDATE"
    codes = {r["code"] for r in decision["reasons"]}
    assert {"OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED"} <= codes
    assert decision["reread_files"] == ["shop/config.py"]

    text = run("explain", "--run", "run-demo")
    assert "DECISION: REVALIDATE" in text
    assert "Next steps:" in text
