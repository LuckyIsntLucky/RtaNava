"""Shared constants. Values that both developers rely on live in
contracts/v1/constants.json so neither side hard-codes them."""
import json
from pathlib import Path

_CONTRACT = Path(__file__).resolve().parent.parent / "contracts" / "v1" / "constants.json"
_DEFAULTS = {"MASS_CHANGE_THRESHOLD": 5, "SCHEMA_VERSION": "1.0"}


def _load() -> dict:
    try:
        return {**_DEFAULTS, **json.loads(_CONTRACT.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(_DEFAULTS)


_C = _load()
MASS_CHANGE_THRESHOLD: int = int(_C["MASS_CHANGE_THRESHOLD"])
SCHEMA_VERSION: str = str(_C["SCHEMA_VERSION"])

# Directories / files ChangeGuard never snapshots (tool output, caches, VCS data).
IGNORED_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "env", "node_modules", ".pytest_cache",
    ".changeguard", ".mypy_cache", ".idea", ".vscode", "build", "dist", ".tox",
}
IGNORED_FILES = {".coverage", ".testmondata", ".testmondata-shm", ".testmondata-wal", ".DS_Store"}
IGNORED_SUFFIXES = (".pyc", ".pyo", ".egg-info")

# Decision ranking: higher = more cautious.
DECISION_RANK = {"CONTINUE": 0, "REVALIDATE": 1, "ESCALATE": 2}

REASON_CODES = [
    "OBS_FILE_CHANGED", "OBS_SYMBOL_CHANGED", "TEST_DEP_CHANGED", "AGENT_EDIT_UNTESTED",
    "EDIT_OVERLAP", "EDIT_REVERTED", "FORMAT_ONLY", "LEDGER_INCOMPLETE", "MASS_CHANGE",
    "NEW_OR_DELETED_FILE", "NO_RELEVANT_CHANGE",
]
