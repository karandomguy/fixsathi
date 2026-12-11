"""Card C: latency as contracts/latency.md defines it."""
from __future__ import annotations

import json

import numpy as np
from fastapi.testclient import TestClient
from google.genai import types

from backend.agent.store import MemoryStore
from backend.main import app
from backend.metrics.latency import TurnTimer, percentile, rms, summary
from tests.agent.test_bridge import (JOB, WAIT_AUDIO, FakeConnector, audio, done, end, heard, recv_until, run,
                                     said, tool)

QUIET = (np.random.default_rng(0).normal(0, 40, 640)).astype(np.int16).tobytes()   # street hum
LOUD = (np.sin(np.arange(640) / 3) * 6000).astype(np.int16).tobytes()               # speech


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


def test_percentile():
    assert percentile([], 50) is None
    assert percentile([100], 95) == 100
    assert percentile([100, 200, 300, 400], 50) == 250
    assert percentile(list(range(1, 101)), 95) == 95


def test_rms():
    assert rms(QUIET) < 100 < 1000 < rms(LOUD)


def test_earlier_signal_wins_energy_case():
    """Speech ended at 1.0 s; Gemini's signal came late at 2.0 s: the start is 1.0 s (honest, slower)."""
    c = Clock(); t = TurnTimer(c)
    c.t = 1.0; t.feed_mic(LOUD)
    c.t = 2.0; t.on_vad_end()
    c.t = 2.8; t.add_tool("search_knowledge", 210)
    c.t = 3.1
    row = t.first_audio()
    assert row == {"first_audio_ms": 2100, "start_source": "energy", "had_tool_call": True,
                   "tools": [{"name": "search_knowledge", "ms": 210}]}


def test_earlier_signal_wins_gemini_case():
    """Loud street noise after speech pushes the energy end later: Gemini's signal is used."""
    c = Clock(); t = TurnTimer(c)
    c.t = 1.0; t.on_vad_end()
    c.t = 1.6; t.feed_mic(LOUD)            # a horn after he stopped talking
    c.t = 2.2
    row = t.first_audio()
    assert row["start_source"] == "gemini_vad" and row["first_audio_ms"] == 1200


def test_late_gemini_signal_cannot_flatter():
    """The real 14 ms case: speech ended at 13.2 s, Gemini signalled at 14.84 s, audio at 14.85 s."""
    c = Clock(); t = TurnTimer(c)
    c.t = 13.2; t.feed_mic(LOUD)
    c.t = 14.84; t.on_vad_end()
    c.t = 14.85
    assert t.first_audio()["first_audio_ms"] == 1650


def test_energy_fallback_ignores_street_noise():
    c = Clock(); t = TurnTimer(c)
    for i in range(50):                  # 2 s of noise sets the floor
        c.t = i * 0.04; t.feed_mic(QUIET)
    c.t = 3.0; t.feed_mic(LOUD)           # speech ...
    c.t = 3.5; t.feed_mic(LOUD)           # ... ends here
    for i in range(10):                   # noise after speech must not move the start later
        c.t = 3.54 + i * 0.04; t.feed_mic(QUIET)
    c.t = 4.3
    row = t.first_audio()
    assert row["start_source"] == "energy" and row["first_audio_ms"] == 800 and not row["had_tool_call"]


def test_reply_without_new_speech_is_not_counted():
    c = Clock(); t = TurnTimer(c)
    c.t = 1.0; t.on_vad_end()
    c.t = 1.5; assert t.first_audio() is not None
    c.t = 4.0; assert t.first_audio() is None      # e.g. the agent answering a [system] note


def test_summary_splits_by_tool_use():
    rows = [{"first_audio_ms": ms, "had_tool_call": tc, "start_source": "gemini_vad", "tools": []}
            for ms, tc in [(800, False), (900, False), (1500, True), (1700, True)]]
    s = summary(rows)
    assert s["all"] == {"turns": 4, "p50_ms": 1200, "p95_ms": 1670}
    assert s["with_tool_call"]["p50_ms"] == 1600 and s["without_tool_call"]["p50_ms"] == 850
    assert s["start_source"] == {"gemini_vad": 4, "energy": 0}


# ------------------------------------------------------------------ through the bridge
def vad_end():
    return types.LiveServerMessage(voice_activity=types.VoiceActivity(
        voice_activity_type=types.VoiceActivityType.ACTIVITY_END))


def test_bridge_sends_latency_and_stores_the_turn():
    store = MemoryStore({"4821": JOB})
    fake = FakeConnector([WAIT_AUDIO, heard("fan nahi chal raha"), vad_end(),
                          tool("search_knowledge", query="outdoor fan"), done(), said("Capacitor"), audio(), done()])

    def speak(ws, events):
        ws.send_bytes(LOUD)
    ev = run(fake, store, actions=[speak, recv_until(lambda e: e["type"] == "latency"), end])
    lat = [e for e in ev if e["type"] == "latency"][0]
    assert lat["start_source"] in ("gemini_vad", "energy") and lat["had_tool_call"] is True
    assert lat["tools"][0]["name"] == "search_knowledge" and lat["p50_ms"] == lat["first_audio_ms"]
    [row] = store.turns
    assert row["first_audio_ms"] == lat["first_audio_ms"] and row["turn_id"] == lat["turn_id"] == 1

    with TestClient(app) as c:
        app.state.store = store
        m = c.get("/metrics/latency").json()
    assert m["all"]["turns"] == 1 and m["with_tool_call"]["turns"] == 1 and sum(m["start_source"].values()) == 1


def test_speech_while_connecting_counts_for_latency():
    """Hands-on run: turn 1 showed 25 ms because speech held during connect never reached the timer."""
    import asyncio
    from tests.agent.test_bridge import FakeConnector, end
    fake = FakeConnector([WAIT_AUDIO, heard("fan nahi chal raha"), vad_end(), said("Theek"), audio(), done()])
    fake.connect_delay = 0.3
    store = MemoryStore({"4821": JOB})
    app.state.actions, app.state.confirm_timeout_s = None, None
    app.state.connector, app.state.store = fake, store
    with TestClient(app).websocket_connect("/ws/session") as ws:
        ws.send_text(json.dumps({"type": "session_start", "job_id": "4821"}))
        ws.send_bytes(LOUD)                      # spoken before Gemini is connected
        for _ in range(20):
            ev = json.loads(ws.receive_text())
            if ev["type"] == "latency":
                break
        end(ws, [])
    assert ev["type"] == "latency" and ev["start_source"] == "energy" and ev["first_audio_ms"] >= 250
