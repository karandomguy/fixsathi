"""Per-turn latency, exactly as contracts/latency.md defines it (card C). Owner: Karan.

start = end of the technician's speech: the EARLIER of Gemini's voice-activity end signal
        ("gemini_vad") and the last mic frame louder than the session's noise floor ("energy").
end   = the first reply audio chunk from Gemini reaching the backend.
A turn the technician did not start by speaking (a reply to a system note) is not counted.
"""
from __future__ import annotations

import math
import time
from typing import Callable

import numpy as np

FLOOR_FRAMES = 50          # first 2 s of 40 ms frames set the noise floor
FLOOR_FACTOR = 3.0         # speech = louder than 3x the floor ...
MIN_SPEECH_RMS = 300.0     # ... and never quieter than this (int16 RMS)


def rms(pcm: bytes) -> float:
    a = np.frombuffer(pcm[: len(pcm) - len(pcm) % 2], dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(a * a))) if a.size else 0.0


def percentile(values: list[float], p: float) -> int | None:
    """Linear-interpolated percentile (p in 0..100), rounded to whole ms."""
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return round(v[lo] + (v[hi] - v[lo]) * (k - lo))


class TurnTimer:
    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self.clock = clock
        self.floor_samples: list[float] = []
        self.floor: float | None = None
        self.last_voiced: float | None = None    # energy fallback: time of the last loud frame
        self.vad_end: float | None = None        # Gemini's end-of-speech signal
        self.last_recorded: float = -math.inf    # first-audio time of the last counted turn
        self.tools: list[dict] = []

    # ---------------------------------------------------------------- inputs
    def feed_mic(self, pcm: bytes) -> None:
        level = rms(pcm)
        if self.floor is None:
            self.floor_samples.append(level)
            if len(self.floor_samples) >= FLOOR_FRAMES:
                self.floor = float(np.percentile(self.floor_samples, 10))
        threshold = max((self.floor or 0.0) * FLOOR_FACTOR, MIN_SPEECH_RMS)
        if level >= threshold:
            self.last_voiced = self.clock()

    def on_vad_end(self) -> None:
        self.vad_end = self.clock()

    def new_turn(self) -> None:
        self.tools = []

    def add_tool(self, name: str, ms: float) -> None:
        self.tools.append({"name": name, "ms": round(ms)})

    # ---------------------------------------------------------------- the measurement
    def first_audio(self) -> dict | None:
        """Call on the first reply audio of a turn. Returns the row to store, or None if not counted."""
        now = self.clock()
        # The earlier signal wins: Gemini can send its end-of-speech signal late (seen on a
        # barge-in turn, 14 ms "latency"), and a late start would make us look faster than we are.
        found = [(t, s) for t, s in ((self.vad_end, "gemini_vad"), (self.last_voiced, "energy"))
                 if t is not None and t > self.last_recorded]
        if not found:
            return None                      # no technician speech since the last counted turn
        start, source = min(found)
        self.last_recorded = now
        return {"first_audio_ms": max(0, round((now - start) * 1000)), "start_source": source,
                "had_tool_call": bool(self.tools), "tools": list(self.tools)}


def summary(rows: list[dict]) -> dict:
    """p50/p95 overall and split by had_tool_call, for GET /metrics/latency."""
    def stats(rs: list[dict]) -> dict:
        ms = [r["first_audio_ms"] for r in rs]
        return {"turns": len(ms), "p50_ms": percentile(ms, 50), "p95_ms": percentile(ms, 95)}
    return {"all": stats(rows),
            "with_tool_call": stats([r for r in rows if r["had_tool_call"]]),
            "without_tool_call": stats([r for r in rows if not r["had_tool_call"]]),
            "start_source": {s: sum(1 for r in rows if r["start_source"] == s) for s in ("gemini_vad", "energy")},
            "definition": "end of technician speech -> first reply audio at the backend; "
                          "excludes phone<->backend network (see contracts/latency.md)"}
