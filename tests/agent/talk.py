"""Card A1 done-check: talk to the running backend like a phone would.

Usage (backend running on :8080, job 4821 in the database):
    python tests/agent/talk.py question.wav
    python tests/agent/talk.py question.wav --interrupt second.wav --after 1.5
    python tests/agent/talk.py question.wav --next answer1.wav --next answer2.wav
    python tests/agent/talk.py question.wav --save-handle h.txt   (then --resume "$(cat h.txt)")

--interrupt is sent --after seconds after the agent's voice starts (to test barge-in).
--next files are spoken one by one, each after the agent finishes a turn (to answer it).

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
    agent_started = asyncio.Event()       # first agent audio of the session
    turn_done = asyncio.Event()           # agent went back to listening after speaking
    handle = a.resume
    async with websockets.connect(a.url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "session_start", "job_id": a.job, "language_hint": a.lang,
                                  "resume_handle": a.resume}))

        async def silence(seconds: float) -> None:
            for _ in range(int(seconds / 0.04)):      # an open mic sends room noise, not nothing
                await ws.send(SILENCE)
                await asyncio.sleep(0.04)

        async def wait_with_silence(ev: asyncio.Event, limit: float) -> None:
            end = time.perf_counter() + limit
            while not ev.is_set() and time.perf_counter() < end:
                await silence(0.2)

        async def mic() -> None:
            turn_done.clear()                     # wait for the agent turn that answers what we say next
            await stream(ws, read_pcm(a.wav))
            if a.interrupt:
                await wait_with_silence(agent_started, 30)
                await silence(a.after)
                print(f"{time.perf_counter() - t0:6.2f}s >> interrupting with {a.interrupt}")
                turn_done.clear()
                await stream(ws, read_pcm(a.interrupt))
            for nxt in a.next or []:
                await wait_with_silence(turn_done, 40)
                turn_done.clear()
                await silence(1.0)
                print(f"{time.perf_counter() - t0:6.2f}s >> speaking {nxt}")
                await stream(ws, read_pcm(nxt))
            await silence(a.listen)
            await ws.send(json.dumps({"type": "control", "action": "end"}))

        sender = asyncio.create_task(mic())
        spoke = False
        try:
            async for m in ws:
                t = f"{time.perf_counter() - t0:6.2f}s"
                if isinstance(m, bytes):
                    audio.extend(m)
                    agent_started.set()
                    spoke = True
                    continue
                ev = json.loads(m)
                if ev["type"] == "session_ready" and ev.get("resume_handle"):
                    handle = ev["resume_handle"]
                if ev["type"] == "status" and ev["state"] == "listening" and spoke:
                    spoke = False
                    turn_done.set()
                if ev["type"] == "transcript" and not ev["final"]:
                    continue
                if ev["type"] == "session_ready" and audio:
                    continue                      # handle refreshes: noise in the log
                print(t, json.dumps(ev, ensure_ascii=False))
        except websockets.ConnectionClosed:
            pass
        sender.cancel()

    with wave.open("talk_reply.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(AGENT_SAMPLE_RATE_HZ)
        w.writeframes(bytes(audio))
    if a.save_handle and handle:
        Path(a.save_handle).write_text(handle)
        print(f"latest resume handle saved to {a.save_handle}")
    print(f"saved {len(audio) / (2 * AGENT_SAMPLE_RATE_HZ):.1f} s of agent audio to talk_reply.wav")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("wav")
    p.add_argument("--url", default="ws://localhost:8080/ws/session")
    p.add_argument("--job", default="4821")
    p.add_argument("--lang", default="hi-IN")
    p.add_argument("--resume", default=None, help="resume_handle from an earlier session_ready")
    p.add_argument("--interrupt", default=None, help="second WAV, sent while the agent is talking")
    p.add_argument("--after", type=float, default=1.5, help="seconds of agent voice before the interruption")
    p.add_argument("--next", action="append", help="WAV spoken after the agent finishes a turn (repeatable)")
    p.add_argument("--save-handle", default=None, help="file to write the latest resume handle to")
    p.add_argument("--listen", type=float, default=12, help="seconds to keep listening after speaking")
    asyncio.run(main(p.parse_args()))
