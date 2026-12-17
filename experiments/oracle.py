"""The fixed oracle: Truth facts -> expected decision and expected reason codes.

The oracle is a written-down rule set, identical for every approach. It encodes the project's
SAFETY SEMANTICS (what a careful human would want). It is not discovered real-world truth.
"""
from __future__ import annotations

from changeguard.constants import MASS_CHANGE_THRESHOLD
from experiments.models import Truth

INFORMATIONAL = {"FORMAT_ONLY", "NEW_OR_DELETED_FILE"}


def conditions(t: Truth) -> dict[str, bool]:
    """Which reason codes are TRUE for this scenario (from truth facts only)."""
    real = [c for c in t.interruption_changes if not c.format_only]
    return {
        "LEDGER_INCOMPLETE": t.unobserved_agent_activity and bool(real),
        "EDIT_OVERLAP": bool(t.overlap_files),
        "EDIT_REVERTED": bool(t.reverted_files),
        "MASS_CHANGE": len(t.interruption_changes) > MASS_CHANGE_THRESHOLD,
        "OBS_CHANGED": bool(t.stale_observations),          # OBS_SYMBOL_CHANGED (R2) or OBS_FILE_CHANGED (R1)
        "TEST_DEP_CHANGED": bool(t.stale_tests),
        "AGENT_EDIT_UNTESTED": bool(t.untested_edit_files),
        "DISJOINT_EDIT": bool(t.disjoint_external_on_agent_files),
    }


def expected_decision(t: Truth) -> str:
    c = conditions(t)
    if c["LEDGER_INCOMPLETE"] or c["EDIT_OVERLAP"] or c["EDIT_REVERTED"] or c["MASS_CHANGE"]:
        return "ESCALATE"
    if c["OBS_CHANGED"] or c["TEST_DEP_CHANGED"] or c["AGENT_EDIT_UNTESTED"] or c["DISJOINT_EDIT"]:
        return "REVALIDATE"
    return "CONTINUE"


def required_codes(t: Truth) -> list[list[str]]:
    """A list of any-of groups; every group must be satisfied by the approach's reason codes."""
    c, groups = conditions(t), []
    for code in ("LEDGER_INCOMPLETE", "EDIT_OVERLAP", "EDIT_REVERTED", "MASS_CHANGE",
                 "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED"):
        if c[code]:
            groups.append([code])
    if c["OBS_CHANGED"]:
        groups.append(["OBS_SYMBOL_CHANGED", "OBS_FILE_CHANGED"])
    if expected_decision(t) == "CONTINUE":
        groups.append(["NO_RELEVANT_CHANGE"])
    return groups


def allowed_codes(t: Truth) -> set[str]:
    """Codes that may appear without being wrong: everything required + informational ones."""
    allowed = set(INFORMATIONAL)
    for g in required_codes(t):
        allowed.update(g)
    # a disjoint external edit to an agent-edited file may be reported as a stale test / observation
    allowed.update({"TEST_DEP_CHANGED", "OBS_FILE_CHANGED", "OBS_SYMBOL_CHANGED"} if
                   conditions(t)["DISJOINT_EDIT"] else set())
    return allowed


def explanation_failures(t: Truth, reason_codes: list[str]) -> list[str]:
    got, fails = set(reason_codes), []
    for g in required_codes(t):
        if not got.intersection(g):
            fails.append("missing " + "/".join(g))
    for code in sorted(got - allowed_codes(t)):
        fails.append("unsupported " + code)
    return fails
