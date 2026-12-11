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

## How to run (built)
```bash
# recordings: raw phone WAVs named <qid>.wav in eval/questions/raw/ (git-ignored)
python eval/runner/mix_noise.py convert                               # -> <qid>_clean.wav, 16 kHz mono
python eval/runner/mix_noise.py mix --noise eval/noise/traffic.wav    # -> <qid>_snr10.wav, <qid>_snr5.wav
# smoke test, then the full run (real time: ~1 hour for 120 recordings)
python eval/runner/run.py --url ws://localhost:8080/ws/session --limit 10
python eval/runner/run.py --url wss://<backend>/ws/session
```
Outputs: `eval/results.csv` (contract columns), `eval/results_detail.jsonl` (all events per
question, to see why one missed) and a summary table by language x noise (top-3 source,
right tool, p50/p95 first audio). Record a real street/traffic noise WAV for `--noise`; without
it a synthetic noise is used (pipeline testing only, not for reported numbers).

Done-check (11 Dec), against E's fake server with 5 sample tone recordings:
```
language   noise    n  top-3 source  right tool  p50 ms  p95 ms errors
Hinglish   clean    5           60%         80%       0       0      0
ALL        clean    5           60%         80%       0       0      0
```
(The fake server replays one script for every question, so these scores mean nothing; the
check is that the runner plays, collects, scores and writes without errors.)
`pytest tests/eval` also runs a full loop against a tiny in-test agent.
