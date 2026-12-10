# D. Actions and mock systems

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

```
Goal: Python functions check_part_stock, create_parts_request, update_job_card, escalate_to_senior with EXACTLY the signatures and return shapes in contracts/tools.py, working on the Postgres tables in contracts/schema.sql; seed data in db/seed/ (3 warehouses, 10 open job cards including job 4821 with E5, part FM-15I in stock); every write also inserts into audit_log; every response has "mock": true. Plus GET /supervisor/escalations and POST /supervisor/escalations/{id}/accept for Feature F (backend/actions/supervisor_api.py).
Files you may edit: backend/actions/, db/, tests/actions/
Contract: contracts/tools.py, contracts/schema.sql, contracts/data_formats.md
Done when: `docker compose up -d db` then `pytest tests/actions -q` passes for all 4 tools against freshly seeded data; CI is green on the pull request.
Do not touch: contracts/, backend/agent/, backend/knowledge/
```
