# G. Eval runner

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card G (est. 1.5 h)
```
Goal: python eval/runner/run.py --url <ws url> [--limit N] plays every recording listed in eval/questions.csv over the WebSocket in real time (16 kHz PCM16, 40 ms chunks), collects `source`, tool (action_proposed / test_result / source) and `latency` events, scores expected source in the top 3 source events and expected tool, writes eval/results.csv plus a summary table by language x noise level. Run a 10-question smoke test before the full run (~1 hour of real-time playback).
Files you may edit: eval/runner/, tests/eval/
Contract: contracts/ws_events.md, contracts/data_formats.md
Done when: against the E fake server, --limit 5 prints the summary table with no errors.
Do not touch: backend/, eval/questions/ recordings
```
