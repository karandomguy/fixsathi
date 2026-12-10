# G. Eval runner

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

```
Goal: python eval/runner/run.py --url <ws url> plays every recording listed in eval/questions.csv over the WebSocket (as 16 kHz PCM, in real time), collects `source`, `action_proposed`/tool and `latency` events, scores right source in the top 3 and right tool, and writes eval/results.csv plus a summary table by language x noise level.
Files you may edit: eval/runner/, tests/eval/
Contract: contracts/ws_events.md, contracts/data_formats.md
Done when: running it against the E fake server prints the summary table for 5 sample questions with no errors.
Do not touch: backend/, eval/questions/ recordings
```
