"""Repository snapshots: hash every tracked file, then compare two snapshots.

Hashing rules (important for Windows!):
  * paths are stored relative to the repo root with forward slashes
  * for text files we replace CRLF with LF before hashing, so Git's
    autocrlf setting cannot create fake "changes"
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Iterable, Optional

from .constants import IGNORED_DIRS, IGNORED_FILES, IGNORED_SUFFIXES
from .models import FileEntry, Snapshot
from .symbols import ast_hash


def normalise_bytes(data: bytes) -> bytes:
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(normalise_bytes(data)).hexdigest()


def is_ignored(rel: str) -> bool:
    parts = rel.split("/")
    if any(p in IGNORED_DIRS for p in parts[:-1]):
        return True
    name = parts[-1]
    return name in IGNORED_FILES or name.endswith(IGNORED_SUFFIXES)


def iter_files(root: Path) -> Iterable[str]:
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for fn in sorted(filenames):
            rel = (Path(dirpath) / fn).relative_to(root).as_posix()
            if not is_ignored(rel):
                yield rel


def entry_for(path: Path) -> Optional[FileEntry]:
    """FileEntry for one file on disk, or None if it does not exist."""
    try:
        data = Path(path).read_bytes()
    except (FileNotFoundError, IsADirectoryError):
        return None
    ah = None
    if str(path).endswith(".py"):
        ah = ast_hash(normalise_bytes(data).decode("utf-8", errors="replace"))
    return FileEntry(sha=sha256_bytes(data), ast=ah)


def take_snapshot(root) -> Snapshot:
    root = Path(root)
    files = {}
    for rel in iter_files(root):
        e = entry_for(root / rel)
        if e is not None:
            files[rel] = e
    return Snapshot(files=files)


def diff_snapshots(old: Snapshot, new: Snapshot) -> dict[str, str]:
    """{path: 'added' | 'modified' | 'deleted'} (raw hash comparison)."""
    out: dict[str, str] = {}
    for p, e in new.files.items():
        if p not in old.files:
            out[p] = "added"
        elif old.files[p].sha != e.sha:
            out[p] = "modified"
    for p in old.files:
        if p not in new.files:
            out[p] = "deleted"
    return dict(sorted(out.items()))
