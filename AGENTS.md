# FixSathi: brief for AI assistants

Read this whole file before doing anything. It is the single source of truth: if a
request or your own idea contradicts it, this file wins. Then read the README in the
folder your task card names.

## What we are building
FixSathi is a real-time, voice-to-voice copilot for AC service technicians in India.
A technician on a ladder at a customer's home, hands busy, in traffic noise, speaks in
Hinglish or Tanglish through a Bluetooth earphone. FixSathi:
1. understands the fault (e.g. "1.5 ton inverter AC, E5 error, outdoor fan nahi chal raha"),
2. answers step by step in his language from English service manuals, bulletins and past
   tickets, and names the source,
3. reads out R32/R290 refrigerant safety steps before any refrigerant work,
4. checks spare-part stock at the nearest warehouse,
5. reads the action back and, only after a spoken "yes", raises the parts request and
   updates the job card,
6. escalates to a senior engineer with a job summary when it has no grounded answer, the
   same question comes twice, the audio is too unclear, or he asks for a senior.

Goal: right fix, right part, first visit.
Hackathon: Build with Google Gemini (Hack2skill), Challenge 1. Prototype due 13 Dec 2026, 11:59 PM IST.

## Who uses it
- Technician: opens a link from his job message (`/j/<job id>`) in Chrome on a cheap
  Android phone. No install, no login. Voice first; the screen is only for glancing.
- Senior engineer: a web page on a laptop that lists escalations live.
- Judges: watch a live demo; must see transcript, cited source, actions and latency.

## Core features (must work; do not add others)
| | Feature | Owner | Folder |
|---|---|---|---|
| A | Voice agent core: Gemini Live session, interruptions, read-back gate, safety gate, escalation rule, tool loop | Karan | backend/agent |
| B | Knowledge search: manual + bulletin + tickets in Postgres/pgvector, cited results | Karan | backend/knowledge |
| C | Latency metrics: per-turn time to first audio, p50/p95 | Karan | backend/metrics |
| D | Actions + mock systems: stock, parts requests, job cards, escalations, audit log | Bodke | backend/actions, db |
| E | Technician web page: voice-first mobile page opened from a job link | Bodke | frontend/app |
| F | Supervisor page: live escalations with Accept | Bodke | frontend/supervisor |
| G | Eval runner: plays 40 recorded questions (clean, 10 dB, 5 dB noise), scores accuracy | Bodke | eval/runner |
| - | Data pack: public service manual, 1 bulletin, ~30 synthetic tickets, seeds, eval set | Bodke | data, db/seed, eval/questions |

## Not in scope (do not build)
Login or roles, native Android app, app-store or PWA install, offline mode, phone-call
channel, real brand CRM/ERP integrations, multiple brands, fine-tuning.

## Tech stack (fixed; ask before adding anything)
- Voice/AI: **Gemini Live API, model `gemini-3.8-live`, on Vertex AI, region `us-central1`**,
  through the Google Gen AI Python SDK (`google-genai`, `vertexai=True`). Gemini function
  calling for the tools. Multilingual Gemini embeddings for search.
  Do NOT use `gemini-live-2.5-flash-native-audio`: it is retired on 13 Dec 2026.
- Backend: Python 3.11, FastAPI, one WebSocket per session, on Cloud Run (`us-central1`).
- Data: Postgres 16 + pgvector (Docker locally, Cloud SQL in the cloud).
- Frontend: React + Vite + TypeScript, mobile-first; Web Audio API for mic and playback;
  Wake Lock API to keep the screen on.
- Audio: mic 16 kHz PCM16 mono up; agent 24 kHz PCM16 mono down.
- Ops: Secret Manager, Cloud Logging, GitHub Actions CI. All costs come from the team's
  $100 Google Cloud credits.

## Contracts (read-only unless you are Karan's assistant on a contract task)
- `contracts/ws_events.md` (+ `ws_events.py`): every WebSocket message.
- `contracts/tools.py`: the 5 tools, return shapes, stubs, Gemini declarations.
- `contracts/schema.sql`: all tables.
- `contracts/data_formats.md`: data and eval file formats.
- `contracts/fixtures/demo_events.json`: the scripted demo, event by event.

## Rules for the assistant
1. Work only on the current task card (in the folder README). Do not add features,
   folders or dependencies it does not ask for; ask first.
2. Never change files in `contracts/`. If a contract seems wrong, stop and say so.
3. Build against the stubs in `contracts/`, never against the other person's folder.
4. Keep it simple and boring: small files, plain functions, no new frameworks.
5. Every write action goes through a spoken read-back and a "yes".
6. Label all mock data as `mock` in API responses and the UI.
7. Never put keys or secrets in code; read them from environment variables (`.env.example`).
8. Before saying "done", run the card's done-check yourself and show its output (test
   results, a screenshot or a screen recording).
9. The person you work with may not read code. Explain every change in plain language:
   what you changed, why, how you checked it, and anything still unsure.
10. Commit small working steps with clear messages; open a pull request when the card's
    done-check passes. CI must be green.
