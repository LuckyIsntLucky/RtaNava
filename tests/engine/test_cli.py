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
