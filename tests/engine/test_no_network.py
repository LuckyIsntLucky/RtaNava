"""Acceptance check: the engine needs no network at runtime.

No module under `rtanava/` may import a network client library. The API
server (uvicorn) is started by the user and is not imported here.
"""
from __future__ import annotations

import ast
from pathlib import Path

RTANAVA = Path(__file__).resolve().parents[2] / "rtanava"
NETWORK_MODULES = {"socket", "urllib", "http", "requests", "httpx", "aiohttp"}


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_engine_never_imports_network_clients():
    for path in sorted(RTANAVA.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        bad = _imported_roots(path) & NETWORK_MODULES
        assert not bad, f"{path.relative_to(RTANAVA.parent)} imports {sorted(bad)}"
