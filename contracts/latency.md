# How latency is measured (v2). Owner: Karan (Feature C)

The judges asked for live p50/p95. This is the exact definition we quote with the numbers.

## Per agent turn, measured on the backend
- **Start (end of the technician's speech):** the EARLIER of two signals, and log which one
  was used (`start_source`: `gemini_vad` | `energy`):
  - Gemini's end-of-user-speech signal (`voice_activity` / `voice_activity_detection_signal`);
  - the last 40 ms mic frame whose energy is above 3x the noise floor measured in the
    session's first 2 seconds.
  Why the earlier one: the first real run showed Gemini sometimes sends its signal late (a
  barge-in turn measured 14 ms against ~1.6 s real). Taking the earlier start can only make
  our number worse, never flattering. Street noise cannot make it flattering either: noise
  pushes the energy end later, so the Gemini signal is used.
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
