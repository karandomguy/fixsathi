"""Card A1 tests: the bridge against a scripted fake Gemini (no network, no database)."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from backend.agent.store import MemoryStore
from backend.main import app

JOB = {"job_id": "4821", "technician": "Ravi", "customer_area": "HSR Layout",
       "appliance": "1.5 ton split AC (fixed speed)", "model": "", "unit_type": "fixed_speed",
       "refrigerant": "R32", "brand": "Brand X", "complaint": "Outdoor fan not running",
       "error_code": "", "status": "open"}
WAIT_AUDIO = "wait_audio"


def heard(text): return types.LiveServerMessage(server_content=types.LiveServerContent(
    input_transcription=types.Transcription(text=text)))
def said(text): return types.LiveServerMessage(server_content=types.LiveServerContent(
    output_transcription=types.Transcription(text=text)))
def audio(b=b"\x01\x00" * 240): return types.LiveServerMessage(server_content=types.LiveServerContent(
    model_turn=types.Content(parts=[types.Part(inline_data=types.Blob(data=b, mime_type="audio/pcm;rate=24000"))])))
def done(): return types.LiveServerMessage(server_content=types.LiveServerContent(turn_complete=True))
def interrupted(): return types.LiveServerMessage(server_content=types.LiveServerContent(interrupted=True))
def handle(h): return types.LiveServerMessage(session_resumption_update=types.LiveServerSessionResumptionUpdate(
    new_handle=h, resumable=True))
def go_away(): return types.LiveServerMessage(go_away=types.LiveServerGoAway(time_left="1s"))
def tool(name, **args): return types.LiveServerMessage(tool_call=types.LiveServerToolCall(
    function_calls=[types.FunctionCall(id="c1", name=name, args=args)]))


class FakeSession:
    def __init__(self, script):
        self.script = list(script)
        self.audio_in: list[bytes] = []
        self.tool_responses: list = []
        self.told: list[str] = []          # system notes the backend sent as text turns
        self.got_audio = asyncio.Event()

    async def send_realtime_input(self, audio=None, **_):
        if audio is not None:
            self.audio_in.append(audio.data)
            self.got_audio.set()

    async def send_client_content(self, turns, turn_complete=True):
        self.told.append(turns.parts[0].text)

    async def send_tool_response(self, function_responses):
        self.tool_responses.extend(function_responses)

    async def receive(self):
        """Like the SDK: yields until turn_complete, then the caller calls receive() again."""
        while self.script:
            item = self.script.pop(0)
            if item == WAIT_AUDIO:
                await self.got_audio.wait()
                continue
            yield item
            if item.server_content and item.server_content.turn_complete:
                return
        await asyncio.Event().wait()   # stay open, like a quiet live session


class FakeConnector:
    def __init__(self, *scripts):
        self.scripts = list(scripts)
        self.handles: list[str | None] = []
        self.sessions: list[FakeSession] = []

    connect_delay = 0.0

    @asynccontextmanager
    async def connect(self, resume_handle, job, lang="hi-IN"):
        await asyncio.sleep(self.connect_delay)
        self.handles.append(resume_handle)
        self.langs = getattr(self, "langs", []) + [lang]
        s = FakeSession(self.scripts.pop(0) if self.scripts else [])
        self.sessions.append(s)
        yield s


def run(connector, store=None, start=None, actions=(), tools=None, timeout_s=None):
    """Connect, send session_start, run `actions` (test steps), return the events seen."""
    app.state.actions, app.state.confirm_timeout_s = tools, timeout_s
    app.state.connector = connector
    app.state.store = store or MemoryStore({"4821": JOB})
    events: list = []
    with TestClient(app).websocket_connect("/ws/session") as ws:
        ws.send_text(json.dumps(start or {"type": "session_start", "job_id": "4821", "language_hint": "hi-IN"}))
        for act in actions:
            act(ws, events)
    return events


def recv_until(pred, limit=40):
    def act(ws, events):
        for _ in range(limit):
            m = ws.receive()
            ev = json.loads(m["text"]) if m.get("text") else {"type": "audio", "bytes": len(m["bytes"])}
            events.append(ev)
            if pred(ev):
                return
        raise AssertionError(f"condition never met; got {[e['type'] for e in events]}")
    return act


def send_audio(ws, events):
    ws.send_bytes(b"\x00\x00" * 640)


def end(ws, events):
    ws.send_text(json.dumps({"type": "control", "action": "end"}))


def types_of(events): return [e["type"] for e in events]


def test_round_trip_hinglish():
    fake = FakeConnector([handle("h1"), WAIT_AUDIO, heard("outdoor fan "), heard("nahi chal raha"),
                          said("Pehle capacitor "), audio(), said("check karo."), done()])
    ev = run(fake, actions=[send_audio, recv_until(lambda e: e.get("speaker") == "agent" and e.get("final")),
                            recv_until(lambda e: e.get("state") == "listening"), end])
    ready = [e for e in ev if e["type"] == "session_ready"]
    assert ready[0]["resume_handle"] is None and ready[-1]["resume_handle"] == "h1"
    assert ready[0]["job"]["refrigerant"] == "R32" and ready[0]["job"]["mock"] is True
    assert fake.sessions[0].audio_in, "mic audio must reach Gemini"
    finals = {e["speaker"]: e["text"] for e in ev if e["type"] == "transcript" and e["final"]}
    assert finals == {"technician": "outdoor fan nahi chal raha", "agent": "Pehle capacitor check karo."}
    assert "audio" in types_of(ev)
    assert {e["turn_id"] for e in ev if e["type"] == "transcript"} == {1}
    states = [e["state"] for e in ev if e["type"] == "status"]
    assert states[:3] == ["listening", "speaking", "listening"]


def test_interruption_sends_interrupted():
    fake = FakeConnector([WAIT_AUDIO, heard("fan"), audio(), interrupted(), heard("ruko, outdoor unit pe hoon"),
                          audio(), done()])
    ev = run(fake, actions=[send_audio, recv_until(lambda e: e["type"] == "transcript" and e.get("turn_id") == 2
                                                      and e.get("final")), end])
    i = types_of(ev).index("interrupted")
    assert ev[i]["turn_id"] == 1
    assert any(e["type"] == "transcript" and e["turn_id"] == 2 and "ruko" in e["text"] for e in ev)


def test_go_away_reconnects_with_latest_handle():
    fake = FakeConnector([handle("h1"), handle("h2"), go_away()], [handle("h3")])
    ev = run(fake, actions=[recv_until(lambda e: e["type"] == "session_ready" and e["resume_handle"] == "h3"), end])
    assert fake.handles == [None, "h2"]
    assert "reconnecting" in [e.get("state") for e in ev]
    assert ev[-1]["resumed"] is True


def test_phone_reconnect_resumes_same_session():
    store = MemoryStore({"4821": JOB})
    asyncio.run(store.create_session("s_old", "4821"))
    asyncio.run(store.save_handle("s_old", "h9"))
    fake = FakeConnector([])
    ev = run(fake, store, start={"type": "session_start", "job_id": "4821", "resume_handle": "h9"},
             actions=[recv_until(lambda e: e["type"] == "session_ready"), end])
    assert fake.handles == ["h9"]
    assert ev[0] == {**ev[0], "session_id": "s_old", "resumed": True, "resume_handle": "h9"}


def test_unknown_job_is_an_error():
    ev = run(FakeConnector([]), start={"type": "session_start", "job_id": "9999"},
             actions=[recv_until(lambda e: e["type"] == "error")])
    assert ev[-1]["code"] == "job_not_found"


def test_read_tool_answered_with_stub():
    fake = FakeConnector([WAIT_AUDIO, tool("search_knowledge", query="outdoor fan not running"), done(), audio(), done()])
    run(fake, actions=[send_audio, recv_until(lambda e: e["type"] == "status" and e["state"] == "thinking"),
                       recv_until(lambda e: e["type"] == "status" and e["state"] == "listening"), end])
    assert fake.sessions[0].tool_responses and fake.sessions[0].tool_responses[0].name == "search_knowledge"


def test_pause_stops_forwarding_audio():
    fake = FakeConnector([])
    def pause(ws, events): ws.send_text(json.dumps({"type": "control", "action": "pause"}))
    run(fake, actions=[recv_until(lambda e: e.get("state") == "listening"), pause,
                       recv_until(lambda e: e.get("state") == "paused"), send_audio, end])
    assert fake.sessions[0].audio_in == []


def test_answer_after_tool_call_stays_in_same_turn():
    """Gemini ends a turn on the tool call, then speaks the answer in the next one."""
    fake = FakeConnector([WAIT_AUDIO, heard("fan nahi chal raha"), tool("search_knowledge", query="fan"), done(),
                          said("Capacitor check karo."), audio(), done()])
    ev = run(fake, actions=[send_audio, recv_until(lambda e: e.get("speaker") == "agent" and e.get("final")),
                            recv_until(lambda e: e.get("state") == "listening"), end])
    finals = [e for e in ev if e["type"] == "transcript" and e["final"]]
    assert [(e["speaker"], e["turn_id"]) for e in finals] == [("technician", 1), ("agent", 1)]
    states = [e["state"] for e in ev if e["type"] == "status"]
    assert states[:4] == ["listening", "thinking", "speaking", "listening"]


def test_audio_spoken_while_connecting_is_not_lost():
    fake = FakeConnector([])
    fake.connect_delay = 0.3
    app.state.actions, app.state.confirm_timeout_s = None, None
    app.state.connector, app.state.store = fake, MemoryStore({"4821": JOB})
    with TestClient(app).websocket_connect("/ws/session") as ws:
        ws.send_text(json.dumps({"type": "session_start", "job_id": "4821", "language_hint": "en-IN"}))
        for _ in range(3):
            ws.send_bytes(b"\x01\x00" * 640)        # spoken before Gemini is connected
        assert json.loads(ws.receive_text())["type"] == "session_ready"
        ws.receive_text()                            # status
        end(ws, [])
    assert len(fake.sessions[0].audio_in) == 3 and fake.langs == ["en-IN"]


def test_final_lines_are_saved_as_the_jobs_chat_history():
    store = MemoryStore({"4821": JOB})
    fake = FakeConnector([WAIT_AUDIO, heard("outdoor fan nahi chal raha"), said("Pehle capacitor check karo."),
                          audio(), done()])
    run(fake, store=store, actions=[send_audio, recv_until(lambda e: e.get("speaker") == "agent" and e.get("final")),
                                    recv_until(lambda e: e.get("state") == "listening"), end])
    assert [(m["job_id"], m["speaker"], m["text"]) for m in store.messages] == [
        ("4821", "technician", "outdoor fan nahi chal raha"), ("4821", "agent", "Pehle capacitor check karo.")]


def test_language_switch_tells_gemini_once():
    fake = FakeConnector([])
    def switch(lang):
        def act(ws, events):
            ws.send_text(json.dumps({"type": "control", "action": "language", "lang": lang}))
        return act
    run(fake, actions=[recv_until(lambda e: e.get("state") == "listening"),
                       switch("en-IN"), switch("en-IN"), switch("xx"), switch("hi-IN"), send_audio, end])
    told = fake.sessions[0].told
    assert len(told) == 2
    assert "switched his app to English" in told[0] and "switched his app to Hindi" in told[1]
    assert fake.langs == ["hi-IN"]


def test_senior_accept_is_announced_once(monkeypatch):
    from backend.agent import bridge as b
    monkeypatch.setattr(b, "SENIOR_POLL_S", 0.05)
    store = MemoryStore({"4821": JOB})
    store.accepted["4821"] = {"E-300"}              # accepted before this session: not announced
    fake = FakeConnector([])
    def accept(ws, events):
        store.accepted["4821"] = {"E-300", "E-311"}
    def wait(ws, events):
        import time
        time.sleep(0.4)
    run(fake, store=store, actions=[recv_until(lambda e: e.get("state") == "listening"), wait, accept, wait, wait, end])
    told = fake.sessions[0].told
    assert len(told) == 1 and "E-311" in told[0] and "senior engineer has just accepted" in told[0]
