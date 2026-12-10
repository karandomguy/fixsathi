# C. Latency metrics

Owner: **Karan**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

```
Goal: per-turn timing (end of the technician's speech -> first audio byte back, plus each tool call) stored in `turns`; GET /metrics/latency returns p50/p95; the agent emits a `latency` event every turn with session p50/p95.
Files you may edit: backend/metrics/, tests/metrics/ (plus one timing hook in backend/agent/)
Contract: contracts/ws_events.md (latency), contracts/schema.sql (turns)
Done when: after 10 spoken turns, /metrics/latency returns p50/p95 and the latency events match the stored rows.
Do not touch: frontend/, eval/
```
