# Eco AI – ChangeGuard: agent-aware recovery after interruptions

ChangeGuard helps an AI coding agent resume safely after an interruption. It records what the agent read, edited and tested, compares the repository before and after the interruption, finds outdated observations and stale test results, and answers **CONTINUE / REVALIDATE / ESCALATE** with reason codes and an explanation. It needs no LLM, no network and no paid service.

**Status (honest):** reference implementation built and tested on **Linux** (Python 3.12.3, Node 22). It has **not** been run on Windows. Scenarios and the oracle are authored by the project team: results show agreement with those rules, not real-world performance. No novelty or superiority claim is made over FreshCtx, Totem, StateWise, pytest-testmon or other tools.

## Quick start (Windows PowerShell; on Linux/macOS use `python3 -m venv .venv && source .venv/bin/activate`)
```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
python -m pytest tests -q
changeguard experiments generate
changeguard experiments run --approach all --repeats 3
changeguard experiments report          # writes experiments/results/report/ (summary.json, report.html, ...)
uvicorn changeguard.api.app:app --port 8000
cd frontend; npm install; npm run dev
```
Documentation: `dist_docs/` (Master Project Guide, Developer 1 and 2 guides, Shared Integration Guide, Six-Week Roadmap); sources in `docs/src/`, rebuilt with `python docs/build_docs.py`.

## Layout
`changeguard/` engine, ledger, recorder, CLI, API · `experiments/` toy repo, scenario generator, baselines, oracle, runner, metrics, report · `frontend/` React + Vite dashboard · `contracts/v1/` shared schemas, examples, constants · `tests/` engine, experiments, integration.
