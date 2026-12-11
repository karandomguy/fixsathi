"""Tool calls, read-back gate, safety rule and grounded rule (card A2, contracts/gates.md).

Owner: Karan. The bridge calls four hooks:
  handle(fc)                -> the response Gemini gets for one function call
  on_technician_final(text) -> the technician's finished utterance (the gate listens here)
  on_interrupted()          -> the technician spoke over the agent
  on_agent_turn_complete()  -> the agent finished speaking a turn

Real tool code is plugged in through `actions` (name -> function with the contract's
signature). Until B and D land, the contract stubs are used.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
import time
import uuid
from typing import TYPE_CHECKING, Any, Callable

from google.genai import types

from contracts import tools as T
from backend.agent.gates import classify_reply, effective_kind, readback, safety_steps
from backend.agent.parts import Catalogue, resolve_part_code

if TYPE_CHECKING:
    from backend.agent.bridge import Bridge

log = logging.getLogger("fixsathi.tools")

CONFIRM_TIMEOUT_S = 30
NOT_GROUNDED = "No grounded answer. Do not guess. Offer escalation to a senior engineer."
SEARCH_FRESH_TURNS = 3   # a step must follow a search in this turn or the last 3
SEARCH_FIRST = ("Blocked: no knowledge search for this problem yet. Call search_knowledge with what "
                "the technician just described, then show the step.")
STOCK_FIRST = ("Blocked: this part code did not come from check_part_stock in this session. Call "
               "check_part_stock first and use the part_code and location it returns.")
TEST_FIRST = ("Blocked: no failed test reading in this session. Do not propose a part from a symptom "
              "or error code. Ask for the test that confirms the cause and record it with record_test_result.")


class AgentTools:
    def __init__(self, bridge: "Bridge", actions: dict[str, Callable] | None = None,
                 confirm_timeout_s: float = CONFIRM_TIMEOUT_S, parts: Catalogue | None = None) -> None:
        self.b = bridge
        self.parts = parts or {}
        self.actions = {**T.STUBS, **(actions or {})}
        self.confirm_timeout_s = confirm_timeout_s
        self.readback_playing = False      # the agent is speaking a read-back
        self.timer: asyncio.Task | None = None
        self.done_actions: dict[str, dict] = {}   # (tool, params) key -> result, stops double writes
        self.stock_seen: dict[str, dict] = {}     # part_code -> stock result from check_part_stock
        self.has_pending = False                  # mirror of sessions.pending_action, for the bridge
        self.failed_tests: list[str] = []         # names of tests that FAILed this session (part hints)
        self.last_search_turn: int | None = None  # turn of the last search_knowledge call

    # ------------------------------------------------------------------ helpers
    async def run_action(self, name: str, params: dict) -> dict:
        fn = self.actions[name]
        if inspect.iscoroutinefunction(fn):
            return dict(await fn(**params))
        return dict(await asyncio.to_thread(fn, **params))

    def with_job(self, name: str, args: dict) -> dict:
        """Writes always go to this session's job, whatever job_id Gemini passed."""
        params = dict(args)
        if "job_id" in _param_names(name):
            params["job_id"] = self.b.job["job_id"]
        return params

    async def state(self) -> dict:
        return await self.b.store.get_state(self.b.session_id)

    # ------------------------------------------------------------------ tool calls
    def fix_part_code(self, args: dict) -> str | None:
        """Map Gemini's part code or part name to a catalogue code. Returns an error text or None."""
        if not self.parts or "part_code" not in args:
            return None
        asked = str(args["part_code"])
        code = resolve_part_code(asked, self.parts)
        if code is None and self.failed_tests:
            # "capacitor" alone is ambiguous; the failed test ("fan_capacitor") says which one
            code = resolve_part_code(asked + " " + self.failed_tests[-1].replace("_", " "), self.parts)
        if code is None:
            known = ", ".join(f"{c} ({n})" for c, n in sorted(self.parts.items()))
            return (f"Not a stock answer: the part {asked!r} is not clear. Stock was NOT checked. "
                    f"Call again with one of these codes: {known}.")
        args["part_code"] = code
        return None

    async def handle(self, fc: types.FunctionCall) -> dict:
        name, args = fc.name or "", dict(fc.args or {})
        log.info("tool call %s %s", name, args)
        try:
            if name in ("check_part_stock", "create_parts_request"):
                err = self.fix_part_code(args)
                if err:
                    return {"error": err}
            if name not in T.ALL_TOOLS:
                return {"error": f"unknown tool {name}"}
            if name == "search_knowledge":
                return await self.search(args)
            if name == "show_step":
                return await self.show_step(args)
            if name == "record_test_result":
                return await self.record_test(args)
            if name == "check_part_stock":
                # always the job's area: Gemini does not know it (it sent "current location",
                # which skipped Ravi's van in HSR Layout for a warehouse 4.5 km away)
                args["location"] = self.b.job.get("customer_area", "") or args.get("location", "")
                res = await self.run_action(name, args)
                if res.get("part_code") and res.get("quantity", 0) > 0:
                    self.stock_seen[res["part_code"]] = res
                return {"result": res}
            return await self.propose(name, self.with_job(name, args))
        except TypeError as e:          # Gemini sent wrong or missing arguments
            return {"error": f"bad arguments for {name}: {e}"}
        except Exception as e:  # noqa: BLE001  a tool failing must not kill the session
            log.exception("tool %s failed", name)
            return {"error": f"{name} failed: {e}"}

    async def search(self, args: dict) -> dict:
        res = await self.run_action("search_knowledge", args)
        self.last_search_turn = self.b.turn_id
        for c in [c for c in res.get("chunks", []) if c["score"] >= T.GROUNDED_THRESHOLD][:3]:
            await self.b.send({"type": "source", "turn_id": self.b.turn_id, "source_type": c["source_type"],
                               "title": c["title"], "section": c["section"], "snippet": c["text"][:200],
                               "score": round(c["score"], 2)})
        out: dict[str, Any] = {"result": res}
        if not res.get("grounded"):
            out["instruction"] = NOT_GROUNDED
        return out

    async def show_step(self, args: dict) -> dict:
        text, kind = str(args.get("text", "")).strip(), args.get("kind")
        if kind not in T.STEP_KINDS or not text:
            return {"error": "show_step needs text and kind in check, electrical, refrigerant"}
        if self.last_search_turn is None or self.b.turn_id - self.last_search_turn > SEARCH_FRESH_TURNS:
            # voice eval: the agent sometimes gave a step for a new problem without searching
            return {"error": SEARCH_FIRST}
        kind = effective_kind(kind, text)
        st = await self.state()
        steps = safety_steps(kind, self.b.job.get("refrigerant", ""), st["safety_sent"])
        if steps:
            await self.b.send({"type": "safety", "turn_id": self.b.turn_id,
                               "refrigerant": self.b.job.get("refrigerant", ""), "steps": steps})
            if not st["safety_sent"]:
                await self.b.store.set_safety_sent(self.b.session_id)
        await self.b.send({"type": "step", "turn_id": self.b.turn_id, "text": text, "kind": kind})
        return {"ok": True, "safety_first": steps}

    async def record_test(self, args: dict) -> dict:
        params = self.with_job("record_test_result", args)
        res = await self.run_action("record_test_result", params)
        # the verdict always comes from the one shared rule, whatever the action returned
        res["verdict"] = T.verdict_for(float(res["value"]), float(res["rated_value"]))
        if res["verdict"] == "FAIL":
            self.failed_tests.append(str(res.get("test", "")))
        await self.b.store.audit(self.b.session_id, params["job_id"], "record_test_result", params, res,
                                 False, None)
        await self.b.send({"type": "test_result", **{k: res[k] for k in (
            "result_id", "test", "value", "unit", "rated_value", "verdict")}, "mock": res.get("mock", True)})
        return {"result": res}

    # ------------------------------------------------------------------ the read-back gate
    async def propose(self, tool: str, params: dict) -> dict:
        key = _key(tool, params)
        if key in self.done_actions:     # Gemini repeated a call that already ran after a yes
            return {"status": "already_done", "result": self.done_actions[key]}
        if tool == "create_parts_request":
            if not await self.b.store.has_failed_test(self.b.session_id):
                return {"error": TEST_FIRST}
            if params.get("part_code") not in self.stock_seen:
                return {"error": STOCK_FIRST}
        st = await self.state()
        pending = st["pending_action"]
        if pending and _key(pending["tool"], pending["params"]) == key:
            return {"status": "awaiting_confirmation", "say": pending["readback"]}
        if pending:
            await self.cancel("superseded")
        action = {"action_id": "a_" + uuid.uuid4().hex[:8], "tool": tool, "params": params,
                  "readback": readback(tool, params, self.b.lang,
                                       self.stock_seen.get(params.get("part_code"), {}).get("part_name")),
                  "proposed_at": time.time()}
        await self.b.store.set_pending(self.b.session_id, action, 0)
        self.has_pending = True
        await self.b.send({"type": "action_proposed", "action_id": action["action_id"], "tool": tool,
                           "params": params, "readback": action["readback"]})
        self.readback_playing = True
        self.start_timer(action["action_id"], self.confirm_timeout_s)
        return {"status": "awaiting_confirmation", "say": action["readback"],
                "instruction": "Say this read-back now and wait. Do not call this tool again; "
                               "the system will tell you the result."}

    def start_timer(self, action_id: str, seconds: float) -> None:
        if self.timer:
            self.timer.cancel()

        async def expire() -> None:
            await asyncio.sleep(max(0.0, seconds))
            pending = (await self.state())["pending_action"]
            if pending and pending["action_id"] == action_id:
                self.timer = None
                await self.cancel("timeout")
        self.timer = asyncio.create_task(expire())

    async def resume_pending(self) -> None:
        """After a reconnect: restart the timer for an action proposed before the drop."""
        pending = (await self.state())["pending_action"]
        self.has_pending = bool(pending)
        if pending:
            left = self.confirm_timeout_s - (time.time() - pending.get("proposed_at", 0))
            self.start_timer(pending["action_id"], left)

    async def on_technician_final(self, text: str) -> None:
        st = await self.state()
        pending = st["pending_action"]
        if not pending or not text.strip():
            return
        verdict = classify_reply(text)
        log.info("read-back answer for %s: %r -> %s", pending["tool"], text, verdict)
        if verdict == "yes":
            await self.confirm(pending, text)
        elif verdict == "no":
            await self.cancel("technician_said_no")
        elif st["unclear_count"] >= 1:
            await self.cancel("unclear_twice")
        else:
            await self.b.store.set_pending(self.b.session_id, pending, 1)
            await self.b.tell_gemini("The technician's answer to the read-back was unclear. "
                                     "Ask once more, briefly: haan ya nahi? Do not call any tool.")

    async def confirm(self, pending: dict, transcript: str) -> None:
        self.stop_timer()
        await self.b.store.set_pending(self.b.session_id, None, 0)
        self.has_pending = False
        tool, params = pending["tool"], pending["params"]
        try:
            result = await self.run_action(tool, params)
        except Exception as e:  # noqa: BLE001
            log.exception("gated tool %s failed", tool)
            await self.b.send({"type": "action_done", "action_id": pending["action_id"], "tool": tool,
                               "ok": False, "cancelled": False, "result": {"error": str(e)}})
            await self.b.tell_gemini(f"{tool} failed: {e}. Tell the technician and offer escalation.")
            return
        self.done_actions[_key(tool, params)] = result
        log.info("ran %s after a spoken yes -> %s", tool, _short(result))
        await self.b.store.audit(self.b.session_id, params.get("job_id", ""), tool, params, result, True,
                                 transcript)
        await self.b.send({"type": "action_done", "action_id": pending["action_id"], "tool": tool,
                           "ok": True, "cancelled": False, "result": result})
        if tool == "escalate_to_senior":
            await self.b.send({"type": "escalated", "escalation_id": result.get("escalation_id", ""),
                               "reason": params.get("reason", ""), "summary": params.get("summary", "")})
        await self.b.tell_gemini(f"The technician said yes. Done: {tool} -> {_short(result)}. "
                                 "Tell him in one short sentence.")

    async def cancel(self, reason: str) -> None:
        self.stop_timer()
        pending = (await self.state())["pending_action"]
        if not pending:
            return
        await self.b.store.set_pending(self.b.session_id, None, 0)
        self.has_pending = False
        self.readback_playing = False
        log.info("cancelled %s (%s)", pending["tool"], reason)
        await self.b.send({"type": "action_done", "action_id": pending["action_id"], "tool": pending["tool"],
                           "ok": False, "cancelled": True, "result": {"reason": reason}})
        if reason != "superseded":
            await self.b.tell_gemini(f"Cancelled {pending['tool']} ({reason}). Nothing was written. "
                                     "Tell the technician in one short sentence and ask what he wants next.")

    def stop_timer(self) -> None:
        if self.timer:
            self.timer.cancel()
            self.timer = None

    async def on_interrupted(self) -> None:
        # He spoke over the read-back. Usually that IS his answer ("yes, send it" before the
        # question ends), so keep the action pending: his words are judged like any answer
        # (yes runs it, no cancels, unclear is asked once more). Nothing runs without a yes.
        if self.readback_playing:
            log.info("technician spoke over the read-back; waiting for his words")
        self.readback_playing = False

    async def on_agent_turn_complete(self) -> None:
        self.readback_playing = False


def _param_names(tool: str) -> set[str]:
    return set(inspect.signature(T.STUBS[tool]).parameters)


def _key(tool: str, params: dict) -> str:
    return tool + ":" + repr(sorted(params.items()))


def _short(result: dict) -> str:
    keep = {k: v for k, v in result.items() if k in ("request_id", "escalation_id", "status", "job_id")}
    return ", ".join(f"{k} {v}" for k, v in keep.items()) or "ok"
