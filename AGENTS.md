# FixSathi: brief for AI assistants (v2)

Read this whole file before doing anything. It is the single source of truth: if a request
or your own idea contradicts it, this file wins. Then read the README in the folder your
task card names, and any contract file it points to.

## What we are building
FixSathi is a real-time, voice-to-voice copilot for AC service technicians in India. A
technician at a customer's home, hands busy, in traffic noise, speaks in Hinglish or
Tanglish through a Bluetooth earphone. FixSathi:
1. understands the symptom ("1.5 ton AC, outdoor fan nahi chal raha, compressor chal raha hai"),
2. finds the cause in English service manuals, bulletins and past tickets and names the source,
3. **guides the diagnosis one test at a time** (cheapest and safest first, in the manual's
   order) and never proposes a part from an error code or symptom alone,
4. reads out power-isolation and R32/R290 safety steps before electrical or refrigerant work
   (enforced by the backend),
5. records the technician's test reading and judges it PASS/FAIL against the rated value,
6. only after a FAIL, checks stock (his van first, then the nearest warehouse), reads the
   action back, and after a spoken "yes" raises the parts request and updates the job card,
7. escalates to a senior engineer (after a read-back) when search is not grounded, the same
   question comes twice, the audio is too unclear, or he asks for a senior.

Goal: right fix, right part, first visit. The demo's winning line: "Motor order mat karna
abhi" (the agent stops a wrong-part order).
Hackathon: Build with Google Gemini (Hack2skill), Challenge 1. Prototype due 13 Dec 2026, 11:59 PM IST.

## Who uses it
- Technician: opens a job link (`/j/<job id>`) in Chrome on a cheap Android phone. No install,
  no login. Voice first; the screen is for glancing.
- Senior engineer: a web page that lists escalations live.
- Judges: watch a live demo; must see transcript, cited source, step, test result, actions
  and latency.

## Core features (must work; do not add others)
| | Feature | Owner | Folder |
|---|---|---|---|
| A | Voice agent core: Gemini Live session + resumption, interruptions, read-back gate, safety rule, grounded/escalation rule, show_step, tool loop | Karan | backend/agent |
| B | Knowledge search: manual + bulletin + tickets in pgvector, cited results + grounded flag | Karan | backend/knowledge |
| C | Latency metrics: per-turn time to first audio (defined in contracts/latency.md), p50/p95 | Karan | backend/metrics |
| D | Actions + mock systems: test results, stock (van + warehouses), parts requests, job cards, escalations, audit log | Bodke | backend/actions, db |
| E | Technician web page: voice-first, job link, glance view, reconnect with resume handle | Bodke | frontend/app |
| F | Supervisor page: live escalations with Accept | Bodke | frontend/supervisor |
| G | Eval runner: 40 recorded questions (clean, 10 dB, 5 dB noise), accuracy by language x noise | Bodke | eval/runner |
| - | Data pack: real public manual, 1 bulletin, ~30 synthetic tickets, seeds, eval set | Bodke | data, db/seed, eval/questions |
| - | Deck: official template, with measured numbers | Karan | deck |

## Not in scope (do not build)
Login or roles, native Android app, app-store or PWA install, offline mode, phone-call
channel, camera or nameplate photos (roadmap), real brand CRM/ERP, multiple brands,
fine-tuning.

## Tech stack (fixed; ask before adding anything)
- Voice/AI: **Gemini Live API, `gemini-3.8-live`, on Vertex AI, region `us-central1`**, via
  `google-genai` (`vertexai=True`). Confirm the ID with `python scripts/check_live.py`.
  Not `gemini-live-2.5-flash-native-audio` (retired 13 Dec 2026). Session settings: input
  and output transcription on, automatic voice activity detection, session resumption on,
  context window compression on. Note: proactive audio is always on in this model.
- Backend: Python 3.11, FastAPI, one WebSocket per session, Cloud Run us-central1
  (60 min timeout, session affinity, min instances 1 during the demo).
- Data: Postgres 16 + pgvector (Docker locally, Cloud SQL in the cloud). Per-session agent
  state lives in the `sessions` table, not in memory.
- Frontend: React + Vite + TypeScript, mobile-first, Web Audio API, Wake Lock API.
- Audio: 16 kHz PCM16 mono up, 24 kHz PCM16 mono down, as binary WebSocket frames.
- Ops: Secret Manager, Cloud Logging, GitHub Actions CI. Billed to the team's $100 credits.

## Contracts (read-only unless you are Karan's assistant on a contract task)
- `contracts/ws_events.md` (+ `ws_events.py`): every WebSocket message and what triggers it.
- `contracts/tools.py`: the 7 tools, return shapes, `verdict_for` rule, gated set, declarations.
- `contracts/gates.md`: read-back gate, safety rule, grounded rule, test-before-part rule.
- `contracts/latency.md`: exactly how latency is measured.
- `contracts/schema.sql`: all tables.
- `contracts/data_formats.md`: data and eval formats; pick the manual first.
- `contracts/fixtures/demo_events.json`: the v2 demo scenario, event by event.

## Rules for the assistant
1. Work only on the current task card (in the folder README). Do not add features, folders
   or dependencies it does not ask for; ask first.
2. Never change files in `contracts/`. If a contract seems wrong, stop and say so.
3. Build against the stubs in `contracts/`, never against the other person's folder.
4. Keep it simple and boring: small files, plain functions, no new frameworks.
5. Gated writes only after the read-back gate hears yes; never propose a part before a FAIL.
6. Label all mock data as `mock` in API responses and the UI.
7. Never put keys or secrets in code; read them from environment variables (`.env.example`).
8. Before saying "done", run the card's done-check yourself and show its output (test
   results, a screenshot or a screen recording).
9. The person you work with may not read code. Explain every change in plain language:
   what you changed, why, how you checked it, and anything still unsure.
10. Commit small working steps with clear messages; open a pull request when the card's
    done-check passes. CI must be green.
