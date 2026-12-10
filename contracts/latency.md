# How latency is measured (v2). Owner: Karan (Feature C)

The judges asked for live p50/p95. This is the exact definition we quote with the numbers.

## Per agent turn, measured on the backend
- **Start (end of the technician's speech):** the moment Gemini signals end of user speech
  (`voice_activity_detection_signal` / `voice_activity` in the Live API server messages).
  Fallback only if Gemini sends no signal for that turn: the last 40 ms mic frame whose
  energy is above the noise floor measured in the session's first 2 seconds. Log which
  method was used (`start_source`: `gemini_vad` | `energy`).
  Why not plain energy: in the traffic-noise demo, noise looks like speech, which would
  move the start later and make latency look better than it is.
- **End:** the first reply audio chunk from Gemini reaching the backend.
- Also logged: each tool call's duration, and `had_tool_call`.

## What the number includes and excludes (say this with the numbers)
- Includes: Gemini's processing and the backend <-> Gemini hop (both in us-central1).
- Excludes: the phone <-> backend network (about 50-150 ms on Indian 4G), and the
  extra round trip from India to us-central1 (roughly 250-300 ms more than an India
  region would add, if one were available for this model).

## Reporting
- Live: session p50/p95 in every `latency` event and in the app's panel.
- Final: GET /metrics/latency over 50+ turns on the deployed URL, split by `had_tool_call`.
