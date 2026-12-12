<div align="center">

# FixSathi

### Talk to the manual. Fix it on the first visit.

A real-time, voice-to-voice copilot for AC service technicians in India,<br/>
built on the **Gemini Live API** on Google Cloud.

[![Gemini Live API](https://img.shields.io/badge/Gemini_Live_API-native_audio-1a73e8?logo=googlegemini&logoColor=white)](#how-gemini-does-the-work)
[![Vertex AI](https://img.shields.io/badge/Vertex_AI-us--central1-4285F4?logo=googlecloud&logoColor=white)](#architecture)
[![Cloud Run](https://img.shields.io/badge/Cloud_Run-deployed-34A853?logo=googlecloud&logoColor=white)](https://fixsathi-sajxyty2ga-uc.a.run.app)
[![Postgres + pgvector](https://img.shields.io/badge/Cloud_SQL-Postgres_16_+_pgvector-336791?logo=postgresql&logoColor=white)](#the-knowledge-behind-every-answer)
[![Tests](https://img.shields.io/badge/tests-139_backend_·_6_frontend-43cf8f)](#run-it-yourself)
[![Demo video](https://img.shields.io/badge/Demo_video-2_min-FF0000?logo=youtube&logoColor=white)](https://youtu.be/tRZU-x6Lacg)

**[Open the live demo](https://fixsathi-sajxyty2ga-uc.a.run.app)** · **[Watch the 2-minute video](https://youtu.be/tRZU-x6Lacg)** · [What to try](#try-it-in-two-minutes) · [Measured results](#measured-results) · [Architecture](#architecture) · [Trust by design](#trust-by-design)

Team **JapaniJasoos** · Build with Google Gemini 2026 · Challenge 1: Voice-Powered Enterprise Knowledge & Decision Agent

<img src="docs/images/split-screen.png" alt="The live demo: the technician's phone and the senior engineer's page side by side on one shared job" width="100%"/>

<sub>The live demo: the technician's phone (middle) and the senior engineer's page (right) working on one shared job. <a href="https://youtu.be/tRZU-x6Lacg">Watch it run in the 2-minute video.</a></sub>

</div>

---

## The problem

Ravi is fixing a split AC on a balcony in 40°C heat. The outdoor fan won't start. His hands are on the unit, the
traffic is loud, and the answer is somewhere in a 162-page English service manual he will never open on site.
So he guesses, orders a fan motor, and comes back days later when it turns out to be the capacitor.

- **40%** of room-AC technicians in India have no formal training, and **57%** were last trained five or more years ago (CEEW, 2023).
- About **1 in 4** field jobs is not fixed on the first visit, and parts cause roughly **half** of those repeat visits (Aquant; Aberdeen).
- The knowledge exists (manuals, service bulletins, past tickets) but it is **in English, on a desk, and in five systems**.

## What FixSathi does

The technician talks to FixSathi through a Bluetooth earphone, in Hindi or English, while his hands stay on the job.

1. **Understands** the symptom as he says it: *"1.5 ton AC, outdoor fan nahi chal raha, compressor chal raha hai."*
2. **Finds the answer** in the brand's English service manual, bulletins and past tickets, and **names the source**.
3. **Reads out the safety steps** first: power off, wait for the capacitors to discharge, no flame near R32.
4. **Guides one test at a time**, in the manual's order, cheapest and safest first. *"Pehle capacitor check karo. Motor order mat karna abhi."*
5. **Judges the reading**: 0.3 µF against a rated 2.5 µF is a **FAIL**. Only now is a part on the table.
6. **Checks stock, reads the order back, and waits for a spoken "haan"** before it raises the parts request and updates the job card.
7. **Escalates** to a senior engineer with a job summary when it has no grounded answer. When the senior accepts, FixSathi tells the technician out loud.

<img src="docs/images/phone-flow.png" alt="Three phone screens: starting in Hindi, a failed capacitor test with an order waiting for a yes, and the shared chat history with the senior's accept" width="100%"/>

> **Right fix, right part, first visit.** FixSathi never proposes a part from an error code or a symptom alone.
> A failed test reading always comes first, and the backend enforces it.

---

## Try it in two minutes

Open **[fixsathi-sajxyty2ga-uc.a.run.app](https://fixsathi-sajxyty2ga-uc.a.run.app)**. Each visit gets its own fresh demo job, so you never see
someone else's orders. Every option opens in its own tab on that same job.

<img src="docs/images/hub.png" alt="The demo hub on a laptop and on a phone" width="100%"/>

| Step | Where | Say or do | What you'll see and hear |
| --- | --- | --- | --- |
| 1 | Technician tab | *"1.5 ton AC, outdoor fan nahi chal raha, compressor chal raha hai"* | Safety steps, the manual section and ticket T-118 as sources, *"capacitor check karo"* |
| 2 | Technician tab | *"Capacitor ka reading 0.3 aa raha hai"* | Red **FAIL** card (0.3 vs 2.5 µF), then *"Van stock se capacitor order karun?"* |
| 3 | Technician tab | *"Haan"* | Parts request raised, job card updated, both saved to the chat history |
| 4 | Technician tab | *"Doosri site pe compressor do minute mein trip ho jaata hai, senior ko bhejo"* | No grounded answer, so it offers a senior. Say *"haan"* |
| 5 | Senior tab | Press **Accept & call Ravi** | The technician's tab **says it out loud** and the accept appears in his history |

Try interrupting FixSathi mid-sentence, or say *"nahi"* when it asks to order. Flip **Hindi | English** at the top of the phone.

<details>
<summary><b>Hindi | English, one tap</b> (Hindi is written the way technicians type it, in Roman letters)</summary>
<br/>
<img src="docs/images/hindi-english.png" alt="The same screen in Hindi and in English" width="70%"/>
</details>

---

## How FixSathi meets the challenge

Every capability Challenge 1 asks for, and where it lives in the product.

| Challenge 1 asks for | FixSathi | Where |
| --- | --- | --- |
| Native real-time voice, turn-taking, interruptions | Gemini Live native audio both ways; barge-in stops playback and flushes queued audio | `backend/agent/bridge.py`, `frontend/app/src/audio` |
| Vernacular and code-switched fluency | Hindi (as typed in Roman letters) and English, switchable mid-job | `backend/agent/live.py`, `frontend/app/src/history.ts` |
| Cross-language retrieval | A Hindi question finds the answer in an **English** manual and English tickets | `backend/knowledge/search.py` |
| Multi-source enterprise knowledge | Real Midea R32 service manual (162 pages), a service bulletin, 30 past tickets | `data/`, `backend/knowledge/` |
| Search and synthesis into a spoken answer | Hybrid search, then Gemini speaks one step at a time with the source | `search_knowledge`, `show_step` |
| Grounded action execution | Test result, stock check, parts request, job-card update, escalation in Postgres | `backend/actions/tools.py` |
| Trust and safety: cite sources, spoken read-back | Sources on screen; every write waits for a spoken "haan"; safety steps enforced | `backend/agent/gates.py` |
| Acoustic and field resilience | Tested with street noise at 10 dB and 5 dB SNR; survives network drops with session resumption | [Measured results](#measured-results) |
| Demo: interruption, code-switching, grounded answer, real write, visible latency | All five, live, with latency on every turn | [Try it](#try-it-in-two-minutes) |
| **Bonus**: capture spoken knowledge into shareable outputs | Each job's conversation, test readings and decisions are saved as one shared timeline that both the technician and the senior see | `GET /jobs/{id}/timeline` |

---

## Measured results

Every number below is measured, not estimated. We would rather show an honest 88% than a made-up 99%.

### Accuracy on noisy, spoken questions

30 spoken questions (20 Hindi, 10 English), each played **clean**, with **outdoor street noise at 10 dB SNR**, and again at **5 dB SNR**,
through the real pipeline: audio in → Gemini Live → tool calls → search. Each question lists every acceptable answer
(the manual sections and past tickets that answer it).

| Language | Questions | Clean | 10 dB noise | 5 dB noise |
| --- | ---: | ---: | ---: | ---: |
| **Right source in the top 3** — Hindi | 20 | **100%** | **94%** | **88%** |
| **Right source in the top 3** — English | 10 | **100%** | **100%** | **100%** |
| **Right tool called** — all | 30 | **97%** | **97%** | **93%** |

<sub>Questions were voiced with Piper text-to-speech (Hindi and English voices) and mixed with recorded street noise.
On typed (text-only) questions, the search finds an acceptable source 95% of the time.</sub>

### Latency, on every turn

Measured from **the end of the technician's speech** to **the first reply audio** leaving the backend, on 317 turns
(`GET /metrics/latency`, defined in `contracts/latency.md`). The phone shows this number live after every reply.

| Turn type | Turns | p50 | p95 |
| --- | ---: | ---: | ---: |
| No tool call (a yes, a clarification, small talk) | 22 | **1.4 s** | **2.5 s** |
| With a tool call (search, test result, order) | 295 | **4.9 s** | **6.0 s** |
| All turns | 317 | **4.9 s** | **6.0 s** |

A search turn is about **1.8 s of embedding and search** plus **3.2 s for Gemini** to read the results and start speaking.
Plain turns feel like a conversation; search turns are where the time goes. Next on our list: a short spoken
acknowledgement (*"ek second, manual dekh raha hoon"*) the moment a search starts, so the wait never feels silent.

---

## Architecture

```mermaid
flowchart LR
    subgraph Field["On site"]
        T["Technician phone<br/>React web app<br/>mic + Bluetooth earphone"]
    end
    subgraph Office["Service centre"]
        S["Senior engineer<br/>supervisor page"]
    end
    subgraph GCP["Google Cloud"]
        direction TB
        R["FastAPI on Cloud Run<br/>voice bridge + tool server<br/>read-back, safety and<br/>test-before-part gates"]
        G["Gemini Live API<br/>Vertex AI, native audio<br/>function calling"]
        E["gemini-embedding-001<br/>768-d, multilingual"]
        DB[("Cloud SQL Postgres 16<br/>+ pgvector<br/>manual, bulletin, tickets<br/>job cards, stock, orders,<br/>escalations, chat history")]
        SM["Secret Manager"]
    end
    T <-- "WebSocket<br/>PCM16 audio + events" --> R
    R <-- "live session<br/>audio + tool calls" --> G
    R -- "embed query" --> E
    R <--> DB
    S <-- "REST, live" --> R
    SM -. "DB password" .-> R
```

**The phone only ever talks to our backend.** The backend holds the Gemini Live session, runs every tool, and
enforces every gate, so the safety and read-back rules live in code, in one place, not in a prompt. Session state
(the pending action, the resume handle, the safety flag) lives in Postgres, so a reconnect to another Cloud Run
instance picks up exactly where it stopped.

### One repair, end to end

```mermaid
sequenceDiagram
    autonumber
    actor Ravi as Technician
    participant App as Phone app
    participant B as Backend (gates)
    participant G as Gemini Live
    participant K as Knowledge (pgvector)
    participant D as Job systems (mock)
    actor Sr as Senior engineer

    Ravi->>App: "Outdoor fan nahi chal raha"
    App->>B: audio stream
    B->>G: audio
    G->>B: search_knowledge("outdoor fan will not start")
    B->>K: hybrid search
    K-->>B: Midea manual section + ticket T-118 (grounded)
    B-->>G: results
    G->>B: show_step("Fan capacitor check karo", electrical)
    B-->>App: safety card first (backend rule), then the step
    G-->>Ravi: "Pehle power off. Phir capacitor check karo. Motor order mat karna abhi."
    Ravi->>G: "Reading 0.3 aa raha hai"
    G->>B: record_test_result(0.3 µF, rated 2.5)
    B->>D: save test: FAIL
    G->>B: check_part_stock → create_parts_request
    Note over B: Held. A part needs a FAIL test<br/>and a stock check in this session.
    B-->>Ravi: read-back: "Van stock se capacitor order karun?"
    Ravi->>B: "Haan"
    B->>D: parts request PR-1042, job card updated
    Ravi->>G: "Compressor trip ho raha hai, senior ko bhejo"
    G->>B: search → not grounded → escalate_to_senior (after "haan")
    B->>D: escalation E-311
    D-->>Sr: appears on the supervisor page within 2 s
    Sr->>D: Accept & call Ravi
    B-->>G: note: senior accepted
    G-->>Ravi: "Senior engineer ne accept kar liya, aapko call aa raha hai."
```

---

## How Gemini does the work

| Gemini capability | How FixSathi uses it |
| --- | --- |
| **Live API, native audio in and out** | No separate speech-to-text or text-to-speech. Gemini hears Hindi, English, accents and noise directly, and answers in a natural voice. |
| **Barge-in and voice activity detection** | The technician can cut in mid-sentence. The phone stops playback and drops queued audio at once. |
| **Function calling, 7 tools** | `search_knowledge`, `show_step`, `record_test_result`, `check_part_stock`, `create_parts_request`, `update_job_card`, `escalate_to_senior` |
| **Session resumption** | A dropped network, or Gemini asking the session to reconnect, does not lose the job. The backend and phone reconnect with the latest handle. |
| **Context window compression** | Long repairs stay in one session. |
| **Input and output transcription** | Every line is saved to the job's chat history and shown on both screens. |
| **gemini-embedding-001** | Multilingual embeddings put a Hindi question next to the English manual paragraph that answers it. |

---

## Trust by design

Gemini decides what to say. **The backend decides what is allowed to happen.** These rules are code, not prompt
instructions, and each one has tests.

```mermaid
flowchart TD
    A["Gemini wants to act"] --> B{"Step or write?"}
    B -- "show_step" --> C{"A search in the<br/>last 3 turns?"}
    C -- no --> C1["Refused: search first"]
    C -- yes --> D{"Electrical or<br/>refrigerant work?"}
    D -- yes --> D1["Safety card sent first<br/>power off · discharge · no flame near R32"]
    D -- no --> S["Step shown"]
    D1 --> S
    B -- "parts request" --> E{"FAIL reading and a<br/>stock check this session?"}
    E -- no --> E1["Refused: test before part"]
    E -- yes --> F["Read back out loud"]
    B -- "job card · escalation" --> F
    F --> H{"Technician says"}
    H -- "haan" --> I["Written to the system<br/>and the audit log"]
    H -- "nahi" --> J["Cancelled"]
    H -- "unclear" --> K["Asked once more,<br/>then cancelled"]
    H -- "30 s silence" --> J
```

- **Test before part.** A parts request needs a FAIL test result and a stock check in the same session. Part codes are matched to the real catalogue, so Gemini cannot invent one.
- **Spoken read-back.** Every write (parts request, job card, escalation) is read back and waits for a clear yes. He can answer before the question ends. "No" always wins over "yes". An unclear answer is asked once, then cancelled.
- **Safety first, always.** Power isolation before the first electrical step, R32 steps before every refrigerant step. A step that mentions a capacitor or wiring is treated as electrical even if Gemini labels it a visual check.
- **Grounded or escalate.** If no source scores above the grounding threshold, FixSathi does not guess: it offers a senior engineer.
- **Everything is logged.** Each action goes to an audit log with the exact words that confirmed it.
- **Mock data says so.** Stock, job cards and escalations are labelled *mock* in the API and on screen.

---

## The knowledge behind every answer

- **Real manual:** the public Midea XTREME ON/OFF R32 service manual (162 pages, fixed-speed split ACs), plus one service bulletin and 30 past tickets. 219 searchable chunks in total.
- **Fault tables read properly.** The manual's troubleshooting table has sideways column headers and star marks for which causes apply. We read it with character positions (pdfplumber), so *"Condenser (Outdoor) fan will not start"* becomes one chunk listing exactly its five causes and tests.
- **Hybrid search.** Vector similarity (pgvector, cosine) plus a keyword boost for exact terms like part names and error codes.
- **Variety in the top 3.** One chunk per document section, a guaranteed slot for the best manual passage, and at most two tickets, so the technician gets the manual *and* field experience.
- **A calibrated grounding threshold (0.66).** Set from the eval: the best off-topic score was 0.65, and 90% of answerable questions scored 0.69 or higher.

Each change was kept only if it raised the measured eval score; together they produced the results above.

---

## Two people, one job

<img src="docs/images/senior.png" alt="The supervisor page with an accepted escalation" width="100%"/>

The senior engineer sees escalations arrive live, with the job, the technician and a summary of the fault and the tests
already done. Pressing **Accept & call** is saved to the job's shared timeline. Within seconds the technician's phone shows
it, and FixSathi **says it out loud**, so a technician on a ladder knows help is coming without looking at the screen.

Every job keeps one timeline (`GET /jobs/{job_id}/timeline`): what was said, every test result, every part ordered,
and every escalation and accept. It is stored in the database, so it survives a refresh, a reconnect or a switch to another phone.

---

## Run it yourself

**Prerequisites:** Python 3.11, Node 20, Docker, and a Google Cloud project with Vertex AI enabled (see `docs/gcp_setup.md`).

```bash
git clone https://github.com/karandomguy/fixsathi && cd fixsathi
cp .env.example .env                       # project id, region, DATABASE_URL (no secrets in code)
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

docker compose up -d db                    # Postgres 16 + pgvector on localhost:5433
python db/seed_db.py                       # mock job cards and parts stock
curl -L -o data/manual.pdf "<manual URL in data/SOURCES.md>"
python scripts/ingest.py                   # chunk + embed the manual, bulletin and tickets

python scripts/check_live.py               # check Gemini Live works with your login
uvicorn backend.main:app --reload --port 8080
cd frontend/app && npm ci && npm run dev   # open http://localhost:5173
```

**Tests:** `pytest -q` (127 backend tests: gates, bridge, tools, search, timeline) and `npm test` in `frontend/app`.

**Deploy:** `bash scripts/deploy_gcp.sh all` creates Cloud SQL, the secret and the Cloud Run service, copies the data, and deploys.
Later deploys: `bash scripts/deploy_gcp.sh app`. One service serves the hub (`/`), the split screen (`/demo/<job>`),
the technician app (`/j/<job>`), the supervisor page (`/console/`) and the WebSocket.

---

## What's real and what's mock

| Real | Mock (and labelled so) |
| --- | --- |
| Gemini Live voice, tool calls, session resumption | Job cards, parts stock and van inventory |
| The Midea service manual and its fault tables | 30 past tickets (written by us, from the manual's faults) |
| Search, grounding threshold, every safety and read-back gate | Parts requests and escalations (real rows, fictional systems) |
| Latency and accuracy numbers | The service bulletin |

## Project map

```
backend/
  agent/        voice bridge, Gemini Live session, gates, tools, session state
  knowledge/    chunking, fault-table parsing, embeddings, hybrid search, text eval
  actions/      tools on the (mock) job systems, supervisor API, timeline + demo jobs
  metrics/      per-turn latency
contracts/      WebSocket events, tool signatures, gates, latency rule, schema, demo script
frontend/
  app/          hub, split screen and technician phone app (React + Vite)
  supervisor/   senior engineer page
eval/           30 questions with acceptable answers, and the runner
data/           manual source, bulletin, tickets
scripts/        ingest, Gemini check, deploy
```

## What's next

- A spoken acknowledgement the moment a search starts, to make search turns feel instant.
- Real recordings from technicians in the field, alongside the synthetic test voices.
- More Indian languages (Kannada, Telugu, Marathi, Bengali), one switch away.
- Connectors for real CRM and inventory systems in place of the mock tables.
- Learning from each closed job: confirmed fixes become new searchable tickets.

## Team JapaniJasoos

**Karan Kumar Bhagat** and **Yash Bodke**. Built for Build with Google Gemini 2026, Challenge 1.
