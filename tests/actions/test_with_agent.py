"""Integration check: Karan's agent (A2 gate, fake Gemini) driving Feature D's real tools on Postgres."""
import pytest

from backend.actions import supervisor_api, tools as d
from backend.actions.db import connect
from db.seed_db import seed
from tests.agent.test_tools import PARTS, done_event, go, propose, reply
from tests.agent.test_bridge import heard, tool, done, said, audio  # noqa: F401


@pytest.fixture(autouse=True)
def fresh_db():
    seed()
    yield


def _one(sql, *args):
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def test_fail_reading_then_spoken_yes_raises_a_real_parts_request():
    script = [heard("capacitor 0.3 aa raha hai"),
              tool("record_test_result", job_id="4821", test="fan_capacitor", value=0.3, unit="uF", rated_value=2.5),
              done(), said("Capacitor fail hai."), audio(), done(),
              heard("van mein hai?"), tool("check_part_stock", part_code="CAP-2.5", location="HSR Layout"),
              done(), said("Ravi ki van mein 2 hain."), audio(), done(),
              *propose("create_parts_request", **PARTS), *reply("haan")]
    ev, _, store = go(script, "test_result", "action_done", tools=d.TOOLS)

    tr = next(e for e in ev if e["type"] == "test_result")
    assert tr["verdict"] == "FAIL" and tr["mock"] is True
    res = done_event(ev)
    assert res["ok"] and res["result"]["request_id"] == "PR-1042" and res["result"]["mock"] is True
    assert _one("SELECT quantity FROM parts_stock WHERE location = 'Van: Ravi' AND part_code = 'CAP-2.5'")["quantity"] == 1
    # the agent logged both writes (D logs nothing itself); the parts request carries the spoken yes
    logged = [(a["tool"], a["confirmed_by_voice"], a["confirming_transcript"]) for a in store.audit_log]
    assert logged == [("record_test_result", False, None), ("create_parts_request", True, "haan")]
    assert _one("SELECT count(*) AS n FROM audit_log")["n"] == 0


def test_passing_reading_does_not_unlock_a_parts_request():
    test = [heard("2.4 aaya"), tool("record_test_result", job_id="4821", test="fan_capacitor", value=2.4,
                                    unit="uF", rated_value=2.5), done(), said("PASS"), audio(), done()]
    ask = [heard("phir bhi mangwao"), tool("create_parts_request", **PARTS), done(), said("..."), audio(), done()]
    ev, gs, _ = go(test + ask, "test_result", "status", "status", "status", "status", tools=d.TOOLS)
    assert next(e for e in ev if e["type"] == "test_result")["verdict"] == "PASS"
    assert gs.tool_responses[-1].response["error"].startswith("Blocked")
    assert _one("SELECT count(*) AS n FROM parts_requests")["n"] == 0


def test_spoken_yes_escalation_reaches_the_supervisor_page():
    args = dict(job_id="4821", summary="Compressor trips after 2 min; capacitor and winding OK", reason="no_grounded_source")
    ev, _, _ = go(propose("escalate_to_senior", **args) + reply("haan bhejo"), "escalated", tools=d.TOOLS)
    esc = next(e for e in ev if e["type"] == "escalated")
    assert esc["escalation_id"] == "E-311"
    assert supervisor_api.get_escalations()[0]["escalation_id"] == "E-311"
