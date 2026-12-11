"""Phone <-> Gemini Live bridge for one WebSocket (card A1). Owner: Karan.

The phone sends 16 kHz PCM frames and JSON events; we forward audio to Gemini and send
back 24 kHz audio plus the A1 events: session_ready, status, transcript, interrupted, error.
Tool calls, the read-back gate and the safety rule live in backend/agent/tools.py (A2).
"""
from __future__ import annotations

import asyncio
import collections
import json
import logging
import time
import uuid
from typing import Any, Callable

from fastapi import WebSocket, WebSocketDisconnect
from google.genai import types

from contracts.ws_events import MIC_SAMPLE_RATE_HZ
from backend.agent.live import LANGUAGE_NOTES, Connector
from backend.agent.store import Store
from backend.agent.tools import AgentTools
from backend.metrics.latency import TurnTimer, percentile

log = logging.getLogger("fixsathi.agent")

START_TIMEOUT_S = 10
MAX_RECONNECTS = 3
MIC_MIME = f"audio/pcm;rate={MIC_SAMPLE_RATE_HZ}"
HOLD_CHUNKS = 250                 # mic audio kept while Gemini connects: 250 x 40 ms = 10 s
SETTLE_AFTER_SPEECH_S = 0.8       # after Gemini's end-of-speech signal, let the transcript catch up
SETTLE_AFTER_WORDS_S = 1.5        # no signal: words are final after this long with no new words
SENIOR_POLL_S = 3.0               # how often to check whether a senior accepted this job's escalation
SENIOR_NOTE = ("A senior engineer has just accepted the technician's escalation {ids} and is calling him "
               "now. Tell him this in one short sentence, then wait for him.")

class Bridge:
    def __init__(self, ws: WebSocket, connector: Connector, store: Store,
                 actions: dict[str, Callable] | None = None, confirm_timeout_s: float | None = None,
                 parts: dict[str, str] | None = None) -> None:
        self.ws, self.connector, self.store = ws, connector, store
        self.lang = "hi-IN"
        self.parts = parts or {}
        self.tools = AgentTools(self, actions, parts=self.parts,
                                **({} if confirm_timeout_s is None else {"confirm_timeout_s": confirm_timeout_s}))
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
        self.heard_done = False           # technician's part of this turn already finalised
        self.held: collections.deque[bytes] = collections.deque(maxlen=HOLD_CHUNKS)
        self.notes: list[str] = []        # system notes waiting for the agent to finish its turn
        self.timer = TurnTimer()          # latency, contracts/latency.md (card C)
        self.agent_started = False        # the agent has started answering this turn
        self.settle: asyncio.Task | None = None
        self.audio_in_turn = False        # first reply audio of this turn already measured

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

    async def tell_gemini(self, text: str) -> None:
        """A short system note to Gemini as a text turn (gate results, cancellations).

        While the agent is answering, the note waits for the end of its turn, so it does not
        cut the agent off mid-sentence.
        """
        if self.in_turn:
            self.notes.append(text)
            return
        await self.send_note(text)

    async def send_note(self, text: str) -> None:
        if self.gemini is None:
            return
        # Gemini once spoke a "[system] ..." label aloud; the wrapper says plainly what to do.
        note = (f"BACKEND NOTE, not from the technician. Do not read this note or its words aloud. "
                f"{text} Reply to the technician only in his language, in your own short words.")
        try:
            await self.gemini.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=note)]), turn_complete=True)
        except Exception as e:  # noqa: BLE001
            log.info("could not tell gemini: %s", e)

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
        watcher = asyncio.create_task(self.watch_senior())
        failures = 0
        while not self.ended:
            try:
                async with self.connector.connect(self.handle, {**self.job, "parts_catalogue": self.parts},
                                                  self.lang) as gs:
                    self.gemini, failures = gs, 0
                    await self.send_ready()
                    await self.flush_held(gs)
                    await self.tools.resume_pending()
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
        watcher.cancel()
        self.tools.stop_timer()
        if self.settle:
            self.settle.cancel()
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
        if msg.get("language_hint") in ("hi-IN", "en-IN"):
            self.lang = msg["language_hint"]
        if found:
            self.session_id, self.handle, self.resumed = found["session_id"], handle, True
        else:
            self.session_id = "s_" + uuid.uuid4().hex[:10]
            await self.store.create_session(self.session_id, job_id)
        return True

    async def watch_senior(self) -> None:
        """Say it out loud when the senior engineer accepts this job's escalation (from another tab
        or device). Accepts that happened before this session started are not announced again."""
        try:
            announced = await self.store.accepted_escalations(self.job["job_id"])
        except Exception as e:  # noqa: BLE001  no database (tests, stub mode): nothing to watch
            log.info("senior watch off: %s", e)
            return
        while not self.ended:
            await asyncio.sleep(SENIOR_POLL_S)
            if self.gemini is None:
                continue              # reconnecting: check again once the voice is back
            try:
                new = await self.store.accepted_escalations(self.job["job_id"]) - announced
            except Exception as e:  # noqa: BLE001
                log.info("senior watch check failed: %s", e)
                continue
            if new:
                announced |= new
                log.info("[%s] senior accepted %s", self.session_id, sorted(new))
                await self.tell_gemini(SENIOR_NOTE.format(ids=", ".join(sorted(new))))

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
                if self.paused:
                    continue
                if self.gemini is None:          # still connecting: keep it, send on connect
                    self.held.append(frame["bytes"])
                    self.timer.feed_mic(frame["bytes"])   # it is still real speech, in real time
                    continue
                self.timer.feed_mic(frame["bytes"])
                try:
                    await self.gemini.send_realtime_input(
                        audio=types.Blob(data=frame["bytes"], mime_type=MIC_MIME))
                except Exception as e:  # noqa: BLE001  downlink notices the drop
                    log.info("audio send failed: %s", e)
            elif frame.get("text"):
                if await self.on_control(frame["text"]):
                    return

    async def measure_turn(self) -> None:
        row = self.timer.first_audio()
        if row is None:
            return
        await self.store.record_turn(self.session_id, self.turn_id, row)
        mine = [r["first_audio_ms"] for r in await self.store.turn_rows(self.session_id)]
        await self.send({"type": "latency", "turn_id": self.turn_id, **row,
                         "p50_ms": percentile(mine, 50), "p95_ms": percentile(mine, 95)})

    async def flush_held(self, gs: Any) -> None:
        """Send the audio the technician spoke while Gemini was connecting."""
        while self.held:
            await gs.send_realtime_input(audio=types.Blob(data=self.held.popleft(), mime_type=MIC_MIME))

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
        elif action == "language" and msg.get("lang") in LANGUAGE_NOTES and msg["lang"] != self.lang:
            self.lang = msg["lang"]
            await self.tell_gemini(LANGUAGE_NOTES[self.lang])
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
            self.heard, self.said, self.heard_done = [], [], False
            self.audio_in_turn = False
            self.agent_started = False
            self.timer.new_turn()

    def settle_words(self, delay: float) -> None:
        """While a read-back waits for his answer, finalise his words when he stops speaking.

        Gemini is told to stay quiet after a read-back, so we cannot wait for it to answer
        (second real run: "haan, kar do" was never classified because Gemini stayed silent).
        """
        if not self.tools.has_pending:
            return
        if self.settle:
            self.settle.cancel()

        async def go() -> None:
            await asyncio.sleep(delay)
            if self.in_turn and not self.heard_done and self.heard:
                await self.finish_technician()
                if not self.agent_started:
                    await self.close_turn()      # nothing from the agent: close so notes reach Gemini
        self.settle = asyncio.create_task(go())

    async def finish_technician(self) -> None:
        """The technician's words for this turn are final (agent started answering, or he stopped)."""
        if self.in_turn and not self.heard_done:
            self.heard_done = True
            text = "".join(self.heard).strip()
            await self.send_transcript("technician", self.heard, final=True)
            await self.tools.on_technician_final(text)

    async def on_message(self, gs: Any, msg: types.LiveServerMessage) -> bool:
        """Returns True when Gemini asks us to reconnect (go_away)."""
        if msg.session_resumption_update and msg.session_resumption_update.new_handle \
                and msg.session_resumption_update.resumable is not False:
            self.handle = msg.session_resumption_update.new_handle
            await self.store.save_handle(self.session_id, self.handle)
            await self.send_ready()
        if _speech_ended(msg):
            self.timer.on_vad_end()
            self.settle_words(SETTLE_AFTER_SPEECH_S)
        if msg.go_away is not None:
            log.info("gemini go_away, reconnecting with handle")
            return True
        if msg.tool_call:
            await self.open_turn()
            self.agent_started = True
            await self.finish_technician()
            await self.set_status("thinking")
            responses = []
            for fc in msg.tool_call.function_calls or []:
                t0 = time.perf_counter()
                result = await self.tools.handle(fc)
                self.timer.add_tool(fc.name or "", (time.perf_counter() - t0) * 1000)
                responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=result))
            await gs.send_tool_response(function_responses=responses)
            self.awaiting_answer = True
        if msg.data:
            self.awaiting_answer = False
            await self.open_turn()
            self.agent_started = True
            await self.finish_technician()
            if not self.audio_in_turn:
                self.audio_in_turn = True
                await self.measure_turn()
            await self.set_status("speaking")
            await self.ws.send_bytes(msg.data)
        sc = msg.server_content
        if sc is None:
            return False
        if sc.input_transcription and sc.input_transcription.text:
            if self.in_turn and self.heard_done:
                # he speaks again while the agent's turn is still open (e.g. "haan," over the end
                # of a read-back): that is a new turn, so his first words are not lost
                await self.close_turn()
            await self.open_turn()
            self.heard.append(sc.input_transcription.text)
            await self.send_transcript("technician", self.heard, final=False)
            self.settle_words(SETTLE_AFTER_WORDS_S)
        if sc.output_transcription and sc.output_transcription.text:
            await self.open_turn()
            self.agent_started = True
            await self.finish_technician()
            self.said.append(sc.output_transcription.text)
            await self.send_transcript("agent", self.said, final=False)
        if sc.interrupted:
            self.awaiting_answer = False
            await self.send({"type": "interrupted", "turn_id": self.turn_id})
            await self.tools.on_interrupted()
            await self.close_turn()
        if sc.turn_complete and not self.awaiting_answer:
            # a turn that ends on a tool call stays open for the answer; a turn where only the
            # technician has spoken so far stays open until his words settle (settle_words)
            if self.agent_started or not self.heard or self.heard_done:
                await self.close_turn()
            await self.tools.on_agent_turn_complete()
        return False

    async def send_transcript(self, speaker: str, parts: list[str], final: bool) -> None:
        text = "".join(parts).strip()
        if text:
            if final:   # the conversation in the backend log, and in the job's saved chat history
                log.info("[%s turn %s] %s: %s", self.session_id, self.turn_id, speaker, text)
                try:
                    await self.store.add_message(self.session_id, self.job["job_id"], speaker, text)
                except Exception as e:  # noqa: BLE001  history is a nice-to-have; the call goes on
                    log.warning("could not save the chat line: %s", e)
            await self.send({"type": "transcript", "turn_id": self.turn_id, "speaker": speaker,
                             "text": text, "final": final})

    async def close_turn(self) -> None:
        if self.in_turn:
            await self.finish_technician()
            await self.send_transcript("agent", self.said, final=True)
            self.in_turn = False
        await self.set_status("paused" if self.paused else "listening")
        while self.notes:
            await self.send_note(self.notes.pop(0))


def _speech_ended(msg: types.LiveServerMessage) -> bool:
    """Gemini's end-of-user-speech signal, in either of the two forms the Live API has."""
    va = msg.voice_activity
    if va is not None and va.voice_activity_type == types.VoiceActivityType.ACTIVITY_END:
        return True
    sig = msg.voice_activity_detection_signal
    return sig is not None and sig.vad_signal_type == types.VadSignalType.VAD_SIGNAL_TYPE_EOS
