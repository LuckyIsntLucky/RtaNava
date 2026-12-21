"""Relevance of newly added files.

A new file during an interruption normally stays informational (`NEW_OR_DELETED_FILE`).
Some new files can change how pytest or Python behaves for tests the agent already ran.
Those make every recorded test result stale, so the decision becomes REVALIDATE.
"""
from __future__ import annotations

import sys
from pathlib import PurePosixPath

_ROOT_CONFIG = {"pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml", ".coveragerc"}
_STDLIB_MODULES = frozenset(sys.stdlib_module_names)


def added_file_relevance(path: str, test_dirs) -> str | None:
    """Return why a newly added file is decision-relevant, or None if it is not.

    `path` is a POSIX relative path. `test_dirs` is the set of folders that hold
    recorded tests ('.' or 'tests', for example).
    """
    rel = path.replace("\\", "/").lstrip("/")
    p = PurePosixPath(rel)
    name = p.name.lower()
    parent_path = p.parent.as_posix()
    parent = "" if parent_path == "." else parent_path
    folders = {("" if str(d).replace("\\", "/").strip("/") in (".", "") else str(d).replace("\\", "/").strip("/"))
               for d in test_dirs}

    if name in ("conftest.py", "__init__.py"):
        return "pytest or Python loads it automatically"
    if name in ("sitecustomize.py", "usercustomize.py"):
        return "Python imports it automatically at start-up"
    if parent == "" and name in _ROOT_CONFIG:
        return "pytest reads this configuration file at the repository root"
    if p.suffix.lower() == ".py" and p.stem in _STDLIB_MODULES and (parent == "" or parent in folders):
        where = "the repository root" if parent == "" else f"'{parent}' (a folder that holds recorded tests)"
        return f"module '{p.stem}' shadows a Python standard-library module in {where}"
    return None
