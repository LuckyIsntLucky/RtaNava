"""Turn a Decision into a human-readable explanation (deterministic template, no LLM)."""
from __future__ import annotations

from .models import Decision


def explain_decision(d: Decision) -> str:
    lines = [f"DECISION: {d.decision}", d.summary, ""]
    lines.append("Why:")
    for r in d.reasons:
        lines.append(f"  [{r.code}] {r.message}")
    interruption = [c for c in d.changes if c.phase == "interruption"]
    agent = [c for c in d.changes if c.phase == "agent"]
    lines += ["", "What changed:"]
    for c in agent:
        lines.append(f"  - {c.file} {c.kind} by the agent" + (f" ({', '.join(c.symbols)})" if c.symbols else ""))
    for c in interruption:
        tag = " [format only]" if c.format_only else ""
        lines.append(f"  - {c.file} {c.kind} during the interruption by {c.actor}"
                     + (f" ({', '.join(c.symbols)})" if c.symbols else "") + tag)
    if not d.changes:
        lines.append("  (no changes)")
    lines += ["", f"Stale evidence: {len(d.stale_evidence)}   Still fresh: {len(d.fresh_evidence)}"]
    for e in d.stale_evidence:
        lines.append(f"  - {e.kind}: {e.subject}  <- {', '.join(e.reason_codes)}")
    lines += ["", "Next steps:"]
    if d.decision == "CONTINUE":
        lines.append("  - Resume. Nothing needs to be re-read or re-run.")
    else:
        verb = "Resolve first (human decision needed)" if d.decision == "ESCALATE" else "Before resuming"
        if d.reread_files:
            lines.append(f"  - {verb}: re-read {', '.join(d.reread_files)}")
        if d.rerun_all:
            lines.append(f"  - {verb}: re-run the FULL test suite")
        elif d.tests_to_rerun:
            lines.append(f"  - {verb}: re-run {len(d.tests_to_rerun)} test(s): " + ", ".join(d.tests_to_rerun[:6])
                         + (" ..." if len(d.tests_to_rerun) > 6 else ""))
        if d.decision == "ESCALATE":
            lines.append("  - Do NOT let the agent overwrite the changed files until a human has reviewed them.")
    return "\n".join(lines)
