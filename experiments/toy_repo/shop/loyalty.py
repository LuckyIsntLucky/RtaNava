import json
from pathlib import Path


def points_multiplier(tier):
    data = json.loads((Path(__file__).parent / "loyalty.json").read_text(encoding="utf-8"))
    return data.get(tier, 1)
