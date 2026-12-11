"""Phone <-> Gemini Live bridge for one WebSocket (card A1). Owner: Karan.

The phone sends 16 kHz PCM frames and JSON events; we forward audio to Gemini and send
back 24 kHz audio plus the A1 events: session_ready, status, transcript, interrupted, error.
Tool calls go to `tool_handler` (A2 replaces the default).
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any, Awaitable, Callable

from fastapi import WebSocket, WebSocketDisconnect
from google.genai import types

from contracts import tools as T
from contracts.ws_events import MIC_SAMPLE_RATE_HZ
from backend.agent.live import Connector
from backend.agent.store import Store

log = logging.getLogger("fixsathi.agent")

START_TIMEOUT_S = 10
MAX_RECONNECTS = 3
MIC_MIME = f"audio/pcm;rate={MIC_SAMPLE_RATE_HZ}"

ToolHandler = Callable[["Bridge", types.FunctionCall], Awaitable[dict]]


async def default_tool_handler(bridge: "Bridge", fc: types.FunctionCall) -> dict:
    """A1 placeholder: read tools use the contract stubs; A2 brings gates and real tools."""
    if fc.name in T.READ_TOOLS:
        return {"result": T.STUBS[fc.name](**dict(fc.args or {}))}
    return {"error": f"{fc.name} is not wired yet"}


class Bridge:
    def __init__(self, ws: WebSocket, connector: Connector, store: Store,
                 tool_handler: ToolHandler = default_tool_handler) -> None:
        self.ws, self.connector, self.store, self.tool_handler = ws, connector, store, tool_handler
        self.session_id = ""
        self.job: dict = {}
        self.handle: str | None = None
        self.resumed = False
        self.gemini: Any = None          # current Gemini session, None while reconnecting
        self.paused = False
        self.ended = False
        self.state = ""
        self.turn_id = 0
        self.in_turn = False              # technician turn opened, agent reply not complete
        self.awaiting_answer = False      # tool result sent; Gemini speaks in a following turn
        self.heard: list[str] = []
        self.said: list[str] = []

    # ------------------------------------------------------------------ sending to the phone
    async def send(self, event: dict) -> None:
        try:
            await self.ws.send_text(json.dumps(event, ensure_ascii=False))
        except Exception:  # phone already gone
            self.ended = True

    async def set_status(self, state: str) -> None:
        if state != self.state:
            self.state = state
            await self.send({"type": "status", "state": state})

    async def send_ready(self) -> None:
        await self.send({"type": "session_ready", "session_id": self.session_id, "resume_handle": self.handle,
                         "resumed": self.resumed, "job": self.job})

    # ------------------------------------------------------------------ lifecycle
    async def run(self) -> None:
        await self.ws.accept()
        if not await self.start():
            await self.ws.close()
            return
        uplink = asyncio.create_task(self.uplink())
        failures = 0
        while not self.ended:
            try:
                async with self.connector.connect(self.handle, self.job) as gs:
                    self.gemini, failures = gs, 0
                    await self.send_ready()
                    await self.set_status("paused" if self.paused else "listening")
                    downlink = asyncio.create_task(self.downlink(gs))
                    done, _ = await asyncio.wait({uplink, downlink}, return_when=asyncio.FIRST_COMPLETED)
                    self.gemini = None
                    if uplink in done:
                        downlink.cancel()
                        break
                    downlink.result()       # go_away returns normally; errors raise
            except Exception as e:  # noqa: BLE001  Gemini dropped or refused
                self.gemini = None
                failures += 1
                log.warning("gemini connection failed (%s): %s", failures, e)
                if failures > MAX_RECONNECTS:
                    await self.send({"type": "error", "code": "gemini_unavailable",
                                     "message": "Voice service not reachable"})
                    break
                await self.send({"type": "error", "code": "gemini_reconnecting",
                                 "message": "Voice service dropped, reconnecting"})
                await asyncio.sleep(2 ** (failures - 1))
            if not self.ended:
                self.resumed = True
                self.state = "reconnecting"
                await self.send({"type": "status", "state": "reconnecting"})
        uplink.cancel()
        await self.set_status("ended")
        try:
            await self.ws.close()
        except Exception:
            pass

    async def start(self) -> bool:
        """Wait for session_start; create or resume the session row."""
        try:
            raw = await asyncio.wait_for(self.ws.receive_text(), START_TIMEOUT_S)
            msg = json.loads(raw)
        except (asyncio.TimeoutError, json.JSONDecodeError, WebSocketDisconnect, KeyError):
            await self.send({"type": "error", "code": "bad_start", "message": "Send session_start first"})
            return False
        if msg.get("type") != "session_start" or not msg.get("job_id"):
            await self.send({"type": "error", "code": "bad_start", "message": "Send session_start with job_id"})
            return False
        handle = msg.get("resume_handle")
        found = await self.store.find_by_handle(handle) if handle else None
        job_id = found["job_id"] if found else str(msg["job_id"])
        job = await self.store.get_job(job_id)
        if job is None:
            await self.send({"type": "error", "code": "job_not_found", "message": f"No job card {job_id}"})
            return False
        self.job = job
        if found:
            self.session_id, self.handle, self.resumed = found["session_id"], handle, True
        else:
            self.session_id = "s_" + uuid.uuid4().hex[:10]
            await self.store.create_session(self.session_id, job_id)
        return True

    # ------------------------------------------------------------------ phone -> Gemini
    async def uplink(self) -> None:
        while True:
            try:
                frame = await self.ws.receive()
            except (WebSocketDisconnect, RuntimeError):
                return
            if frame.get("type") == "websocket.disconnect":
                return
            if frame.get("bytes") is not None:
                if self.gemini is not None and not self.paused:
                    try:
                        await self.gemini.send_realtime_input(
                            audio=types.Blob(data=frame["bytes"], mime_type=MIC_MIME))
                    except Exception as e:  # noqa: BLE001  downlink notices the drop
                        log.info("audio send failed: %s", e)
            elif frame.get("text"):
                if await self.on_control(frame["text"]):
                    return

    async def on_control(self, text: str) -> bool:
        """Handle a JSON event from the phone. Returns True when the session should end."""
        try:
            msg = json.loads(text)
        except json.JSONDecodeError:
            return False
        if msg.get("type") != "control":
            return False            # unknown types are ignored, per the contract
        action = msg.get("action")
        if action == "pause":
            self.paused = True
            await self.set_status("paused")
        elif action == "resume":
            self.paused = False
            await self.set_status("listening")
        elif action == "end":
            self.ended = True
            return True
        return False

    # ------------------------------------------------------------------ Gemini -> phone
    async def downlink(self, gs: Any) -> None:
        """Runs until Gemini sends go_away (returns) or the connection breaks (raises)."""
        while not self.ended:
            async for msg in gs.receive():
                if await self.on_message(gs, msg):
                    return

    async def open_turn(self) -> None:
        if not self.in_turn:
            self.in_turn = True
            self.turn_id = await self.store.next_turn(self.session_id)
            self.heard, self.said = [], []

    async def on_message(self, gs: Any, msg: types.LiveServerMessage) -> bool:
        """Returns True when Gemini asks us to reconnect (go_away)."""
        if msg.session_resumption_update and msg.session_resumption_update.new_handle \
                and msg.session_resumption_update.resumable is not False:
            self.handle = msg.session_resumption_update.new_handle
            await self.store.save_handle(self.session_id, self.handle)
            await self.send_ready()
        if msg.go_away is not None:
            log.info("gemini go_away, reconnecting with handle")
            return True
        if msg.tool_call:
            await self.open_turn()
            await self.set_status("thinking")
            responses = []
            for fc in msg.tool_call.function_calls or []:
                result = await self.tool_handler(self, fc)
                responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=result))
            await gs.send_tool_response(function_responses=responses)
            self.awaiting_answer = True
        if msg.data:
            self.awaiting_answer = False
            await self.open_turn()
            await self.set_status("speaking")
            await self.ws.send_bytes(msg.data)
        sc = msg.server_content
        if sc is None:
            return False
        if sc.input_transcription and sc.input_transcription.text:
            await self.open_turn()
            self.heard.append(sc.input_transcription.text)
            await self.send_transcript("technician", self.heard, final=False)
        if sc.output_transcription and sc.output_transcription.text:
            await self.open_turn()
            self.said.append(sc.output_transcription.text)
            await self.send_transcript("agent", self.said, final=False)
        if sc.interrupted:
            self.awaiting_answer = False
            await self.send({"type": "interrupted", "turn_id": self.turn_id})
            await self.close_turn()
        if sc.turn_complete and not self.awaiting_answer:
            await self.close_turn()   # a turn that ends on a tool call stays open for the answer
        return False

    async def send_transcript(self, speaker: str, parts: list[str], final: bool) -> None:
        text = "".join(parts).strip()
        if text:
            await self.send({"type": "transcript", "turn_id": self.turn_id, "speaker": speaker,
                             "text": text, "final": final})

    async def close_turn(self) -> None:
        if self.in_turn:
            await self.send_transcript("technician", self.heard, final=True)
            await self.send_transcript("agent", self.said, final=True)
            self.in_turn = False
        await self.set_status("paused" if self.paused else "listening")
