"""Writes contracts/v1/schemas/*.json from the Pydantic models, and examples/*.json from real results.

    python -m changeguard.export_contracts            # schemas only
    python -m changeguard.export_contracts --examples # also copy example files from experiments/results/report
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "contracts" / "v1"


def export_schemas() -> list[str]:
    from changeguard.models import Decision, RecoveryInput, TimelineEvent
    from experiments.models import ExperimentSummary, Scenario, ScenarioDetail, ScenarioSummary, Truth
    models = {"Decision": Decision, "RecoveryInput": RecoveryInput, "TimelineEvent": TimelineEvent,
              "Scenario": Scenario, "Truth": Truth, "ScenarioSummary": ScenarioSummary,
              "ScenarioDetail": ScenarioDetail, "ExperimentSummary": ExperimentSummary}
    out = CONTRACTS / "schemas"
    out.mkdir(parents=True, exist_ok=True)
    for name, m in models.items():
        (out / f"{name}.schema.json").write_text(json.dumps(m.model_json_schema(), indent=2) + "\n", encoding="utf-8")
    return sorted(models)


def export_examples() -> list[str]:
    report = ROOT / "experiments" / "results" / "report"
    ex = CONTRACTS / "examples"
    ex.mkdir(parents=True, exist_ok=True)
    pick = {"decision_continue.json": "07_irrelevant_notes", "decision_revalidate.json": "01_read_changed_tax_rate",
            "decision_escalate.json": "04_overlap_same_symbol"}
    done = []
    for fname, sid in pick.items():
        p = report / "scenarios" / f"{sid}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))["decisions"]["changeguard"]
            (ex / fname).write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
            done.append(fname)
    for src, dst in [("summary.json", "experiment_summary.json"), ("scenarios.json", "scenarios_index.json"),
                     ("scenarios/01_read_changed_tax_rate.json", "scenario_detail.json")]:
        if (report / src).exists():
            (ex / dst).write_text((report / src).read_text(encoding="utf-8"), encoding="utf-8")
            done.append(dst)
    return done


if __name__ == "__main__":
    print("schemas:", export_schemas())
    if "--examples" in sys.argv:
        print("examples:", export_examples())
