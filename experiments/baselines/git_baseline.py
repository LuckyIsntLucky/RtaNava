"""Baseline A: Git only. Knows nothing about the ledger.

  no diff against the checkpoint commit                    -> CONTINUE
  a changed file is also a file the agent changed (by git) -> ESCALATE
  otherwise                                                -> REVALIDATE with a FULL test run
"""
from __future__ import annotations

from changeguard.models import Decision, RecoveryInput, Reason
from experiments.suite import git_changed_between, git_status_changes


class GitBaseline:
    name = "git"

    def decide(self, inp: RecoveryInput) -> Decision:
        repo = inp.repo_path
        changed = git_status_changes(repo)            # working tree vs checkpoint commit (HEAD)
        if not changed:
            return Decision(approach=self.name, decision="CONTINUE", summary="git: no diff since the checkpoint")
        agent_files = git_changed_between(repo, inp.base_commit, inp.checkpoint_commit) if inp.base_commit else set()
        overlap = sorted(set(changed) & agent_files)
        if overlap:
            return Decision(approach=self.name, decision="ESCALATE", reread_files=[],
                            summary="git: changed files overlap files the agent changed: " + ", ".join(overlap))
        return Decision(approach=self.name, decision="REVALIDATE", rerun_all=True,
                        summary=f"git: {len(changed)} changed file(s); rerun the full suite")
