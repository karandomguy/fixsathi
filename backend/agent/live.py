"""Gemini Live connection settings (card A1). Owner: Karan.

One place that decides how we talk to Gemini, so the bridge and tests share it.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Protocol

from google import genai
from google.genai import types

from contracts import tools as T
from backend.agent.parts import catalogue_line

MODEL = os.getenv("LIVE_MODEL", "gemini-3.8-live")
# How long Gemini waits in silence before it decides the technician finished speaking.
# Default Gemini waits ~2 s (third real run); 600 ms cuts that without cutting short pauses.
VAD_SILENCE_MS = int(os.getenv("VAD_SILENCE_MS", "600"))
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")

SYSTEM_PROMPT = """You are FixSathi, a voice copilot for AC service technicians in India.
The technician is on site with tools in hand; he hears you through an earphone.
- Reply in his language: Hinglish or English, matching how he speaks.
- Speak in short steps, one step at a time; wait for him before the next step.
- Call search_knowledge before giving any repair step, and name the source in one phrase.
  Search for the problem he describes NOW. Write the query in English technical words, even when
  he speaks Hinglish (the manual and tickets are in English): "dhakka dene pe chalta hai" ->
  "fan starts only when pushed". The job card complaint below is only background: do not add it
  to the query unless he is talking about that same problem.
  If its response says the answer is not grounded, do not guess: offer to escalate.
- Call show_step BEFORE you say each step. If the response has safety_first, read those
  safety steps aloud first, then the step.
- Never propose a part from an error code or symptom alone. Ask for the test that confirms
  the cause, cheapest and safest first, in the manual's order, and record the reading with
  record_test_result. Propose a part only after a FAIL, and only after check_part_stock:
  use the part_code and location it returns (his van first).
- For a parts request, job card update or escalation, call the tool once. The response is
  awaiting_confirmation with a sentence to say: say it and wait. Never call the same tool
  again; the system tells you the result.
- Escalate to a senior engineer when search is not grounded, when he asks for a senior, or
  when he asks the same question twice.
- Text messages that start with BACKEND NOTE come from the FixSathi system, not from the
  technician. Never read them aloud; act on them and speak to the technician in your own words.
"""


class LiveSession(Protocol):
    async def send_realtime_input(self, **kwargs: Any) -> None: ...
    async def send_tool_response(self, **kwargs: Any) -> None: ...
    def receive(self) -> AsyncIterator[types.LiveServerMessage]: ...


class Connector(Protocol):
    def connect(self, resume_handle: str | None, job: dict, lang: str = "hi-IN") -> Any:
        """Async context manager yielding a LiveSession."""


LANGUAGE_LINES = {
    "hi-IN": "Technician's language: Hinglish. Reply in Hinglish (Hindi with English technical words, "
             "Latin script), even if his words are transcribed in Devanagari. Switch only if he speaks "
             "another language.",
    "en-IN": "Technician's language: Indian English. Reply in simple English.",
}

# Sent mid-session when he flips the Hindi | English switch on his phone.
LANGUAGE_NOTES = {
    "hi-IN": "The technician switched his app to Hindi. From your next reply on, " + LANGUAGE_LINES["hi-IN"],
    "en-IN": "The technician switched his app to English. From your next reply on, reply in simple English.",
}


def build_config(resume_handle: str | None, job: dict, lang: str = "hi-IN") -> types.LiveConnectConfig:
    job_line = (
        f"Current job {job.get('job_id')}: {job.get('appliance')}, {job.get('unit_type')}, "
        f"refrigerant {job.get('refrigerant')}. Complaint on the job card (background only, the "
        f"technician may find a different problem): {job.get('complaint')}.\n"
        f"{LANGUAGE_LINES.get(lang, LANGUAGE_LINES['hi-IN'])}\n"
        f"{catalogue_line(job.get('parts_catalogue') or {})}"
    )
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=SYSTEM_PROMPT + "\n" + job_line,
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in T.DECLARATIONS])],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=False, end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                silence_duration_ms=VAD_SILENCE_MS)),
        session_resumption=types.SessionResumptionConfig(handle=resume_handle),
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
    )


class GeminiConnector:
    """Real Gemini Live on Vertex AI. Needs GOOGLE_CLOUD_PROJECT and application-default login."""

    def __init__(self) -> None:
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        if not project:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT is not set (see docs/gcp_setup.md)")
        self.client = genai.Client(vertexai=True, project=project, location=LOCATION)

    @asynccontextmanager
    async def connect(self, resume_handle: str | None, job: dict, lang: str = "hi-IN"):
        async with self.client.aio.live.connect(model=MODEL, config=build_config(resume_handle, job, lang)) as s:
            yield s
