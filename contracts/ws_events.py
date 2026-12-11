"""Python mirror of contracts/ws_events.md (v2). Owner: Karan.

Use these names in code instead of typing event strings by hand.
"""

# Audio framing (binary WebSocket frames)
MIC_SAMPLE_RATE_HZ = 16_000      # app -> agent, PCM16 LE mono
AGENT_SAMPLE_RATE_HZ = 24_000    # agent -> app, PCM16 LE mono
MIC_CHUNK_MS = 40
MIC_CHUNK_BYTES = MIC_SAMPLE_RATE_HZ * 2 * MIC_CHUNK_MS // 1000  # 1280

# JSON events, app -> agent. Value = required keys besides "type".
APP_EVENTS = {
    "session_start": ["job_id"],          # optional: language_hint, resume_handle
    "control": ["action"],
}

# JSON events, agent -> app. Value = required keys besides "type".
AGENT_EVENTS = {
    "session_ready": ["session_id", "resume_handle", "resumed", "job"],
    "status": ["state"],
    "transcript": ["turn_id", "speaker", "text", "final"],
    "interrupted": ["turn_id"],
    "step": ["turn_id", "text", "kind"],
    "safety": ["turn_id", "refrigerant", "steps"],
    "source": ["turn_id", "source_type", "title", "section", "snippet"],
    "test_result": ["result_id", "test", "value", "unit", "rated_value", "verdict"],
    "action_proposed": ["action_id", "tool", "params", "readback"],
    "action_done": ["action_id", "tool", "ok", "cancelled", "result"],
    "escalated": ["escalation_id", "reason", "summary"],
    "latency": ["turn_id", "first_audio_ms", "had_tool_call", "tools"],
    "error": ["code", "message"],
}

CONTROL_ACTIONS = {"pause", "resume", "end", "language"}   # language: with "lang", hi-IN | en-IN
STATUS_STATES = {"listening", "thinking", "speaking", "reconnecting", "paused", "ended"}
SPEAKERS = {"technician", "agent"}
SOURCE_TYPES = {"manual", "bulletin", "ticket"}
STEP_KINDS = {"check", "electrical", "refrigerant"}
VERDICTS = {"PASS", "FAIL"}
CANCEL_REASONS = {"technician_said_no", "timeout", "unclear_twice", "interrupted", "superseded"}
ESCALATION_REASONS = {"no_grounded_source", "asked_twice", "unclear_audio", "technician_request"}
LANGUAGE_HINTS = {"hi-IN", "en-IN"}


def missing_keys(event: dict) -> list[str]:
    """Return the required keys an event is missing ([] if it is valid)."""
    t = event.get("type")
    required = AGENT_EVENTS.get(t) or APP_EVENTS.get(t)
    if required is None:
        return ["type"]
    return [k for k in required if k not in event]
