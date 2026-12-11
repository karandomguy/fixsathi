# WebSocket contract (v2): app <-> agent

Owner: Karan. Changing this file needs a heads-up to Bodke. The Python mirror is
`contracts/ws_events.py`; CI checks the two agree with `contracts/fixtures/demo_events.json`.

Endpoint: `wss://<backend>/ws/session`

## Framing

| Frame | Direction | Content |
| --- | --- | --- |
| Binary | app -> agent | Mic audio: raw PCM, 16-bit little-endian, **16 kHz**, mono, 40 ms chunks (1,280 bytes). |
| Binary | agent -> app | Agent voice: raw PCM, 16-bit little-endian, **24 kHz**, mono. Play in order as it arrives. |
| Text | both ways | One JSON object per frame, always with a `"type"` field. |

Unknown `type` values must be ignored, not crash the app.

## What triggers each agent event

| Event | Sent when | Produced by |
| --- | --- | --- |
| `session_ready` | Gemini session is open (new or resumed) | A1 |
| `status` | the agent's state changes | A1 |
| `transcript` | Gemini input or output transcription arrives | A1 |
| `interrupted` | Gemini reports the technician spoke over it | A1 |
| `step` | Gemini calls `show_step` (after any `safety`) | A2 |
| `safety` | backend safety rule: first electrical/refrigerant step of the session, and every refrigerant step | A2 |
| `source` | `search_knowledge` returns chunks that the answer uses | A2 |
| `test_result` | Gemini calls `record_test_result` | A2 (D does the DB write) |
| `action_proposed` | Gemini calls a gated tool; the gate holds it | A2 |
| `action_done` | the gate runs or cancels the held tool | A2 |
| `escalated` | `escalate_to_senior` ran after a yes | A2 |
| `latency` | after each agent turn's first audio | C |
| `error` | anything the app should show or retry | A1 |

## App -> agent (JSON)

### session_start
First message after connecting. On a reconnect, send the last `resume_handle` you got.
```json
{"type": "session_start", "job_id": "4821", "language_hint": "hi-IN", "resume_handle": null}
```
`language_hint`: `hi-IN` (Hinglish) or `en-IN` (English). Optional.

### control
```json
{"type": "control", "action": "pause"}
```
`action`: `pause` | `resume` | `end` | `language`.

`language` carries `"lang": "hi-IN"` (Hindi, written in Roman letters) or `"en-IN"`, sent when the technician flips the
Hindi | English switch. The agent replies in that language from its next answer on.

## Agent -> app (JSON)

### session_ready
`resume_handle` changes during the session; the agent re-sends `session_ready` with the newest one. Keep the latest.
```json
{"type": "session_ready", "session_id": "s_01", "resume_handle": "h_abc", "resumed": false, "job": {"job_id": "4821", "customer_area": "HSR Layout", "appliance": "1.5 ton split AC (fixed speed)", "unit_type": "fixed_speed", "refrigerant": "R32", "brand": "Brand X", "complaint": "Not cooling; outdoor fan not running", "status": "open", "mock": true}}
```

### status
```json
{"type": "status", "state": "listening"}
```
`state`: `listening` | `thinking` | `speaking` | `reconnecting` | `paused` | `ended`.

### transcript
```json
{"type": "transcript", "turn_id": 3, "speaker": "technician", "text": "outdoor fan nahi chal raha", "final": true}
```
`speaker`: `technician` | `agent`. `final: false` means a partial line that will be replaced.

### interrupted
The technician spoke over the agent. The app must **stop playback and flush every queued agent audio buffer at once** (target: under 100 ms).
```json
{"type": "interrupted", "turn_id": 3}
```

### step
The one instruction to show in big text. Never sent before the `safety` event it depends on.
```json
{"type": "step", "turn_id": 3, "text": "Check the fan capacitor", "kind": "electrical"}
```
`kind`: `check` | `electrical` | `refrigerant`.

### safety
Red card + read aloud. Sent only by the backend safety rule, never by the prompt.
```json
{"type": "safety", "turn_id": 3, "refrigerant": "R32", "steps": ["Switch off and isolate power", "Wait 3 minutes for capacitors to discharge", "R32 is flammable: no flame or spark nearby"]}
```

### source
```json
{"type": "source", "turn_id": 2, "source_type": "manual", "title": "Split AC service manual", "section": "Troubleshooting: outdoor fan does not run", "snippet": "Check fan capacitor (2.5 uF)...", "score": 0.84}
```
`source_type`: `manual` | `bulletin` | `ticket`.

### test_result
```json
{"type": "test_result", "result_id": "TR-7", "test": "fan_capacitor", "value": 0.3, "unit": "uF", "rated_value": 2.5, "verdict": "FAIL", "mock": true}
```
`verdict`: `PASS` | `FAIL` (rule: `verdict_for` in `contracts/tools.py`, rated value +/-10%).

### action_proposed
A gated write the agent wants to do. Nothing is written until the technician says yes.
```json
{"type": "action_proposed", "action_id": "a_7", "tool": "create_parts_request", "params": {"job_id": "4821", "part_code": "CAP-2.5", "quantity": 1, "source_location": "Van: Ravi"}, "readback": "Van stock se ek 2.5 microfarad capacitor job 4821 pe chadhaun?"}
```

### action_done
```json
{"type": "action_done", "action_id": "a_7", "tool": "create_parts_request", "ok": true, "cancelled": false, "result": {"request_id": "PR-1042", "status": "raised", "mock": true}}
```
Cancelled (no, timeout, unclear twice, interruption, new tool call): `"ok": false, "cancelled": true, "result": {"reason": "technician_said_no"}`.
`reason`: `technician_said_no` | `timeout` | `unclear_twice` | `interrupted` | `superseded`.

### escalated
```json
{"type": "escalated", "escalation_id": "E-311", "reason": "no_grounded_source", "summary": "1.5T split AC; compressor trips after 2 min; capacitor and winding OK; no match in manual or tickets."}
```
`reason`: `no_grounded_source` | `asked_twice` | `unclear_audio` | `technician_request`.

### latency
One per agent turn. Definition: `contracts/latency.md`.
```json
{"type": "latency", "turn_id": 3, "first_audio_ms": 820, "start_source": "gemini_vad", "had_tool_call": true, "tools": [{"name": "search_knowledge", "ms": 210}], "p50_ms": 900, "p95_ms": 1600}
```

### error
```json
{"type": "error", "code": "gemini_unavailable", "message": "Voice service not reachable, retrying"}
```
