"""Week-1 spike (Developer 1): can we learn which files each test executed?

Run from the repository root:   python docs/spikes/coverage_contexts_spike.py
It copies the toy repo to a temp folder, runs pytest with coverage contexts, and prints test -> files.
"""
import shutil
import tempfile
from pathlib import Path

from changeguard.testdeps import run_pytest

toy = Path(__file__).resolve().parents[2] / "experiments" / "toy_repo"
work = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(toy, work, ignore=shutil.ignore_patterns("__pycache__"))
res = run_pytest(work, None, coverage=True)
print("pytest return code:", res.returncode, "| tests recorded:", len(res.outcomes))
for test, files in sorted(res.deps.items()):
    print(f"{test:55} -> {sorted(files)}")
print("global (import-time only) files:", sorted(res.global_files))
