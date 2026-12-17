"""Read-only API over the experiment report JSON. No writes, no database access.

    uvicorn changeguard.api.app:app --port 8000

CHANGEGUARD_REPORT_DIR overrides the folder (default: experiments/results/report).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from changeguard.constants import SCHEMA_VERSION

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "experiments" / "results" / "report"


def report_dir() -> Path:
    return Path(os.environ.get("CHANGEGUARD_REPORT_DIR", DEFAULT_DIR))


app = FastAPI(title="ChangeGuard (read-only)", version=SCHEMA_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET"], allow_headers=["*"])


def _load(path: Path):
    if not path.is_file():
        raise HTTPException(404, f"{path.name} not found - run `changeguard experiments report` first")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/health")
def health():
    return {"status": "ok", "schema_version": SCHEMA_VERSION, "report_present": (report_dir() / "summary.json").is_file()}


@app.get("/api/scenarios")
def scenarios():
    return _load(report_dir() / "scenarios.json")


@app.get("/api/scenarios/{sid}")
def scenario(sid: str):
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", sid):          # never let the id build an arbitrary path
        raise HTTPException(400, "bad scenario id")
    return _load(report_dir() / "scenarios" / f"{sid}.json")


@app.get("/api/experiments/summary")
def summary():
    return _load(report_dir() / "summary.json")
