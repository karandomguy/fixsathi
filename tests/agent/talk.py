"""Card A1 done-check: talk to the running backend like a phone would.

Usage (backend running on :8080, job 4821 in the database):
    python tests/agent/talk.py question.wav
    python tests/agent/talk.py question.wav --interrupt second.wav --after 1.5
    python tests/agent/talk.py question.wav --resume <handle printed by an earlier run>

WAV files: 16 kHz, mono, 16-bit. It prints every event and saves the agent's voice to
talk_reply.wav (24 kHz). Make a WAV on a Mac:  say -o q.aiff "..."; ffmpeg -i q.aiff -ar 16000 -ac 1 q.wav
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import wave
from pathlib import Path

import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from contracts.ws_events import AGENT_SAMPLE_RATE_HZ, MIC_CHUNK_BYTES, MIC_SAMPLE_RATE_HZ  # noqa: E402

SILENCE = b"\x00\x00" * (MIC_CHUNK_BYTES // 2)


def read_pcm(path: str) -> bytes:
    with wave.open(path, "rb") as w:
        if w.getframerate() != MIC_SAMPLE_RATE_HZ or w.getnchannels() != 1 or w.getsampwidth() != 2:
            sys.exit(f"{path}: must be 16 kHz, mono, 16-bit")
        return w.readframes(w.getnframes())


async def stream(ws, pcm: bytes) -> None:
    for i in range(0, len(pcm), MIC_CHUNK_BYTES):
        await ws.send(pcm[i:i + MIC_CHUNK_BYTES])
        await asyncio.sleep(0.04)


async def main(a: argparse.Namespace) -> None:
    audio = bytearray()
    t0 = time.perf_counter()
    async with websockets.connect(a.url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "session_start", "job_id": a.job, "language_hint": a.lang,
                                  "resume_handle": a.resume}))

        async def mic() -> None:
            await stream(ws, read_pcm(a.wav))
            if a.interrupt:
                await asyncio.sleep(a.after)          # let the agent start talking
                await stream(ws, read_pcm(a.interrupt))
            for _ in range(int(a.listen / 0.04)):     # room noise floor: keep the mic open
                await ws.send(SILENCE)
                await asyncio.sleep(0.04)
            await ws.send(json.dumps({"type": "control", "action": "end"}))

        sender = asyncio.create_task(mic())
        try:
            async for m in ws:
                t = f"{time.perf_counter() - t0:6.2f}s"
                if isinstance(m, bytes):
                    audio.extend(m)
                    continue
                ev = json.loads(m)
                if ev["type"] == "transcript" and not ev["final"]:
                    continue
                print(t, json.dumps(ev, ensure_ascii=False))
        except websockets.ConnectionClosed:
            pass
        sender.cancel()

    with wave.open("talk_reply.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(AGENT_SAMPLE_RATE_HZ)
        w.writeframes(bytes(audio))
    print(f"saved {len(audio) / (2 * AGENT_SAMPLE_RATE_HZ):.1f} s of agent audio to talk_reply.wav")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("wav")
    p.add_argument("--url", default="ws://localhost:8080/ws/session")
    p.add_argument("--job", default="4821")
    p.add_argument("--lang", default="hi-IN")
    p.add_argument("--resume", default=None, help="resume_handle from an earlier session_ready")
    p.add_argument("--interrupt", default=None, help="second WAV, sent while the agent is talking")
    p.add_argument("--after", type=float, default=1.5, help="seconds to wait before the interruption")
    p.add_argument("--listen", type=float, default=12, help="seconds to keep listening after speaking")
    asyncio.run(main(p.parse_args()))
