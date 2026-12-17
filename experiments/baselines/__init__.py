from experiments.baselines.composition import CompositionBaseline
from experiments.baselines.git_baseline import GitBaseline


def get_approach(name: str):
    from changeguard.engine import ChangeGuardRecoverer
    if name == "git":
        return GitBaseline()
    if name == "composition":
        return CompositionBaseline()
    if name == "changeguard":
        return ChangeGuardRecoverer(level="R2")
    if name == "changeguard-r1":
        return ChangeGuardRecoverer(level="R1")
    if name == "mock":
        from experiments.baselines.mock import MockRecoverer
        return MockRecoverer()
    raise ValueError(f"unknown approach {name!r}")


APPROACHES = ["git", "composition", "changeguard", "changeguard-r1"]
