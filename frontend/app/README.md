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

## How to run (built)
```bash
cd frontend/app && npm install
npm run fake-server            # terminal 1: fake agent on ws://localhost:8090/ws/session
npm run dev:fake               # terminal 2: page on http://localhost:5173, /ws proxied to the fake agent
# against Karan's real agent on :8080 instead:
npm run dev
```
Open http://localhost:5173/j/4821 and tap **Start job**.

- `?lang=en-IN` sends an English language hint (default none: Hinglish).
- `?nomic=1` skips the mic (playback + events only), for testing on a laptop browser.
- Fake server options: `--speed 2`, `--tone-ms 3000`, `--loop`, `--drop-at 12` (drops the
  connection once after event 12 to test reconnect + resume).
- `window.__fixsathi` shows mic frames sent and each barge-in flush (ms, chunks dropped).

### On the Android phone (mic and Wake Lock need https or localhost)
Option A, USB (simplest): enable USB debugging, plug in, then
```bash
adb reverse tcp:5173 tcp:5173
```
and open http://localhost:5173/j/4821 in Chrome on the phone.
Option B, Wi-Fi: `HTTPS=1 npm run dev:fake`, open https://<laptop-ip>:5173/j/4821 and accept
the self-signed certificate.

### Deployed build
`VITE_WS_URL=wss://<backend>/ws/session npm run build`, then serve `dist/`.

### Checks done on 11 Dec (laptop, fake server)
- `npm test`: 6 reducer tests pass (v2 fixture, partial transcripts, unknown events, cancel).
- `npm run build`: type-check and build pass; `mic-worklet.js` is in `dist/`.
- Full v2 scenario plays in the UI: safety card before the electrical step, big step text,
  source, transcript, FAIL test result, read-back card -> done, escalation, Hinglish
  refrigerant step with its safety card.
- `interrupted` flushed 22 queued audio chunks in 0.2 ms (target < 100 ms).
- `--drop-at 12`: the page showed reconnecting, sent the resume handle, the fake server
  resumed at event 13 and the demo continued.
- **Still to do on a real phone:** mic capture, Bluetooth earphone, screen staying awake,
  mobile data off/on, and the screen recording the card asks for.
