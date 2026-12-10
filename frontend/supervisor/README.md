# F. Supervisor page

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

```
Goal: one web page for the senior engineer listing escalations live (technician, job, reason, summary, time) with an Accept button; it polls GET /supervisor/escalations every 2 seconds and calls POST /supervisor/escalations/{id}/accept (both from Feature D).
Files you may edit: frontend/supervisor/
Contract: contracts/schema.sql (escalations)
Done when: inserting a row into `escalations` shows it on the page within 3 seconds without a refresh, and Accept changes its status; attach a screen recording.
Do not touch: frontend/app/, backend/agent/
```
