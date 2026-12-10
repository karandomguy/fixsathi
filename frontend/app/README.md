# E. Technician web page

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

Built for a real repairman: opened from a job link, no install, voice first, hands free, glance-only screen.

### Card E (est. 7.5 h; second-riskiest piece, start with audio)
```
Goal: mobile web page at /j/<job id> (React + Vite + TypeScript) for a technician on a cheap Android phone: one tap to allow the mic, then hands-free voice as binary WebSocket frames (16 kHz PCM16 up in 40 ms chunks, 24 kHz PCM16 down); works with a Bluetooth earphone; on `interrupted`, stop playback AND flush every queued audio buffer within 100 ms; keep the screen awake with the Wake Lock API; glance view: big `step` text (by kind), red `safety` card, `test_result` card (value vs rated, PASS/FAIL), `action_proposed`/`action_done` card (proposed -> done or cancelled), source name, latency p50/p95, status; on a network drop show "reconnecting..." and reconnect with session_start + the latest resume_handle; "mock" labels on stock and job-card data. Plus a fake server (npm run fake-server) that replays contracts/fixtures/demo_events.json and sends a short tone where audio_out is true.
Files you may edit: frontend/app/
Contract: contracts/ws_events.md, contracts/fixtures/demo_events.json
Done when: on a real Android phone in Chrome, the full v2 scenario plays from the fake server; audio comes through the earphone; the screen does not sleep; an `interrupted` event stops the tone within 100 ms; turning mobile data off and on shows "reconnecting" then resumes with the resume handle. Attach a screen recording.
Do not touch: backend/, contracts/
```
