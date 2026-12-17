"""MockRecoverer: lets Developer 2 build and test the whole experiment pipeline BEFORE the real engine exists.

It returns a fixed example Decision from contracts/v1/examples/ (CONTINUE by default). Not an evaluated approach.
"""
from __future__ import annotations

from pathlib import Path

from changeguard.models import Decision, RecoveryInput

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts" / "v1" / "examples"


class MockRecoverer:
    def __init__(self, decision: str = "CONTINUE"):
        self.name = "mock"
        self.decision = decision.upper()

    def decide(self, inp: RecoveryInput) -> Decision:
        d = Decision.model_validate_json((EXAMPLES / f"decision_{self.decision.lower()}.json").read_text(encoding="utf-8"))
        return d.model_copy(update={"approach": self.name})
