# D. Actions and mock systems

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card D (est. 3 h)
```
Goal: Python functions record_test_result, check_part_stock, create_parts_request, update_job_card, escalate_to_senior with EXACTLY the signatures and return shapes in contracts/tools.py, on the tables in contracts/schema.sql. record_test_result uses verdict_for from contracts/tools.py (do not write your own rule). check_part_stock looks in the technician's van first, then the nearest warehouse. Seeds in db/seed/ per contracts/data_formats.md: job 4821 (1.5 ton split, fixed_speed, R32), van "Ravi" with 2 x CAP-2.5, 3 warehouses with capacitors and fan motors, 10 open job cards. Do not write audit_log (the agent logs every tool call with its voice confirmation, contracts/gates.md section 5); every response has "mock": true. Plus GET /supervisor/escalations and POST /supervisor/escalations/{id}/accept for Feature F (backend/actions/supervisor_api.py).
Files you may edit: backend/actions/, db/, tests/actions/
Contract: contracts/tools.py, contracts/schema.sql, contracts/data_formats.md
Done when: `docker compose up -d db` then `pytest tests/actions -q` passes for all 5 tools on freshly seeded data; stock check for CAP-2.5 for job 4821 returns the van first; a 0.3 uF reading against 2.5 returns FAIL; CI is green on the pull request.
Do not touch: contracts/, backend/agent/, backend/knowledge/
```
