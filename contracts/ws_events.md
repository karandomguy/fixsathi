# WebSocket contract: app <-> agent

Owner: Karan. Changing this file needs a heads-up to Bodke. The Python mirror is
`contracts/ws_events.py`; CI checks the two agree with `contracts/fixtures/demo_events.json`.

Endpoint: `wss://<backend>/ws/session`

## Framing

| Frame | Direction | Content |
| --- | --- | --- |
| Binary | app -> agent | Mic audio: raw PCM, 16-bit little-endian, **16 kHz**, mono. Send 40 ms chunks (1,280 bytes). |
| Binary | agent -> app | Agent voice: raw PCM, 16-bit little-endian, **24 kHz**, mono. Play in order as it arrives. |
| Text | both ways | One JSON object per frame, always with a `"type"` field. |

Unknown `type` values must be ignored, not crash the app.

## App -> agent (JSON)

### session_start
First message after connecting.
```json
{"type": "session_start", "job_id": "4821", "language_hint": "hi-IN"}
```
`language_hint`: `hi-IN` (Hinglish), `ta-IN` (Tanglish) or `en-IN`. Optional.

### control
```json
{"type": "control", "action": "pause"}
```
`action`: `pause` | `resume` | `end`.

## Agent -> app (JSON)

### session_ready
```json
{"type": "session_ready", "session_id": "s_01", "job": {"job_id": "4821", "customer_area": "HSR Layout", "appliance": "1.5 ton inverter split AC", "brand": "Brand X", "complaint": "Not cooling, E5 on display", "status": "open", "mock": true}}
```

### status
What the agent is doing, for the screen.
```json
{"type": "status", "state": "listening"}
```
`state`: `listening` | `thinking` | `speaking` | `reconnecting` | `paused` | `ended`.

### transcript
```json
{"type": "transcript", "turn_id": 3, "speaker": "technician", "text": "E5 error, outdoor fan nahi chal raha", "final": true}
```
`speaker`: `technician` | `agent`. `final: false` means a partial line that will be replaced.

### interrupted
The technician spoke over the agent. The app must stop playing queued agent audio at once.
```json
{"type": "interrupted", "turn_id": 3}
```

### step
The one instruction to show in big text right now.
```json
{"type": "step", "turn_id": 3, "text": "Power off and check the outdoor fan motor"}
```

### source
Where the answer came from. Can arrive several times per turn.
```json
{"type": "source", "turn_id": 3, "source_type": "manual", "title": "Inverter split AC service manual", "section": "6.2 Error code E5", "snippet": "E5: outdoor fan motor fault...", "score": 0.82}
```
`source_type`: `manual` | `bulletin` | `ticket`.

### safety
Refrigerant safety steps, shown as the red card and read aloud before refrigerant work.
```json
{"type": "safety", "turn_id": 4, "refrigerant": "R32", "steps": ["No open flame within 3 m", "Ventilate the area", "Use the leak detector before brazing"]}
```

### action_proposed
A write the agent wants to do. Nothing is written until the technician says yes.
```json
{"type": "action_proposed", "action_id": "a_7", "tool": "create_parts_request", "params": {"job_id": "4821", "part_code": "FM-15I", "quantity": 1}, "readback": "Fan motor FM-15I, ek piece, job 4821 ke liye order karun?"}
```

### action_done
```json
{"type": "action_done", "action_id": "a_7", "tool": "create_parts_request", "ok": true, "result": {"request_id": "PR-1042", "status": "raised", "mock": true}}
```
If the technician says no, the agent sends `action_done` with `"ok": false` and `"result": {"cancelled": true}`.

### escalated
```json
{"type": "escalated", "escalation_id": "E-311", "reason": "no_grounded_source", "summary": "1.5T inverter AC, intermittent tripping after PCB swap; manual and tickets have no match."}
```
`reason`: `no_grounded_source` | `asked_twice` | `unclear_audio` | `technician_request`.

### latency
One per agent turn.
```json
{"type": "latency", "turn_id": 3, "first_audio_ms": 820, "tools": [{"name": "search_knowledge", "ms": 210}], "p50_ms": 900, "p95_ms": 1600}
```
`p50_ms` and `p95_ms` are over this session so far (Feature C).

### error
```json
{"type": "error", "code": "gemini_unavailable", "message": "Voice service not reachable, retrying"}
```
