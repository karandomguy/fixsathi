# How the gates work (v2). Owner: Karan (Feature A2). Implement exactly this.

The judges liked the spoken read-back and the R32/R290 safety card most. Both are
enforced in backend code, not left to the prompt.

## 1. Read-back gate
Gated tools: `create_parts_request`, `update_job_card`, `escalate_to_senior`
(`GATED_TOOLS` in `contracts/tools.py`). `record_test_result` is logged but not gated.

1. Gemini calls a gated tool. The backend does **not** run it. It stores it as the single
   pending action (in the `sessions` table, so it survives a reconnect) and sends
   `action_proposed` (tool, params, read-back sentence) to the app.
2. The backend answers Gemini's tool call with
   `{"status": "awaiting_confirmation", "say": "<read-back sentence>"}` so Gemini speaks the
   read-back. The system prompt says: "after awaiting_confirmation, do not call the tool
   again; the system will tell you the result."
3. The backend waits for the technician's next **final** input transcript and classifies it
   in code (`classify_reply` in backend/agent):
   - Normalise: lowercase, strip punctuation, split into **whole words** (never substring
     matching: "ha" must not match "hai", "no" must not match "nokia").
   - Match whole words or the listed two-word phrases against the lists below. Transcripts
     may come in Latin or Devanagari script, so every list has both.
   - **No wins over yes** if both appear ("haan... nahi ruko" = no).
4. Outcomes:
   - **Yes:** run the tool, write `audit_log` with `confirmed_by_voice = true` and the
     confirming transcript, send `action_done` (ok), send Gemini a short text turn with the
     result ("Done: request PR-1042 raised").
   - **Unclear:** Gemini asks once more ("haan ya nahi?"); a second unclear answer cancels.
   - **No / unclear twice / timeout (30 s) / a new tool call:** cancel, send `action_done` with
     `cancelled: true` and the reason, tell Gemini.
   - **Speaking over the read-back** does not cancel: what he says is his answer and is judged
     like any other ("yes, send it" before the question ends runs the action).
5. Only one pending action at a time.

### Word lists (start here; add misheard forms found in real transcripts)
| | Latin | Devanagari |
| --- | --- | --- |
| Yes | haan, han, haa, haanji, ha ji, yes, yeah, yep, yup, sure, ok, okay, confirm, theek hai, thik hai, sahi hai, kar do, karo, chalega, bhejo, bhej do, go ahead, do it, send it | हाँ, हां, हा, हाँजी, जी हाँ, ठीक है, सही है, कर दो, करो, चलेगा |
| No | nahi, nahin, nai, na, mat, ruko, no, cancel, stop, don't, wait (a reply that starts with "no" is no) | नहीं, नही, ना, मत, रुको |

Note "ha" (bare) is deliberately not on the yes list: too often a fragment. Single-letter
and two-letter tokens only count when they are the whole reply ("na", "ha").

### Tests (pytest, recorded or real transcripts from check_live.py)
yes; no; "haan... nahi ruko" (no wins); "hai" alone (unclear, not yes); unclear twice;
timeout; new tool call while pending; Devanagari "हाँ".

## 2. Safety rule
- The job card stores `refrigerant` (R32 for job #4821).
- `show_step(text, kind)`: kind is `check`, `electrical` or `refrigerant`. The prompt says:
  call `show_step` BEFORE saying any step.
- On the first `electrical` or `refrigerant` step of the session, and on **every**
  `refrigerant` step, the backend:
  1. sends the `safety` event (isolate power; wait 3 minutes for capacitors to discharge;
     plus the R32/R290 flammability steps when the unit uses them),
  2. returns `safety_first: [...]` in the `show_step` tool response so Gemini reads the
     safety steps aloud before the step,
  3. only then sends the `step` event.
- `safety_sent` is stored in the `sessions` table, so a reconnect does not replay or lose it.

## 3. Grounded / escalation rule
- `search_knowledge` returns `grounded: true` only if the top chunk's score is at or above
  `GROUNDED_THRESHOLD` (0.66, set on the real text eval: off-topic questions max 0.65; cross-language scores
  run lower).
- If `grounded` is false, the backend adds to the tool response: "No grounded answer. Do not
  guess. Offer escalation to a senior engineer." Gemini then calls `escalate_to_senior`, and
  the read-back gate applies ("Senior engineer ko bhejun?").
- The prompt also escalates when the technician asks for a senior or asks the same question
  twice.
- 5 scripted escalation cases in tests.

## 4. Test before part (core rule)
The prompt: never propose a part from an error code or a symptom alone. Ask for the test that
confirms the cause, cheapest and safest first, in the manual's troubleshooting order. Propose a
part only after `record_test_result` returns FAIL for it. The scripted run in tests checks that
no `create_parts_request` happens before a FAIL.

## 5. Backend guards added in A2 (beyond the prompt)
- **Only a gated call supersedes a pending one.** Read calls (`search_knowledge`, `show_step`,
  `check_part_stock`, `record_test_result`) while a read-back is pending do not cancel it.
- **A repeat of the same call is not a second write.** The same tool with the same params
  while pending gets the read-back again; after it ran on a yes it gets `already_done`.
- **Test before part is enforced in code.** `create_parts_request` is refused (error
  "Blocked: no failed test ...") unless this session recorded a FAIL test result.
- **Writes go to the session's job.** `job_id` from Gemini is replaced with the job of the
  session before any write.
- **The agent writes `audit_log`** for every tool write (`record_test_result` with
  `confirmed_by_voice = false`; gated tools with `true` and the confirming transcript).
  Feature D's functions do not write `audit_log` themselves.
- **Step kind is never weaker than its words.** A step that mentions a capacitor, wiring, motor,
  PCB etc. is treated as `electrical`; gas, leak, brazing, pressure etc. as `refrigerant`, even if
  Gemini sent `check` (first real run: "Check outdoor fan capacitor value" came as `check`).
- **Stock before parts.** `create_parts_request` is refused unless its `part_code` came from a
  `check_part_stock` result in this session (first real run: Gemini invented a part code).
  The read-back names the part ("Fan capacitor 2.5 uF"), not the code.
- **System notes wait for the agent's turn to end**, so a gate result never cuts the agent off.
