"""`changeguard experiments ...` sub-commands (Developer 2)."""
from __future__ import annotations

from typing import Optional

import typer

app = typer.Typer(help="Generate scenarios, run approaches, build the report.", no_args_is_help=True)
CHOICES = ["git", "composition", "changeguard", "changeguard-r1", "all"]


@app.command()
def generate(only: Optional[str] = typer.Option(None, help="only scenarios whose id contains this text")):
    """Write scenario.json + truth.json for every scenario (deterministic)."""
    from experiments.generator.build import generate as gen
    ids = gen(only=only)
    typer.echo(f"generated {len(ids)} scenarios")


@app.command()
def run(approach: str = typer.Option("all", help="git | composition | changeguard | changeguard-r1 | all"),
        repeats: int = typer.Option(3, help="decide() repeats per scenario (timing + determinism)"),
        only: Optional[str] = typer.Option(None, help="only scenarios whose id contains this text")):
    """Run one approach (or all) on every scenario; writes experiments/results/<approach>/<id>.json."""
    from experiments.baselines import APPROACHES
    from experiments.generator.build import SCENARIO_DIR
    from experiments.runner import run_approach
    if approach not in CHOICES:
        raise typer.BadParameter(f"choose from {CHOICES}")
    ids = sorted(p.name for p in SCENARIO_DIR.iterdir() if (p / "scenario.json").exists())
    if only:
        ids = [i for i in ids if only in i]
    if not ids:
        raise typer.Exit("no scenarios found - run `changeguard experiments generate` first")
    for a in (APPROACHES if approach == "all" else [approach]):
        run_approach(a, ids, repeats)


@app.command()
def report(repeats: int = typer.Option(3)):
    """Score all results against truth.json; writes summary.json, scenarios/*.json and report.html."""
    from experiments.report import build_report
    out = build_report(repeats=repeats)
    typer.echo(f"report written to {out}")
