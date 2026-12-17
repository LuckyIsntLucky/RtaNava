import shutil
from pathlib import Path

import pytest

TOY = Path(__file__).resolve().parent.parent / "experiments" / "toy_repo"


@pytest.fixture
def toy(tmp_path):
    """A fresh copy of the toy repo in a temp folder."""
    dst = tmp_path / "repo"
    shutil.copytree(TOY, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
    return dst
