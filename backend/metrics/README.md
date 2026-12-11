# C. Latency metrics

Owner: **Karan**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card C (est. 1.5 h)
```
Goal: per-turn timing exactly as in contracts/latency.md: start = the EARLIER of Gemini's end-of-speech signal and the last mic frame above the noise floor (start_source logged), end = first reply audio chunk at the backend; per-tool durations; had_tool_call. Store in `turns`; GET /metrics/latency returns p50/p95 overall and split by had_tool_call; the agent emits a `latency` event every turn with session p50/p95.
Files you may edit: backend/metrics/, tests/metrics/ (plus one timing hook in backend/agent/)
Contract: contracts/latency.md, contracts/ws_events.md (latency), contracts/schema.sql (turns)
Done when: after 10 spoken turns, /metrics/latency returns p50/p95, no turn shows an impossible time (under 200 ms), and the app's latency events match the stored rows.
Do not touch: frontend/, eval/
```
