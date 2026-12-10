# FixSathi

Real-time, voice-to-voice copilot for AC service technicians, built on the Gemini Live API
(`gemini-3.8-live`) on Vertex AI. Team JapaniJasoos, Build with Google Gemini 2026.

> Right fix, right part, first visit.

**Status:** v2 contracts (test before part, real gates, session resumption). Contracts are in `contracts/`; every feature folder has a README
with its task card. Work plan: see the team doc.

## Layout
| Folder | Feature | Owner |
| --- | --- | --- |
| `contracts/` | WebSocket events, tools, schema, data formats, demo script | Karan |
| `backend/agent/` | A. Voice agent core | Karan |
| `backend/knowledge/` | B. Knowledge search | Karan |
| `backend/metrics/` | C. Latency metrics | Karan |
| `deck/` | Revised deck | Karan |
| `backend/actions/`, `db/` | D. Actions + mock systems | Bodke |
| `frontend/app/` | E. Technician web page | Bodke |
| `frontend/supervisor/` | F. Supervisor page | Bodke |
| `eval/runner/` | G. Eval runner | Bodke |
| `data/`, `eval/questions/` | Data pack | Bodke |

## First-time setup
1. `cp .env.example .env` and fill it in.
2. Google Cloud: follow `docs/gcp_setup.md` (credits, APIs, login).
3. `python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
4. `docker compose up -d db`
5. `pytest -q` (contract tests) and `python scripts/check_live.py` (Gemini works).
