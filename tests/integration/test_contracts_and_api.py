"""Contract tests: example JSON files validate against the shared models; API serves the report JSON."""
import json
from pathlib import Path

import pytest

from changeguard.models import Decision
from experiments.models import ExperimentSummary, ScenarioDetail

C = Path(__file__).resolve().parents[2] / "contracts" / "v1"
pytestmark = pytest.mark.skipif(not (C / "examples").exists(), reason="run `python -m changeguard.export_contracts --examples`")


@pytest.mark.parametrize("name", ["decision_continue", "decision_revalidate", "decision_escalate"])
def test_decision_examples_validate(name):
    Decision.model_validate_json((C / "examples" / f"{name}.json").read_text(encoding="utf-8"))


def test_summary_and_detail_examples_validate():
    ExperimentSummary.model_validate_json((C / "examples" / "experiment_summary.json").read_text(encoding="utf-8"))
    ScenarioDetail.model_validate_json((C / "examples" / "scenario_detail.json").read_text(encoding="utf-8"))


def test_schema_files_are_current():
    """A schema file that differs from the model means someone changed a model without re-exporting."""
    for name, model in {"Decision": Decision, "ExperimentSummary": ExperimentSummary}.items():
        on_disk = json.loads((C / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
        assert on_disk == model.model_json_schema(), f"re-run: python -m changeguard.export_contracts ({name})"


def test_api_serves_example_report(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "summary.json").write_text((C / "examples" / "experiment_summary.json").read_text(encoding="utf-8"))
    (tmp_path / "scenarios.json").write_text((C / "examples" / "scenarios_index.json").read_text(encoding="utf-8"))
    (tmp_path / "scenarios" / "demo.json").write_text((C / "examples" / "scenario_detail.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("CHANGEGUARD_REPORT_DIR", str(tmp_path))
    from changeguard.api.app import app
    c = TestClient(app)
    assert c.get("/api/health").json()["status"] == "ok"
    assert isinstance(c.get("/api/scenarios").json(), list)
    assert c.get("/api/scenarios/demo").status_code == 200
    assert c.get("/api/scenarios/missing").status_code == 404
    assert c.get("/api/scenarios/bad.id").status_code == 400
    assert "approaches" in c.get("/api/experiments/summary").json()
