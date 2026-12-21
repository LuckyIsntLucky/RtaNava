"""Boundary checks from the Shared Integration Guide: imports, independence, oracle never opened.

D1 code must not depend on D2 code. The two allowed crossings are optional and lazy:
`rtanava/cli.py` attaches the experiments sub-app inside a `try`, and
`rtanava/export_contracts.py` imports the experiment models inside a function.
Approaches (baselines and the engine) must never import or open the oracle or truth files.
"""
from __future__ import annotations

import ast
import builtins
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RTANAVA = ROOT / "rtanava"
EXPERIMENTS = ROOT / "experiments"
BASELINES = EXPERIMENTS / "baselines"
ALLOWED_EXPERIMENTS_IMPORTERS = {"cli.py", "export_contracts.py"}


def _py_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*.py") if "__pycache__" not in p.parts)


def _imports(tree: ast.AST) -> set[str]:
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def _imported_modules(path: Path) -> set[str]:
    return _imports(ast.parse(path.read_text(encoding="utf-8")))


def test_engine_and_its_helpers_never_import_experiments():
    for path in _py_files(RTANAVA):
        if path.relative_to(RTANAVA).as_posix() in ALLOWED_EXPERIMENTS_IMPORTERS:
            continue
        bad = {m for m in _imported_modules(path) if m == "experiments" or m.startswith("experiments.")}
        assert not bad, f"{path.relative_to(ROOT)} imports {sorted(bad)}"


def test_export_contracts_imports_experiments_only_inside_a_function():
    path = RTANAVA / "export_contracts.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    top_level = _imports(ast.Module(body=[n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))],
                                     type_ignores=[]))
    bad = {m for m in top_level if m == "experiments" or m.startswith("experiments.")}
    assert not bad, f"export_contracts imports experiments at module level: {sorted(bad)}"
    assert "experiments.models" in _imports(tree)


def test_cli_imports_experiments_only_inside_try():
    path = RTANAVA / "cli.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    guarded: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Try):
            guarded |= {m for m in _imports(node) if m == "experiments" or m.startswith("experiments.")}
    all_experiments = {m for m in _imports(tree) if m == "experiments" or m.startswith("experiments.")}
    assert "experiments.cli" in guarded
    assert all_experiments == guarded


def test_baselines_never_mention_oracle_or_truth():
    for path in _py_files(BASELINES):
        text = path.read_text(encoding="utf-8").lower()
        assert "oracle" not in text, f"{path.name} mentions the oracle"
        assert "truth" not in text, f"{path.name} mentions truth"


def test_runner_and_baselines_never_import_oracle_or_truth():
    for path in [EXPERIMENTS / "runner.py", *_py_files(BASELINES)]:
        bad = {m for m in _imported_modules(path) if "oracle" in m or "truth" in m}
        assert not bad, f"{path.relative_to(ROOT)} imports {sorted(bad)}"


def test_all_public_modules_import_in_a_fresh_interpreter_without_cycles():
    code = (
        "import rtanava.cli, rtanava.engine, rtanava.export_contracts, rtanava.api.app; "
        "import experiments.cli, experiments.runner, experiments.report, experiments.metrics"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    assert result.returncode == 0, result.stderr


def test_no_approach_opens_truth_json_during_a_run(monkeypatch):
    """Run the real runner with the mock approach and fail on any read of truth.json or the scenarios folder."""
    from experiments.generator.build import SCENARIO_DIR
    from experiments.models import Scenario
    from experiments.runner import run_scenario

    forbidden_dir = SCENARIO_DIR.resolve()
    real_open = builtins.open
    real_io_open = io.open

    def _check(file):
        if isinstance(file, (str, bytes, Path)):
            p = Path(file).resolve()
            assert p.name != "truth.json", f"an approach tried to open {p}"
            assert forbidden_dir not in p.parents, f"an approach tried to read the scenario folder: {p}"

    def guarded_open(file, *args, **kwargs):
        _check(file)
        return real_open(file, *args, **kwargs)

    def guarded_io_open(file, *args, **kwargs):
        _check(file)
        return real_io_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_io_open)

    scenario = Scenario(scenario_id="boundary_demo", family="boundary", variant="demo",
                        description="boundary test: approaches must not read ground truth")
    result = run_scenario(scenario, "mock", repeats=1)
    assert result.decision.approach == "mock"
    assert result.decision.decision in ("CONTINUE", "REVALIDATE", "ESCALATE")
