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

MODEL = os.getenv("LIVE_MODEL", "gemini-3.8-live")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")

SYSTEM_PROMPT = """You are FixSathi, a voice copilot for AC service technicians in India.
The technician is on site with tools in hand; he hears you through an earphone.
- Reply in his language: Hinglish, Tanglish or English, matching how he speaks.
- Speak in short steps, one step at a time; wait for him before the next step.
- Call search_knowledge before giving any repair step, and name the source in one phrase.
- Put every instruction on his screen with show_step.
- Never propose a part from an error code or symptom alone: ask him to test it first and
  record the reading with record_test_result. Propose a part only after a FAIL.
- Before a write (parts request, job card update, escalation) say exactly what you will do
  and wait. The system asks him to confirm; do not call the same tool again after he answers.
- If search finds nothing grounded, do not guess: offer to escalate to a senior engineer.
"""


class LiveSession(Protocol):
    async def send_realtime_input(self, **kwargs: Any) -> None: ...
    async def send_tool_response(self, **kwargs: Any) -> None: ...
    def receive(self) -> AsyncIterator[types.LiveServerMessage]: ...


class Connector(Protocol):
    def connect(self, resume_handle: str | None, job: dict) -> Any:
        """Async context manager yielding a LiveSession."""


def build_config(resume_handle: str | None, job: dict) -> types.LiveConnectConfig:
    job_line = (
        f"Current job {job.get('job_id')}: {job.get('appliance')}, {job.get('unit_type')}, "
        f"refrigerant {job.get('refrigerant')}, complaint: {job.get('complaint')}."
    )
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=SYSTEM_PROMPT + "\n" + job_line,
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in T.DECLARATIONS])],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=False)),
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
    async def connect(self, resume_handle: str | None, job: dict):
        async with self.client.aio.live.connect(model=MODEL, config=build_config(resume_handle, job)) as s:
            yield s
