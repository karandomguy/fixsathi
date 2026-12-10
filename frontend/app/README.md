# E. Technician web page

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

Built for a real repairman: opened from a job link, no install, voice first, hands free, glance-only screen.

```
Goal: mobile web page at /j/<job id> (React + Vite + TypeScript) for a technician on a cheap Android phone: one tap to allow the mic, then hands-free voice (16 kHz PCM16 up, 24 kHz PCM16 down over the WebSocket in contracts/ws_events.md), works with a Bluetooth earphone, stops agent audio instantly on `interrupted`, keeps the screen awake with the Wake Lock API, glance view (current `step` in big text, red `safety` card, `action_proposed`/`action_done` card, source name, latency p50/p95, status), shows "reconnecting..." and resumes after a network drop; plus a fake server (npm run fake-server) that replays contracts/fixtures/demo_events.json.
Files you may edit: frontend/app/
Contract: contracts/ws_events.md, contracts/fixtures/demo_events.json
Done when: on a real Android phone in Chrome, the link plays the full demo scenario from the fake server, audio comes through the earphone, the screen does not sleep, and turning mobile data off and on shows "reconnecting" then resumes; attach a screen recording.
Do not touch: backend/, contracts/
```
