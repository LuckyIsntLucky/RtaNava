# Windows notes

Record of what Developer 1 ran on Windows, what failed, and what is still open.
The reference build was made on Linux (Python 3.12.3). This file does not replace that record.

## Environment

- Date: 2026-12-21
- OS: Windows 10, version 10.0.19045 (Git Bash shell; CMD commands below)
- Python: 3.15.2 in `venv` (the guide was tested with 3.12.3)
- Packages: pytest 9.2.0, pytest-cov 7.1.0, coverage 7.18.0, pydantic 2.14.4, typer 0.29.3, fastapi 0.168.1
- Git: `core.autocrlf=true` on this machine

## Smoke test commands and results

```bat
venv\Scripts\python.exe --version
venv\Scripts\python.exe -m pytest -q -p no:warnings
venv\Scripts\python.exe docs\spikes\coverage_contexts_spike.py
```

- `pytest`: **59 passed in 44.02s**.
- Coverage spike: **pytest return code 0, 13 tests recorded**. Per-test dependencies print for all toy tests.
- No test needed the network, and no test was skipped for a missing dependency.

### Difference from the Linux reference spike

In the Linux reference output (`docs/outputs/spike_output.txt`), `tests/conftest.py` is listed as a
dependency of several tests (`test_cart_limit`, `test_count`, `test_total`, `test_base_price`,
`test_book_discount`, `test_price_includes_tax`). In this Windows run, `tests/conftest.py` appears
only for `test_total`. For example, `test_base_price` shows only `tests/test_pricing.py`.

Cause: the default coverage tracer on Python 3.15.2 (coverage 7.18.0) loses repeated
fixture-setup contexts. With `COVERAGE_CORE=ctrace`, the spike matches the Linux reference output
and `tests/conftest.py` is listed for all six fixture-using tests. This mattered because the engine
saw too few tests that depend on `tests/conftest.py`; after changing the fixture, only one test was
marked stale instead of six. `pytest_env()` in `rtanava/testdeps.py` now sets `COVERAGE_CORE=ctrace`,
with regression test `test_shared_conftest_fixture_is_attributed_to_every_test_that_uses_it`.

## Problems found on Windows and fixed

| Problem | Symptom | Fix |
|---|---|---|
| pytest output with non-ASCII text | `subprocess.run(..., text=True)` could fail to decode test output (for example `café ✓ 中文`), so test recording broke | Pass `encoding="utf-8", errors="replace"` in `rtanava/testdeps.py`; test `test_non_ascii_test_output_does_not_break_the_runner` (`a1ba2ee`) |
| Open ledger blocks temp folder delete | `shutil.rmtree` raises `PermissionError: [WinError 32] The process cannot access the file ... ledger.db` while a `Ledger` is open. Deletion succeeds after `ledger.close()` | Close every `Ledger`; reader helper `open_reader()` added (`e09c571`). Still open: `LedgerReader.close()` is proposed to Developer 2 for `interfaces.py`, and baselines must call it |
| CLI commands with no run | `rtanava snapshot`, `decide` and `explain` crashed with a Pydantic error or `AttributeError` when no run existed | Print `no run found - start one with "rtanava start" first` and exit with code 1 (`6603823`) |

## Other observations

- Line endings: `core.autocrlf` is `true` on this machine. Tests pass because hashing converts
  CRLF to LF. The guide recommends `git config --global core.autocrlf false`.
- Python version: all 59 tests pass on Python 3.15.2, but the guide and `docs/outputs/versions.txt`
  use Python 3.12.3. Results on the pinned version are not checked here.

## Still open

- Clean clone on Windows with Python 3.12 and a fresh venv has not been done yet (Week 6 acceptance).
- `README.md` still says RtaNava "has not been run on Windows". This needs an honest update, together
  with Developer 2.
- Developer 2 parts (`experiments` run and report, `frontend` build) were not run here.
