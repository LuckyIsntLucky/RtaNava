"""Recovery policy: deterministic rules, no machine learning, no LLM.

    ESCALATE    ledger incomplete AND a relevant change exists      -> LEDGER_INCOMPLETE
                an outside change overlaps an agent edit            -> EDIT_OVERLAP
                an outside change reverted an agent edit            -> EDIT_REVERTED
                more changed files than MASS_CHANGE_THRESHOLD       -> MASS_CHANGE
    REVALIDATE  any stale observation or stale test result          -> OBS_* / TEST_DEP_CHANGED
                a python edit by the agent no test has verified     -> AGENT_EDIT_UNTESTED
    CONTINUE    otherwise                                           -> NO_RELEVANT_CHANGE

All applicable reasons are reported, the decision is the most cautious one.
Informational reasons (FORMAT_ONLY, NEW_OR_DELETED_FILE) never change the decision on their own.
"""
from __future__ import annotations

from .constants import MASS_CHANGE_THRESHOLD
from .models import Change, Decision, Evidence, Reason


def _who(c: Change) -> str:
    return "externally" if c.actor == "external" else "by an unknown actor" if c.actor == "unknown" else "by the agent"


def apply_policy(*, approach: str, ledger_complete: bool, incomplete_note: str, changes: list[Change],
                 overlaps: list[Change], reverts: list[Change], evidence: list[Evidence],
                 untested_files: list[str], results: dict, relevant_files: dict[str, str] | None = None,
                 threshold: int = MASS_CHANGE_THRESHOLD) -> Decision:
    interruption = [c for c in changes if c.phase == "interruption"]
    relevant = [c for c in interruption if not c.format_only]
    reasons: list[Reason] = []
    esc = rev = False
    relevant_files = relevant_files or {}

    # ---- informational reasons ----
    for c in interruption:
        if c.format_only:
            reasons.append(Reason(code="FORMAT_ONLY", files=[c.file], change_ids=[c.change_id],
                                  message=f"{c.file} changed {_who(c)} but only in formatting/comments; ignored."))
        if c.kind in ("added", "deleted"):
            reasons.append(Reason(code="NEW_OR_DELETED_FILE", files=[c.file], change_ids=[c.change_id],
                                  message=f"{c.file} was {c.kind} {_who(c)}."))

    # ---- ESCALATE rules ----
    if not ledger_complete and relevant:
        esc = True
        reasons.append(Reason(code="LEDGER_INCOMPLETE", files=[c.file for c in relevant],
                              change_ids=[c.change_id for c in relevant],
                              message="The activity ledger is incomplete (" + (incomplete_note.strip("; ") or "unrecorded activity")
                                      + "), so changes cannot be attributed safely."))
    for c in overlaps:
        esc = True
        reasons.append(Reason(code="EDIT_OVERLAP", files=[c.file], change_ids=[c.change_id],
                              message=f"{c.file} was changed {_who(c)} in {', '.join(c.symbols) or 'the same file'}, "
                                      "which the agent also edited."))
    for c in reverts:
        esc = True
        reasons.append(Reason(code="EDIT_REVERTED", files=[c.file], change_ids=[c.change_id],
                              message=f"{c.file} was restored to its original content {_who(c)}, undoing the agent's edit."))
    if len(interruption) > threshold:
        esc = True
        reasons.append(Reason(code="MASS_CHANGE", files=[c.file for c in interruption],
                              change_ids=[c.change_id for c in interruption],
                              message=f"{len(interruption)} files changed during the interruption (limit {threshold})."))

    # ---- REVALIDATE rules ----
    stale = [e for e in evidence if e.status == "stale"]
    by_file = {c.file: c for c in interruption}
    for e in stale:
        if e.kind != "observation":
            continue
        f = e.files[0]
        c = by_file.get(f)
        sym = f" (symbols: {', '.join(c.symbols)})" if c and c.symbols else ""
        rev = True
        reasons.append(Reason(code=e.reason_codes[0], files=[f], evidence_ids=[e.evidence_id],
                              change_ids=[c.change_id] if c else [],
                              message=f"Observation {e.subject} is stale: {f} changed {_who(c) if c else ''}{sym}."))
    for code in ("TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED"):
        tests = [e for e in stale if e.kind == "test_result" and code in e.reason_codes]
        if tests:
            rev = True
            files = sorted({f for e in tests for f in e.files})
            names = [e.subject for e in tests]
            shown = ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
            what = ("were executed against files that changed outside the agent's recorded work"
                    if code == "TEST_DEP_CHANGED" else "ran before the agent edited the files they execute")
            reasons.append(Reason(code=code, files=files, evidence_ids=[e.evidence_id for e in tests],
                                  change_ids=[c.change_id for c in changes if c.file in files and c.phase ==
                                              ("interruption" if code == "TEST_DEP_CHANGED" else "agent")],
                                  message=f"{len(tests)} recorded test result(s) {what} ({', '.join(files)}): {shown}."))
    tests_to_rerun = sorted({e.subject for e in stale if e.kind == "test_result"})
    rerun_all = False
    # a NEW file that can change how already-run tests behave: nothing we recorded says which tests
    # it affects, so every recorded test result is treated as stale
    new_relevant = {c.file: relevant_files[c.file] for c in interruption
                    if c.kind == "added" and c.file in relevant_files}
    for f, why in sorted(new_relevant.items()):
        rev = True
        tests_to_rerun = sorted(set(tests_to_rerun) | set(results))
        reasons.append(Reason(code="NEW_OR_DELETED_FILE", files=[f],
                              change_ids=[c.change_id for c in interruption if c.file == f],
                              message=f"{f} was added and is relevant: {why}. All {len(results)} recorded "
                                      "test result(s) must be re-run."))
    for f in untested_files:
        rev = True
        dependents = sorted(t for t, i in results.items() if f in i["deps"])
        tests_to_rerun = sorted(set(tests_to_rerun) | set(dependents))
        if not dependents:
            rerun_all = True
        reasons.append(Reason(code="AGENT_EDIT_UNTESTED", files=[f],
                              change_ids=[c.change_id for c in changes if c.file == f and c.phase == "agent"],
                              message=f"The agent edited {f} but no later test run executed it."
                                      + ("" if dependents else " No recorded test covers it, so the full suite is needed.")))

    decision = "ESCALATE" if esc else "REVALIDATE" if rev else "CONTINUE"
    if decision == "CONTINUE":
        reasons.append(Reason(code="NO_RELEVANT_CHANGE",
                              message="No stale evidence or conflicting change was found; previous work is still reliable."))
    reread = sorted({e.files[0] for e in stale if e.kind == "observation"})
    summary = {
        "CONTINUE": "Safe to continue: nothing the agent relied on has changed.",
        "REVALIDATE": f"Revalidate first: {len(reread)} file(s) to re-read, "
                      f"{'the full suite' if rerun_all else str(len(tests_to_rerun)) + ' test(s)'} to re-run.",
        "ESCALATE": "Ask a human: " + "; ".join(sorted({r.code for r in reasons if r.code in
                    ('LEDGER_INCOMPLETE', 'EDIT_OVERLAP', 'EDIT_REVERTED', 'MASS_CHANGE')})) + ".",
    }[decision]
    return Decision(approach=approach, decision=decision, ledger_complete=ledger_complete, changes=changes,
                    stale_evidence=stale, fresh_evidence=[e for e in evidence if e.status == "fresh"],
                    tests_to_rerun=tests_to_rerun, rerun_all=rerun_all, reread_files=reread,
                    reasons=reasons, summary=summary)
