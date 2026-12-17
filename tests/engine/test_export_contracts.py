"""Schema export tests: --engine-only and --strict work with or without Developer 2's models."""
import sys

import pytest

import rtanava.export_contracts as ec


def _hide_experiment_models(monkeypatch):
    monkeypatch.setitem(sys.modules, "experiments.models", None)


def _schema_files(tmp_path):
    return sorted(p.name for p in (tmp_path / "schemas").iterdir())


def test_engine_only_exports_engine_schemas_without_experiments(tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "CONTRACTS", tmp_path)
    _hide_experiment_models(monkeypatch)
    names = ec.export_schemas(engine_only=True)
    assert names == ["Decision", "RecoveryInput", "TimelineEvent"]
    assert _schema_files(tmp_path) == [
        "Decision.schema.json",
        "RecoveryInput.schema.json",
        "TimelineEvent.schema.json",
    ]


def test_all_schemas_export_when_experiment_models_are_available(tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "CONTRACTS", tmp_path)
    names = ec.export_schemas()
    assert names == [
        "Decision",
        "ExperimentSummary",
        "RecoveryInput",
        "Scenario",
        "ScenarioDetail",
        "ScenarioSummary",
        "TimelineEvent",
        "Truth",
    ]
    assert len(_schema_files(tmp_path)) == 8


def test_missing_experiment_models_are_skipped_by_default(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ec, "CONTRACTS", tmp_path)
    _hide_experiment_models(monkeypatch)
    names = ec.export_schemas()
    assert names == ["Decision", "RecoveryInput", "TimelineEvent"]
    assert "skipped experiment schemas" in capsys.readouterr().out


def test_strict_fails_when_experiment_models_are_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "CONTRACTS", tmp_path)
    _hide_experiment_models(monkeypatch)
    with pytest.raises(ModuleNotFoundError):
        ec.export_schemas(strict=True)
    assert not (tmp_path / "schemas").exists()
