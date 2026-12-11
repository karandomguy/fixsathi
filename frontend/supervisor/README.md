# F. Supervisor page

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card F (est. 1 h)
```
Goal: one web page for the senior engineer listing escalations live (technician, job, reason, summary, time), polling GET /supervisor/escalations every 2 seconds, with an Accept button calling POST /supervisor/escalations/{id}/accept (both from Feature D).
Files you may edit: frontend/supervisor/
Contract: contracts/schema.sql (escalations)
Done when: a row inserted into `escalations` shows on the page within 3 seconds without a refresh, and Accept changes its status; attach a screen recording.
Do not touch: frontend/app/, backend/agent/
```

## How to run (built)
```bash
# 1. database + seeds
docker compose up -d db && python db/seed_db.py
# 2a. with D's stand-alone API (before integration)
uvicorn backend.actions.dev_server:app --port 8091
cd frontend/supervisor && npm install && SUPERVISOR_API=http://localhost:8091 npm run dev
# 2b. after integration (router mounted in backend/main.py on :8080)
cd frontend/supervisor && npm run dev
```
Open http://localhost:5174. Polls `GET /supervisor/escalations` every 2 s; Accept calls
`POST /supervisor/escalations/{id}/accept`. For a deployed build set `VITE_API_BASE` to the
backend URL (the backend then needs CORS for this origin).

Done-check (11 Dec): a row inserted with psql appeared within 2.5 s without a refresh;
Accept set `status = accepted` and `accepted_at`.
