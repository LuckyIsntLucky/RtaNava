"""`changeguard experiments generate`: writes experiments/scenarios/<id>/{scenario.json,truth.json}."""
from __future__ import annotations

import json
from pathlib import Path

from experiments.generator.families import build_scenarios
from experiments.generator.truth import build_truth

SCENARIO_DIR = Path(__file__).resolve().parent.parent / "scenarios"


def generate(out_dir: Path = SCENARIO_DIR, only: str | None = None) -> list[str]:
    ids = []
    for sc in build_scenarios():
        if only and only not in sc.scenario_id:
            continue
        d = out_dir / sc.scenario_id
        d.mkdir(parents=True, exist_ok=True)
        (d / "scenario.json").write_text(sc.model_dump_json(indent=2), encoding="utf-8")
        (d / "truth.json").write_text(build_truth(sc).model_dump_json(indent=2), encoding="utf-8")
        ids.append(sc.scenario_id)
    return ids
