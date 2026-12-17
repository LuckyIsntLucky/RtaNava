"""Tiny pytest plugin that writes {node id: outcome} to a JSON file.

Used as:  python -m pytest -p changeguard.pytest_plugin
Set the environment variable CHANGEGUARD_OUTCOMES to the output path.
Outcome is one of: passed, failed, error, skipped.
"""
import json
import os

_outcomes: dict[str, str] = {}


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "call":
        _outcomes[nodeid] = report.outcome            # passed / failed / skipped
    elif report.when == "setup" and report.outcome == "failed":
        _outcomes[nodeid] = "error"
    elif report.when == "setup" and report.outcome == "skipped":
        _outcomes[nodeid] = "skipped"
    elif report.when == "teardown" and report.outcome == "failed":
        _outcomes[nodeid] = "error"


def pytest_collectreport(report):
    if report.failed:
        _outcomes[report.nodeid or "<collection>"] = "error"


def pytest_sessionfinish(session):
    out = os.environ.get("CHANGEGUARD_OUTCOMES")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(_outcomes, fh, sort_keys=True)
