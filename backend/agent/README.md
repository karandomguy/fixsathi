# A. Voice agent core

Owner: **Karan**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card A1: voice round trip
```
Goal: FastAPI WebSocket /ws/session (backend/main.py) that opens one Gemini Live session (gemini-3.8-live, Vertex AI, us-central1) per connection, forwards 16 kHz PCM from the app, streams 24 kHz PCM back, sends transcript events, and sends `interrupted` + stops sending audio when the technician talks over the agent. Start from scripts/check_live.py.
Files you may edit: backend/agent/, backend/main.py, tests/agent/
Contract: contracts/ws_events.md (session_start, control, session_ready, status, transcript, interrupted, error)
Done when: python tests/agent/talk.py <wav> gets a Hinglish spoken reply back over the WebSocket, and a second wav sent mid-reply produces `interrupted`; paste the event log.
Do not touch: contracts/, frontend/, backend/actions/
```

### Card A2: tools and gates
```
Goal: register the 5 tools from contracts/tools.py (DECLARATIONS; stubs for now) with Gemini. Read tools run at once; write tools first emit `action_proposed` with a read-back sentence and run only after the technician's spoken yes (else action_done ok=false). Emit `source` for every search result used, `step` for the current instruction, and `safety` (R32/R290 steps) before any refrigerant step. Escalate (escalate_to_senior + `escalated`) when there is no grounded source, the same question comes twice, audio is unclear, or he asks for a senior. Every write goes to audit_log with confirmed_by_voice.
Files you may edit: backend/agent/, tests/agent/
Contract: contracts/tools.py, contracts/ws_events.md
Done when: pytest tests/agent -q passes, covering: write blocked without yes; safety before refrigerant step; escalation on an unknown fault; source events carry titles.
Do not touch: contracts/, backend/actions/, backend/knowledge/
```
