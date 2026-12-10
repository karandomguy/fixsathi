# FixSathi

Voice copilot for AC technicians. Gemini Live API (`gemini-3.8-live`, Vertex AI, us-central1)
+ FastAPI + Postgres/pgvector + React mobile web page.
Read AGENTS.md first: it has the full brief, the scope and the rules.

## Run
- Database: `docker compose up -d db` (Postgres 16 + pgvector on localhost:5432)
- Backend: `uvicorn backend.main:app --reload --port 8080`
- Tests: `pytest -q`
- Gemini check: `python scripts/check_live.py`
- Frontend: `cd frontend/app && npm run dev`

## Contracts (source of truth, do not change without the owner)
contracts/ws_events.md, contracts/ws_events.py, contracts/tools.py, contracts/schema.sql,
contracts/data_formats.md, contracts/fixtures/demo_events.json

## Ownership
Karan: contracts/, backend/agent, backend/knowledge, backend/metrics, scripts/
Bodke: backend/actions, db/, frontend/app, frontend/supervisor, eval/runner, data/, eval/questions
Only edit folders listed in the current task card (see that folder's README.md).

## Rules
- Python 3.11, type hints, small functions; TypeScript in the frontend
- Every write tool needs a confirmed read-back before it runs
- Mock data is labelled "mock" in API responses and the UI
- No secrets in code; read them from env vars
- Run the task's done-check and paste its output before finishing
- Explain changes in plain language; the person may not read code
