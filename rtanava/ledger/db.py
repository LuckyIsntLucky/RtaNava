"""The activity ledger: a small SQLite database.

Tables
------
runs          one row per agent run (+ whether the ledger is complete)
events        ordered log: START, READ, WRITE, TEST_RUN, UNTRACKED, INTERRUPT, DECISION
snapshots     named file-hash manifests (the "base" snapshot is taken at START)
blobs         content of python files, keyed by hash (so we can compare symbols later)
test_results  outcome of every test in every recorded test run
test_deps     which files each test executed (from coverage contexts)
decisions     every decision RtaNava made (JSON)
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..models import Snapshot, TimelineEvent

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, repo_path TEXT, created_at TEXT,
  ledger_complete INTEGER NOT NULL DEFAULT 1, incomplete_note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, kind TEXT NOT NULL, ts TEXT,
  path TEXT, symbols TEXT DEFAULT '[]', hash_before TEXT, hash_after TEXT, data TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, seq);
CREATE TABLE IF NOT EXISTS snapshots (
  run_id TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT, manifest TEXT NOT NULL,
  PRIMARY KEY (run_id, label)
);
CREATE TABLE IF NOT EXISTS blobs (sha TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS test_results (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, test_id TEXT NOT NULL, outcome TEXT NOT NULL,
  PRIMARY KEY (run_id, seq, test_id)
);
CREATE TABLE IF NOT EXISTS test_deps (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, test_id TEXT NOT NULL, file TEXT NOT NULL,
  is_global INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_deps ON test_deps(run_id, seq);
CREATE TABLE IF NOT EXISTS decisions (
  decision_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, created_at TEXT,
  approach TEXT, decision TEXT, body TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # ---- runs -------------------------------------------------------
    def create_run(self, run_id: str, repo_path: str, complete: bool = True, note: str = "") -> None:
        self.db.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                        (run_id, str(repo_path), _now(), 1 if complete else 0, note))
        self.db.commit()

    def run_exists(self, run_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone() is not None

    def latest_run_id(self) -> Optional[str]:
        r = self.db.execute("SELECT run_id FROM runs ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()
        return r["run_id"] if r else None

    def is_complete(self, run_id: str) -> bool:
        r = self.db.execute("SELECT ledger_complete FROM runs WHERE run_id=?", (run_id,)).fetchone()
        return bool(r["ledger_complete"]) if r else False

    def mark_incomplete(self, run_id: str, note: str) -> None:
        self.db.execute("UPDATE runs SET ledger_complete=0, incomplete_note=incomplete_note||? WHERE run_id=?",
                        (note + "; ", run_id))
        self.db.commit()

    # ---- events -----------------------------------------------------
    def add_event(self, run_id: str, kind: str, path: Optional[str] = None, symbols: Optional[list] = None,
                  hash_before: Optional[str] = None, hash_after: Optional[str] = None,
                  data: Optional[dict] = None) -> int:
        cur = self.db.execute(
            "INSERT INTO events (run_id,kind,ts,path,symbols,hash_before,hash_after,data) VALUES (?,?,?,?,?,?,?,?)",
            (run_id, kind, _now(), path, json.dumps(symbols or []), hash_before, hash_after,
             json.dumps(data or {})))
        self.db.commit()
        return int(cur.lastrowid)

    def events(self, run_id: str, kind: Optional[str] = None) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM events WHERE run_id=?", [run_id]
        if kind:
            q += " AND kind=?"
            args.append(kind)
        rows = self.db.execute(q + " ORDER BY seq", args).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["symbols"] = json.loads(d["symbols"] or "[]")
            d["data"] = json.loads(d["data"] or "{}")
            out.append(d)
        return out

    # ---- blobs & snapshots -------------------------------------------
    def put_blob(self, sha: str, content: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO blobs VALUES (?,?)", (sha, content))
        self.db.commit()

    def get_blob(self, sha: Optional[str]) -> Optional[str]:
        if not sha:
            return None
        r = self.db.execute("SELECT content FROM blobs WHERE sha=?", (sha,)).fetchone()
        return r["content"] if r else None

    def save_snapshot(self, run_id: str, label: str, snap: Snapshot) -> None:
        self.db.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?)",
                        (run_id, label, _now(), snap.model_dump_json()))
        self.db.commit()

    def get_snapshot(self, run_id: str, label: str) -> Optional[Snapshot]:
        r = self.db.execute("SELECT manifest FROM snapshots WHERE run_id=? AND label=?", (run_id, label)).fetchone()
        return Snapshot.model_validate_json(r["manifest"]) if r else None

    # ---- tests ---------------------------------------------------------
    def save_test_run(self, run_id: str, seq: int, outcomes: dict[str, str],
                      deps: dict[str, list[str]], global_files: list[str]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO test_results VALUES (?,?,?,?)",
                            [(run_id, seq, t, o) for t, o in outcomes.items()])
        rows = [(run_id, seq, t, f, 0) for t, fs in deps.items() for f in fs]
        rows += [(run_id, seq, "*", f, 1) for f in global_files]
        self.db.executemany("INSERT INTO test_deps VALUES (?,?,?,?,?)", rows)
        self.db.commit()

    def latest_test_results(self, run_id: str) -> dict[str, dict]:
        """{test_id: {outcome, seq, deps: [files], globals: [files]}} using each test's LATEST run."""
        out: dict[str, dict] = {}
        for r in self.db.execute("SELECT seq,test_id,outcome FROM test_results WHERE run_id=? ORDER BY seq", (run_id,)):
            out[r["test_id"]] = {"outcome": r["outcome"], "seq": r["seq"], "deps": [], "globals": []}
        by_seq: dict[int, dict] = {}
        for r in self.db.execute("SELECT seq,test_id,file,is_global FROM test_deps WHERE run_id=?", (run_id,)):
            d = by_seq.setdefault(r["seq"], {"deps": {}, "globals": []})
            if r["is_global"]:
                d["globals"].append(r["file"])
            else:
                d["deps"].setdefault(r["test_id"], []).append(r["file"])
        for t, info in out.items():
            d = by_seq.get(info["seq"], {"deps": {}, "globals": []})
            info["deps"] = sorted(d["deps"].get(t, []))
            info["globals"] = sorted(d["globals"])
        return out

    # ---- decisions -----------------------------------------------------
    def save_decision(self, run_id: str, approach: str, decision: str, body_json: str) -> None:
        self.db.execute("INSERT INTO decisions (run_id,created_at,approach,decision,body) VALUES (?,?,?,?,?)",
                        (run_id, _now(), approach, decision, body_json))
        self.db.commit()

    def latest_decision(self, run_id: str) -> Optional[dict]:
        r = self.db.execute("SELECT body FROM decisions WHERE run_id=? ORDER BY decision_id DESC LIMIT 1",
                            (run_id,)).fetchone()
        return json.loads(r["body"]) if r else None

    # ---- derived views -----------------------------------------------------
    def expected_manifest(self, run_id: str) -> Optional[Snapshot]:
        """Base snapshot + every recorded agent write = what the repo SHOULD look like at the checkpoint."""
        base = self.get_snapshot(run_id, "base")
        if base is None:
            return None
        files = dict(base.files)
        for ev in self.events(run_id, "WRITE"):
            p = ev["path"]
            if ev["hash_after"] is None:
                files.pop(p, None)
            else:
                from ..models import FileEntry
                files[p] = FileEntry(sha=ev["hash_after"], ast=ev["data"].get("ast"))
        return Snapshot(files=files)

    def timeline(self, run_id: str) -> list[TimelineEvent]:
        out = []
        for ev in self.events(run_id):
            detail = ""
            if ev["kind"] == "TEST_RUN":
                oc = ev["data"].get("outcomes", {})
                detail = f"{len(oc)} tests, {sum(1 for v in oc.values() if v == 'passed')} passed"
            elif ev["kind"] in ("UNTRACKED", "START", "INTERRUPT"):
                detail = ev["data"].get("note", "")
            out.append(TimelineEvent(seq=ev["seq"], kind=ev["kind"], path=ev["path"], symbols=ev["symbols"],
                                     detail=detail, actor="agent" if ev["kind"] in ("READ", "WRITE", "TEST_RUN") else None))
        return out

    # ---- LedgerReader (see interfaces.py) ---------------------------------
    def read_files(self, run_id: str) -> dict[str, str]:
        return {e["path"]: e["hash_after"] for e in self.events(run_id, "READ")}

    def agent_written_files(self, run_id: str) -> dict[str, Optional[str]]:
        return {e["path"]: e["hash_after"] for e in self.events(run_id, "WRITE")}

    def tested_ids(self, run_id: str) -> list[str]:
        return sorted(self.latest_test_results(run_id))


def open_reader(path) -> "Ledger":
    """Open an existing ledger for READING raw facts (the `LedgerReader` interface in interfaces.py).

    Other code (Baseline B in experiments/) calls this function instead of importing the Ledger class,
    so the ledger's internals can change without breaking the other developer.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"no ledger at {path} - was the run recorded?")
    return Ledger(path)
