"""Card A2 done-check: gate, safety, grounded and test-before-part, through the bridge with a fake Gemini."""
from __future__ import annotations

from backend.agent.store import MemoryStore
from contracts import tools as T
from tests.agent.test_bridge import (JOB, WAIT_AUDIO, FakeConnector, audio, done, end, heard, interrupted,
                                     recv_until, run, said, send_audio, tool)

JOB_UPDATE = dict(job_id="4821", diagnosis="Fan capacitor failed (0.3 uF)", status="parts_ordered")
PARTS = dict(job_id="4821", part_code="CAP-2.5", quantity=1, source_location="Van: Ravi")


def reply(text):
    """Technician answers, then the agent starts talking (which makes his words final)."""
    return [heard(text), said("..."), audio(), done()]


def propose(name="update_job_card", **args):
    """Gemini calls a gated tool, ends that turn, then speaks the read-back in the next."""
    return [heard("job card update karo"), tool(name, **(args or JOB_UPDATE)), done(),
            said("Job 4821 update karun? Haan ya nahi?"), audio(), done()]


def go(script, *stop_types, store=None, tools=None, timeout_s=None):
    store = store or MemoryStore({"4821": JOB})
    fake = FakeConnector([WAIT_AUDIO, *script])
    want = list(stop_types)

    def until_all(e):
        if e["type"] in want:
            want.remove(e["type"])
        return not want
    ev = run(fake, store, actions=[send_audio, recv_until(until_all, limit=80), end], tools=tools,
             timeout_s=timeout_s)
    return ev, fake.sessions[0], store


def done_event(ev):
    return [e for e in ev if e["type"] == "action_done"][-1]


def gated_writes(store):
    return [a for a in store.audit_log if a["tool"] in T.GATED_TOOLS]


# ------------------------------------------------------------------ read-back gate
def test_proposal_writes_nothing_and_asks_gemini_to_read_back():
    ev, gs, store = go(propose(), "action_proposed")
    p = [e for e in ev if e["type"] == "action_proposed"][0]
    assert p["tool"] == "update_job_card" and p["readback"].endswith("Haan ya nahi?")
    assert gs.tool_responses[0].response["status"] == "awaiting_confirmation"
    assert gated_writes(store) == [] and store.sessions[next(iter(store.sessions))]["pending_action"]


def test_yes_runs_the_tool_and_logs_the_transcript():
    ev, gs, store = go(propose() + reply("haan kar do"), "action_done")
    d = done_event(ev)
    assert d["ok"] and not d["cancelled"] and d["result"]["status"] == "parts_ordered"
    [w] = gated_writes(store)
    assert w["confirmed_by_voice"] and w["confirming_transcript"] == "haan kar do"
    assert any("said yes" in t for t in gs.told)


def test_no_wins_over_yes():
    ev, _, store = go(propose() + reply("haan... nahi ruko"), "action_done")
    assert done_event(ev)["result"] == {"reason": "technician_said_no"} and gated_writes(store) == []


def test_unclear_asks_once_then_yes_works():
    ev, gs, store = go(propose() + reply("hai") + reply("हाँ"), "action_done")
    assert any("unclear" in t for t in gs.told)
    assert done_event(ev)["ok"] and len(gated_writes(store)) == 1


def test_unclear_twice_cancels():
    ev, _, store = go(propose() + reply("hai") + reply("kya bola"), "action_done")
    assert done_event(ev)["result"]["reason"] == "unclear_twice" and gated_writes(store) == []


def test_timeout_cancels():
    ev, gs, store = go(propose(), "action_done", timeout_s=0.3)
    assert done_event(ev)["result"]["reason"] == "timeout" and gated_writes(store) == []
    assert any("timeout" in t for t in gs.told)




def test_new_gated_call_supersedes_pending():
    second = [tool("escalate_to_senior", job_id="4821", summary="fan dead", reason="technician_request"), done()]
    ev, _, _ = go(propose() + second, "action_done", "action_proposed", "action_proposed")
    assert done_event(ev)["result"]["reason"] == "superseded"
    assert [e["tool"] for e in ev if e["type"] == "action_proposed"] == ["update_job_card", "escalate_to_senior"]


def test_yes_spoken_over_the_readback_runs_the_action():
    script = [heard("senior ko bhejo"), tool("escalate_to_senior", job_id="4821", summary="trips", reason="technician_request"),
              done(), said("Should I send this to a senior"), audio(), interrupted(), heard("yes send it"),
              said("Sending."), audio(), done()]
    ev, _, store = go(script, "action_done")
    d = done_event(ev)
    assert d["ok"] and not d["cancelled"] and d["tool"] == "escalate_to_senior"
    assert [w["confirming_transcript"] for w in gated_writes(store)] == ["yes send it"]


def test_no_spoken_over_the_readback_cancels():
    script = [heard("update karo"), tool("update_job_card", **JOB_UPDATE), done(), said("Job 4821"), audio(),
              interrupted(), heard("nahi ruko"), said("Theek hai."), audio(), done()]
    ev, _, store = go(script, "action_done")
    assert done_event(ev)["result"]["reason"] == "technician_said_no" and gated_writes(store) == []


def test_interruption_alone_writes_nothing():
    script = [heard("update karo"), tool("update_job_card", **JOB_UPDATE), done(), said("Job 4821"), audio(),
              interrupted()]
    ev, _, store = go(script, "action_proposed", "interrupted")
    assert gated_writes(store) == [] and not [e for e in ev if e["type"] == "action_done"]


def test_repeat_call_after_yes_does_not_write_twice():
    again = [tool("update_job_card", **JOB_UPDATE), done(), said("ho gaya"), audio(), done()]
    ev, gs, store = go(propose() + reply("haan") + again, "action_done", "status")
    assert len(gated_writes(store)) == 1
    assert gs.tool_responses[-1].response["status"] == "already_done"


def test_job_id_is_forced_to_this_session():
    ev, _, store = go(propose(**{**JOB_UPDATE, "job_id": "9999"}) + reply("haan"), "action_done")
    assert gated_writes(store)[0]["params"]["job_id"] == "4821"


# ------------------------------------------------------------------ escalation
def test_escalation_after_yes_sends_escalated():
    esc = dict(job_id="4821", summary="Compressor trips after 2 min; no match", reason="no_grounded_source")
    ev, _, _ = go(propose("escalate_to_senior", **esc) + reply("haan bhejo"), "escalated")
    e = [x for x in ev if x["type"] == "escalated"][0]
    assert e["reason"] == "no_grounded_source" and e["summary"].startswith("Compressor")


def test_not_grounded_search_tells_gemini_to_offer_escalation():
    def nothing(query, top_k=3):
        return {"grounded": False, "chunks": [{"source_type": "ticket", "title": "T-9", "section": "T-9",
                                                "text": "unrelated", "score": 0.31}]}
    ev, gs, _ = go([heard("compressor trip ho raha"), tool("search_knowledge", query="compressor trips"), done(),
                    said("..."), audio(), done()], "status", "status", "status", tools={"search_knowledge": nothing})
    r = gs.tool_responses[0].response
    assert r["instruction"].startswith("No grounded answer") and r["result"]["grounded"] is False
    assert not [e for e in ev if e["type"] == "source"]       # weak chunks are not shown as sources


def test_grounded_search_sends_sources():
    ev, gs, _ = go([heard("fan nahi chal raha"), tool("search_knowledge", query="outdoor fan"), done(),
                    said("..."), audio(), done()], "source", "source")
    assert [e["source_type"] for e in ev if e["type"] == "source"] == ["manual", "ticket"]
    assert "instruction" not in gs.tool_responses[0].response


# ------------------------------------------------------------------ safety rule
def test_safety_before_first_electrical_and_every_refrigerant_step():
    steps = [heard("fan band"), tool("search_knowledge", query="outdoor fan not running"), done(),
             heard("kya karun"), tool("show_step", text="Capacitor check karo", kind="electrical"), done(),
             said("..."), audio(), done(),
             heard("aage"), tool("show_step", text="Capacitor wire kholo", kind="electrical"), done(),
             said("..."), audio(), done(),
             heard("gas"), tool("show_step", text="Leak test karo", kind="refrigerant"), done(),
             said("..."), audio(), done()]
    ev, gs, store = go(steps, "step", "step", "step")
    gs.tool_responses.pop(0)                       # the search
    order = [(e["type"], e.get("kind")) for e in ev if e["type"] in ("safety", "step")]
    assert order == [("safety", None), ("step", "electrical"), ("step", "electrical"),
                     ("safety", None), ("step", "refrigerant")]
    first, second, third = (r.response for r in gs.tool_responses)
    assert first["safety_first"][0] == "Switch off and isolate power" and second["safety_first"] == []
    assert third["safety_first"][0].startswith("R32 is flammable")
    assert next(iter(store.sessions.values()))["safety_sent"] is True


def test_check_step_has_no_safety():
    ev, gs, _ = go([heard("fan"), tool("search_knowledge", query="outdoor fan"), done(),
                    heard("dekho"), tool("show_step", text="Fan blade ghumao", kind="check"), done()], "step")
    assert "safety" not in [e["type"] for e in ev] and gs.tool_responses[1].response["safety_first"] == []


# ------------------------------------------------------------------ test before part
def test_no_parts_request_before_a_failed_test():
    blocked = [heard("capacitor mangwa do"), tool("create_parts_request", **PARTS), done(), said("..."), audio(),
               done()]
    test = [heard("0.3 aaya"), tool("record_test_result", job_id="4821", test="fan_capacitor", value=0.3,
                                    unit="uF", rated_value=2.5), done(), said("FAIL hai"), audio(), done()]
    stock = [heard("van mein hai?"), tool("check_part_stock", part_code="CAP-2.5", location="HSR"), done(),
             said("haan"), audio(), done()]
    ask = [heard("ab mangwao"), tool("create_parts_request", **PARTS), done(), said("..."), audio(), done()]
    ev, gs, store = go(blocked + test + stock + ask, "action_proposed")
    assert gs.tool_responses[0].response["error"].startswith("Blocked: no failed test")
    tr = [e for e in ev if e["type"] == "test_result"][0]
    assert tr["verdict"] == "FAIL" and tr["value"] == 0.3
    assert types_in_order(ev, "test_result", "action_proposed")
    assert store.audit_log[0]["tool"] == "record_test_result" and not store.audit_log[0]["confirmed_by_voice"]


def test_passing_test_does_not_unlock_parts():
    test = [heard("2.4 aaya"), tool("record_test_result", job_id="4821", test="fan_capacitor", value=2.4,
                                    unit="uF", rated_value=2.5), done(), said("PASS"), audio(), done()]
    ask = [heard("phir bhi mangwao"), tool("create_parts_request", **PARTS), done(), said("..."), audio(), done()]
    ev, gs, _ = go(test + ask, "test_result", "status", "status", "status", "status")
    assert gs.tool_responses[-1].response["error"].startswith("Blocked")
    assert "action_proposed" not in [e["type"] for e in ev]


def test_parts_request_needs_a_stock_check_and_reads_the_part_name():
    test = [heard("0.3 aaya"), tool("record_test_result", job_id="4821", test="fan_capacitor", value=0.3,
                                    unit="uF", rated_value=2.5), done(), said("FAIL"), audio(), done()]
    invented = [heard("mangwao"), tool("create_parts_request", **{**PARTS, "part_code": "CAP-2.5UF-FAN"}), done(),
                said("..."), audio(), done()]
    stock = [heard("stock dekho"), tool("check_part_stock", part_code="CAP-2.5", location="HSR"), done(),
             said("van mein hai"), audio(), done()]
    ask = [heard("mangwao"), tool("create_parts_request", **PARTS), done(), said("..."), audio(), done()]
    ev, gs, _ = go(test + invented + stock + ask, "action_proposed")
    assert gs.tool_responses[1].response["error"].startswith("Blocked: this part code")
    p = [e for e in ev if e["type"] == "action_proposed"][0]
    assert p["readback"] == "Van: Ravi se 1 Fan capacitor 2.5 uF job 4821 pe chadhaun? Haan ya nahi?"


def test_capacitor_step_sent_as_check_still_gets_safety():
    ev, gs, _ = go([heard("fan"), tool("search_knowledge", query="outdoor fan"), done(),
                    heard("kya karun"), tool("show_step", text="Check outdoor fan capacitor value.", kind="check"),
                    done()], "step")
    order = [(e["type"], e.get("kind")) for e in ev if e["type"] in ("safety", "step")]
    assert order == [("safety", None), ("step", "electrical")]
    assert gs.tool_responses[1].response["safety_first"][0] == "Switch off and isolate power"


def test_step_without_a_search_is_refused():
    """Voice eval: the agent once gave a step for a new problem without searching first."""
    ev, gs, _ = go([heard("coil pe baraf"), tool("show_step", text="Filter saaf karo", kind="check"), done()],
                   "status", "status")
    assert gs.tool_responses[0].response["error"].startswith("Blocked: no knowledge search")
    assert "step" not in [e["type"] for e in ev]


def test_gate_result_waits_for_the_agent_to_finish():
    """The note about the yes is sent after the agent's turn ends, never mid-sentence."""
    ev, gs, store = go(propose() + [heard("haan"), said("Theek hai"), audio()], "action_done")
    assert gated_writes(store) and gs.told == []          # agent still talking: note held back


def test_yes_is_heard_when_gemini_stays_silent(monkeypatch):
    """Second real run: after the read-back Gemini waited quietly; the yes must still count."""
    from backend.agent import bridge
    monkeypatch.setattr(bridge, "SETTLE_AFTER_SPEECH_S", 0.05)
    from tests.metrics.test_latency import vad_end
    ev, gs, store = go(propose() + [heard("हां, कर दो।"), vad_end()], "action_done")
    assert done_event(ev)["ok"] and gated_writes(store)[0]["confirming_transcript"] == "हां, कर दो।"
    assert any("said yes" in t for t in gs.told)          # Gemini is told, so it can speak the result


def test_first_words_over_the_readback_are_kept(monkeypatch):
    """Combined run 5: 'हां,' came while the read-back turn was open; the log kept only 'कर दो।'."""
    from backend.agent import bridge
    monkeypatch.setattr(bridge, "SETTLE_AFTER_SPEECH_S", 0.05)
    from tests.metrics.test_latency import vad_end
    script = [heard("job card update karo"), tool("update_job_card", **JOB_UPDATE), done(),
              said("Job 4821 update karun? Haan ya nahi?"), audio(), heard("हां, "), done(),
              heard("कर दो।"), vad_end()]
    ev, _, store = go(script, "action_done")
    assert done_event(ev)["ok"] and gated_writes(store)[0]["confirming_transcript"] == "हां, कर दो।"


def test_words_settle_without_any_signal(monkeypatch):
    from backend.agent import bridge
    monkeypatch.setattr(bridge, "SETTLE_AFTER_WORDS_S", 0.05)
    ev, _, store = go(propose() + [heard("nahi")], "action_done")
    assert done_event(ev)["result"]["reason"] == "technician_said_no" and gated_writes(store) == []


def test_late_words_still_win(monkeypatch):
    """'haan' then 'nahi ruko' arriving before the settle time ends: no wins."""
    from backend.agent import bridge
    monkeypatch.setattr(bridge, "SETTLE_AFTER_WORDS_S", 0.2)
    ev, _, store = go(propose() + [heard("haan... "), heard("nahi ruko")], "action_done")
    assert done_event(ev)["result"]["reason"] == "technician_said_no"


CATALOGUE = {"CAP-2.5": "Fan capacitor 2.5 uF", "CAP-35": "Compressor capacitor 35 uF",
             "FM-15": "Outdoor fan motor 1.5 ton", "FM-10": "Outdoor fan motor 1 ton"}


def test_guessed_part_code_is_mapped_to_the_catalogue():
    """Third real run: Gemini asked for 'CAP-2.5UF'; Ravi's van has CAP-2.5."""
    from backend.main import app
    app.state.parts = CATALOGUE
    seen = []

    def stock(part_code, location):
        seen.append(part_code)
        return T.check_part_stock(part_code, location)
    try:
        ev, gs, _ = go([heard("van mein hai?"), tool("check_part_stock", part_code="CAP-2.5UF", location="HSR"),
                        done(), said("haan"), audio(), done()], "status", "status", "status",
                       tools={"check_part_stock": stock})
    finally:
        app.state.parts = None
    assert seen == ["CAP-2.5"] and gs.tool_responses[0].response["result"]["part_code"] == "CAP-2.5"


def test_stock_check_always_uses_the_job_area():
    seen = []

    def stock(part_code, location):
        seen.append(location)
        return T.check_part_stock(part_code, location)
    go([heard("stock?"), tool("check_part_stock", part_code="CAP-2.5", location="current location"), done()],
       "status", "status", tools={"check_part_stock": stock})
    assert seen == ["HSR Layout"]


def test_unclear_part_is_refused_with_the_list():
    from backend.main import app
    app.state.parts = CATALOGUE
    try:
        ev, gs, _ = go([heard("stock?"), tool("check_part_stock", part_code="capacitor", location="HSR"), done()],
                       "status", "status")
    finally:
        app.state.parts = None
    err = gs.tool_responses[0].response["error"]
    assert err.startswith("Not a stock answer") and "CAP-2.5 (Fan capacitor 2.5 uF)" in err


def test_failed_test_settles_an_ambiguous_part():
    """'capacitor' alone after a FAILed fan_capacitor test means the fan capacitor."""
    from backend.main import app
    app.state.parts = CATALOGUE
    seen = []

    def stock(part_code, location):
        seen.append(part_code)
        return T.check_part_stock(part_code, location)
    test = [heard("0.3 aaya"), tool("record_test_result", job_id="4821", test="fan_capacitor", value=0.3,
                                    unit="uF", rated_value=2.5), done(), said("FAIL"), audio(), done()]
    ask = [heard("stock?"), tool("check_part_stock", part_code="capacitor", location="HSR"), done(),
           said("van mein hai"), audio(), done()]
    try:
        go(test + ask, "test_result", "status", "status", "status", "status", "status",
           tools={"check_part_stock": stock})
    finally:
        app.state.parts = None
    assert seen == ["CAP-2.5"]


def types_in_order(ev, *names):
    seq = [e["type"] for e in ev if e["type"] in names]
    return seq[:len(names)] == list(names)
