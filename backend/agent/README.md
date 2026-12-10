# A. Voice agent core

Owner: **Karan**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card A1: voice round trip + resumption (est. 5.5 h)
```
Goal: FastAPI WebSocket /ws/session (backend/main.py) opening one Gemini Live session per connection: model gemini-3.8-live (confirmed by scripts/check_live.py), Vertex AI, us-central1. Binary PCM frames: 16 kHz in, 24 kHz out. Input and output transcription on; automatic voice activity detection; session resumption and context window compression on. Send session_ready with the newest resume_handle (re-send when it changes); on session_start with a resume_handle, resume the Gemini session. On Gemini interruption send `interrupted` at once and stop forwarding queued audio. Emit status and transcript. Store per-session state (job, resume_handle, turn_counter) in the `sessions` table, not in memory.
Files you may edit: backend/agent/, backend/main.py, tests/agent/
Contract: contracts/ws_events.md (binary frames, session_start, control, session_ready, status, transcript, interrupted, error), contracts/schema.sql (sessions)
Done when: python tests/agent/talk.py <wav> plays a Hinglish reply over the WebSocket; a second wav sent mid-reply produces `interrupted`; disconnecting and reconnecting with the resume handle continues the same conversation (the agent remembers the job). Paste the event log.
Do not touch: contracts/, frontend/, backend/actions/
```

### Card A2: tools, gates, safety, grounded rule (est. 5 h)
```
Goal: register the 7 tools from contracts/tools.py (DECLARATIONS; stubs for D's tools and B's search for now). Implement contracts/gates.md EXACTLY: (1) read-back gate with classify_reply (whole words, Latin + Devanagari + Tamil lists, no wins over yes, unclear asks once, 30 s timeout, interruption/new call cancels, one pending action stored in `sessions`); (2) safety rule via show_step: on the first electrical/refrigerant step and every refrigerant step send `safety`, return safety_first in the tool response, then send `step`; safety_sent stored in `sessions`; (3) grounded rule: grounded=false adds "No grounded answer. Do not guess. Offer escalation."; (4) test before part in the system prompt. Emit source (for chunks used), test_result, action_proposed, action_done (ok/cancelled + reason), escalated. Every gated write logs audit_log with confirmed_by_voice and the confirming transcript.
Files you may edit: backend/agent/, tests/agent/
Contract: contracts/tools.py, contracts/gates.md, contracts/ws_events.md
Done when: pytest tests/agent -q passes, covering: write blocked without yes; "haan... nahi ruko" cancels; "hai" alone is unclear, not yes; unclear twice cancels; timeout cancels; Devanagari "हाँ" and Tamil "சரி" count as yes; safety sent before the first electrical step and before every refrigerant step; escalation offered when grounded is false; in a scripted run no create_parts_request happens before a FAIL test_result.
Do not touch: contracts/, backend/actions/, backend/knowledge/
```
