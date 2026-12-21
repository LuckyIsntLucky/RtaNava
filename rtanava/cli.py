"""RtaNava command line interface (Typer).

    rtanava start      begin recording a run (takes the BASE snapshot)
    rtanava record     read | edit | test | untracked  (called by an agent or its hooks)
    rtanava snapshot   show what differs from where the agent left the repo
    rtanava decide     CONTINUE / REVALIDATE / ESCALATE for the current repo state
    rtanava explain    re-print the explanation of the latest decision
    rtanava experiments ...   (owned by Developer 2, see experiments/cli.py)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer

from .engine import ChangeGuardRecoverer
from .explain import explain_decision
from .ledger.db import Ledger
from .models import Decision, RecoveryInput
from .recorder import Recorder, default_ledger_path
from .snapshot import diff_snapshots, take_snapshot

app = typer.Typer(help="Agent-aware recovery after interruptions.", no_args_is_help=True, add_completion=False)
record_app = typer.Typer(help="Record agent activity.", no_args_is_help=True)
app.add_typer(record_app, name="record")

Repo = typer.Option(".", "--repo", "-r", help="Path of the repository.")
Db = typer.Option(None, "--db", help="Ledger path (default: <repo>/.changeguard/ledger.db).")
Run = typer.Option(None, "--run", help="Run id (default: the latest run).")


def _db(repo: Path, db: Optional[Path]) -> Path:
    return Path(db) if db else default_ledger_path(repo)


def _require_run(ledger: Ledger, run: Optional[str]) -> str:
    """Return the requested or latest run id, or stop with a clear message when there is none."""
    run_id = run or ledger.latest_run_id()
    if not run_id or not ledger.run_exists(run_id):
        ledger.close()
        typer.echo("no run found - start one with `rtanava start` first")
        raise typer.Exit(1)
    return run_id


@app.command()
def start(repo: Path = Repo, db: Optional[Path] = Db, run_id: Optional[str] = typer.Option(None, "--run-id"),
          late_start: bool = typer.Option(False, "--late-start", help="Recording began after the agent had already started.")):
    """Begin a run: take the BASE snapshot and create the ledger."""
    rec = Recorder.start(repo, _db(repo, db), run_id=run_id, late_start=late_start)
    typer.echo(f"started run {rec.run_id}  ({len(take_snapshot(repo).files)} files, ledger: {_db(repo, db)})")
    rec.close()


@record_app.command("read")
def record_read(path: str, symbol: List[str] = typer.Option([], "--symbol", "-s", help="Symbols the agent relied on."),
                repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run):
    """Record that the agent read PATH."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    rec.read_file(path, symbol)
    typer.echo(f"recorded read of {path}" + (f" (symbols: {', '.join(symbol)})" if symbol else ""))
    rec.close()


@record_app.command("edit")
def record_edit(path: str, repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run):
    """Record that the agent already edited PATH (compares disk with the ledger's expectation)."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    typer.echo(f"recorded edit of {path}" if rec.record_edit(path) else f"{path}: no difference from the ledger, nothing recorded")
    rec.close()


@record_app.command("test")
def record_test(tests: List[str] = typer.Argument(None), repo: Path = Repo, db: Optional[Path] = Db,
                run: Optional[str] = Run):
    """Run pytest (all tests, or the given node ids) and record outcomes and dependencies."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    out = rec.run_tests(list(tests) if tests else None)
    passed = sum(1 for v in out.values() if v == "passed")
    typer.echo(f"recorded {len(out)} test results ({passed} passed)")
    rec.close()


@record_app.command("untracked")
def record_untracked(note: str = typer.Option("", "--note"), repo: Path = Repo, db: Optional[Path] = Db,
                     run: Optional[str] = Run):
    """Record that the agent did something the ledger cannot see (e.g. an arbitrary shell command)."""
    rec = Recorder.attach(repo, _db(repo, db), run)
    rec.mark_untracked(note)
    typer.echo("ledger marked incomplete")
    rec.close()


@app.command()
def snapshot(repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run,
             label: Optional[str] = typer.Option(None, "--label", help="Also save the snapshot under this name.")):
    """Show which files differ from where the agent left the repository."""
    ledger = Ledger(_db(repo, db))
    run_id = _require_run(ledger, run)
    expected, current = ledger.expected_manifest(run_id), take_snapshot(repo)
    if label:
        ledger.save_snapshot(run_id, label, current)
    diff = diff_snapshots(expected, current)
    typer.echo(f"run {run_id}: {len(current.files)} files, {len(diff)} differ from the ledger's expected state")
    for p, k in diff.items():
        typer.echo(f"  {k:9s} {p}")
    ledger.close()


@app.command()
def decide(repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run,
           level: str = typer.Option("R2", "--level", help="Observation freshness level: R1 or R2."),
           as_json: bool = typer.Option(False, "--json", help="Print the Decision as JSON.")):
    """Decide CONTINUE / REVALIDATE / ESCALATE for the repository as it is now."""
    ledger = Ledger(_db(repo, db))
    run_id = _require_run(ledger, run)
    ledger.close()
    dec = ChangeGuardRecoverer(level).decide(RecoveryInput(repo_path=str(repo), ledger_path=str(_db(repo, db)),
                                                           run_id=run_id))
    typer.echo(dec.model_dump_json(indent=2) if as_json else explain_decision(dec))


@app.command()
def explain(repo: Path = Repo, db: Optional[Path] = Db, run: Optional[str] = Run):
    """Re-print the explanation of the latest stored decision."""
    ledger = Ledger(_db(repo, db))
    run_id = _require_run(ledger, run)
    body = ledger.latest_decision(run_id)
    ledger.close()
    if body is None:
        typer.echo("no decision stored yet - run `rtanava decide` first")
        raise typer.Exit(1)
    typer.echo(explain_decision(Decision.model_validate(body)))


# Developer 2's sub-application is attached if it exists, so Dev 1 can run without it.
try:  # pragma: no cover - trivial wiring
    from experiments.cli import app as experiments_app
    app.add_typer(experiments_app, name="experiments")
except Exception as exc:                        # missing OR broken (Developer 2's code may be unfinished)
    _why = f"{type(exc).__name__}: {exc}"

    @app.command("experiments")
    def _experiments_unavailable() -> None:
        """(unavailable) experiments package could not be imported."""
        typer.echo(f"experiments commands are unavailable: {_why}")
        raise typer.Exit(1)

if __name__ == "__main__":
    app()
