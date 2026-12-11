"""Check that Gemini Live works on our Google Cloud project (and our credits pay for it).

Usage:
    python scripts/check_live.py                 # text question -> spoken answer
    python scripts/check_live.py question.wav    # 16 kHz mono WAV -> spoken answer

What it proves:
  1. Vertex AI auth + project + region are right.
  2. `gemini-3.8-live` answers with audio.
  3. Function calling works: it should call `search_knowledge` (stub from contracts/tools.py).
It writes the agent's reply to out_reply.wav (24 kHz) and prints the time to first audio.

Owner: Karan. Read-only tools only; write tools are never run here.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contracts import tools as T  # noqa: E402
from contracts.ws_events import AGENT_SAMPLE_RATE_HZ, MIC_CHUNK_BYTES, MIC_SAMPLE_RATE_HZ  # noqa: E402

load_dotenv()
MODEL = os.getenv("LIVE_MODEL", "gemini-3.8-live")
PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")

SYSTEM = (
    "You are FixSathi, a voice copilot for AC service technicians in India. "
    "Reply in the technician's language (Hinglish or Tanglish), in short spoken steps. "
    "Always call search_knowledge before giving a repair step, and name the source."
)
QUESTION = "1.5 ton inverter AC, E5 error, outdoor fan nahi chal raha. Kya karun?"


async def main(wav_path: str | None) -> None:
    if not PROJECT:
        sys.exit("Set GOOGLE_CLOUD_PROJECT in .env (see docs/gcp_setup.md).")
    client = genai.Client(vertexai=True, project=PROJECT, location=LOCATION)
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=SYSTEM,
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in T.DECLARATIONS])],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )
    print(f"Connecting: model={MODEL} project={PROJECT} location={LOCATION}")
    async with client.aio.live.connect(model=MODEL, config=config) as session:
        t0 = time.perf_counter()
        if wav_path:
            await send_wav(session, wav_path)
        else:
            print(f"Technician (text): {QUESTION}")
            await session.send_realtime_input(text=QUESTION)

        audio, said, timings = bytearray(), [], {}
        try:
            await asyncio.wait_for(listen(session, audio, said, timings), timeout=30)
        except asyncio.TimeoutError:
            print("  (stopped after 30 s)")
        first_audio = timings.get("first_audio")

    out = Path("out_reply.wav")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(AGENT_SAMPLE_RATE_HZ)
        w.writeframes(bytes(audio))
    print(f"FixSathi said: {''.join(said).strip() or '(no transcript)'}")
    if first_audio:
        print(f"Time to first audio: {(first_audio - t0) * 1000:.0f} ms (from this laptop, incl. network)")
    print(f"Saved {len(audio) / (2 * AGENT_SAMPLE_RATE_HZ):.1f} s of audio to {out}. Play it to check the voice.")
    if not audio:
        sys.exit("No audio came back: check the model name, region and that Vertex AI is enabled.")


async def listen(session, audio: bytearray, said: list, timings: dict) -> None:
    """Receive until Gemini finishes a spoken answer.

    Gemini can mark a turn complete right after a tool call; the spoken answer to the tool
    result then arrives in the next turn, so we keep listening until audio has come.
    """
    waiting_for_answer = False
    while True:
        async for msg in session.receive():
            if msg.tool_call:
                responses = []
                for fc in msg.tool_call.function_calls:
                    args = dict(fc.args or {})
                    print(f"  tool call: {fc.name}({args})")
                    if fc.name in T.READ_TOOLS:
                        result = T.STUBS[fc.name](**args)
                    else:
                        result = {"skipped": "write tools are not run in this check"}
                    responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response={"result": result}))
                await session.send_tool_response(function_responses=responses)
                waiting_for_answer = True
            if msg.data:
                timings.setdefault("first_audio", time.perf_counter())
                audio.extend(msg.data)
            sc = msg.server_content
            if sc and sc.input_transcription and sc.input_transcription.text:
                print(f"  heard: {sc.input_transcription.text}")
            if sc and sc.output_transcription and sc.output_transcription.text:
                said.append(sc.output_transcription.text)
            if sc and sc.turn_complete and (audio or not waiting_for_answer):
                return


async def send_wav(session, path: str) -> None:
    with wave.open(path, "rb") as w:
        if w.getframerate() != MIC_SAMPLE_RATE_HZ or w.getnchannels() != 1 or w.getsampwidth() != 2:
            sys.exit("WAV must be 16 kHz, mono, 16-bit.")
        pcm = w.readframes(w.getnframes())
    print(f"Technician (audio): {path}, {len(pcm) / (2 * MIC_SAMPLE_RATE_HZ):.1f} s")
    for i in range(0, len(pcm), MIC_CHUNK_BYTES):
        await session.send_realtime_input(
            audio=types.Blob(data=pcm[i:i + MIC_CHUNK_BYTES], mime_type=f"audio/pcm;rate={MIC_SAMPLE_RATE_HZ}"))
        await asyncio.sleep(0.04)  # real time, like a phone would send it
    await session.send_realtime_input(audio_stream_end=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
