"""Contract tests (v2). They protect the seams between Karan's and Bodke's features.

If one of these fails, someone changed a shape the other side depends on.
"""
import inspect
import json
from pathlib import Path

import pytest

from contracts import tools, ws_events

ROOT = Path(__file__).resolve().parents[1]
DEMO = json.loads((ROOT / "contracts/fixtures/demo_events.json").read_text())["events"]


def test_every_tool_has_a_stub_and_a_declaration_with_matching_params():
    declared = {d["name"]: d for d in tools.DECLARATIONS}
    assert set(declared) == set(tools.STUBS) == tools.ALL_TOOLS
    assert len(tools.ALL_TOOLS) == 7
    for name, fn in tools.STUBS.items():
        params = set(inspect.signature(fn).parameters)
        props = set(declared[name]["parameters"]["properties"])
        assert params == props, f"{name}: function params {params} != declared {props}"
        for req in declared[name]["parameters"]["required"]:
            assert req in params


def test_tool_groups_do_not_overlap():
    groups = [tools.READ_TOOLS, tools.AGENT_TOOLS, tools.LOGGED_WRITE_TOOLS, tools.GATED_TOOLS]
    assert sum(len(g) for g in groups) == len(tools.ALL_TOOLS)
    assert tools.GATED_TOOLS == {"create_parts_request", "update_job_card", "escalate_to_senior"}


def test_search_returns_grounded_flag_and_chunks():
    res = tools.search_knowledge("outdoor fan nahi chal raha", top_k=2)
    assert set(res) == {"grounded", "chunks"}
    assert len(res["chunks"]) == 2
    assert set(res["chunks"][0]) == {"source_type", "title", "section", "text", "score"}
    assert res["grounded"] == (res["chunks"][0]["score"] >= tools.GROUNDED_THRESHOLD)


@pytest.mark.parametrize("value,rated,expected", [
    (0.3, 2.5, "FAIL"), (2.5, 2.5, "PASS"), (2.3, 2.5, "PASS"), (2.2, 2.5, "FAIL"), (2.75, 2.5, "PASS"), (2.8, 2.5, "FAIL")])
def test_verdict_rule(value, rated, expected):
    assert tools.verdict_for(value, rated) == expected


def test_stub_writes_are_mock():
    assert tools.record_test_result("4821", "fan_capacitor", 0.3, "uF", 2.5)["verdict"] == "FAIL"
    assert tools.check_part_stock("CAP-2.5", "HSR Layout")["location_type"] in {"van", "warehouse"}
    for out in (tools.create_parts_request("4821", "CAP-2.5", 1, "Van: Ravi"),
                tools.update_job_card("4821", "Fan capacitor failed", "parts_ordered"),
                tools.escalate_to_senior("4821", "summary", "no_grounded_source")):
        assert out["mock"] is True


def test_demo_fixture_only_uses_contract_events():
    for item in DEMO:
        ev = item["event"]
        assert ev["type"] in ws_events.AGENT_EVENTS, ev["type"]
        assert ws_events.missing_keys(ev) == [], (ev["type"], ws_events.missing_keys(ev))
        if ev["type"] == "step":
            assert ev["kind"] in ws_events.STEP_KINDS


def test_demo_fixture_follows_the_gates():
    types = [i["event"]["type"] for i in DEMO]
    # safety before the first electrical/refrigerant step
    first_step = next(i for i, it in enumerate(DEMO) if it["event"]["type"] == "step")
    assert "safety" in types[:first_step]
    # every refrigerant step has a safety event right before it (since the previous step)
    for i, it in enumerate(DEMO):
        ev = it["event"]
        if ev["type"] == "step" and ev["kind"] == "refrigerant":
            prev_step = max([j for j in range(i) if DEMO[j]["event"]["type"] == "step"], default=-1)
            assert "safety" in types[prev_step + 1:i]
    # test before part: no parts request is proposed before a FAIL test_result
    first_fail = next(i for i, it in enumerate(DEMO)
                      if it["event"]["type"] == "test_result" and it["event"]["verdict"] == "FAIL")
    for i, it in enumerate(DEMO):
        ev = it["event"]
        if ev["type"] == "action_proposed" and ev["tool"] == "create_parts_request":
            assert i > first_fail
    # every gated action is proposed, then done, before any next proposal
    pending = None
    for it in DEMO:
        ev = it["event"]
        if ev["type"] == "action_proposed":
            assert pending is None, "two pending actions at once"
            assert ev["tool"] in tools.GATED_TOOLS
            pending = ev["action_id"]
        if ev["type"] == "action_done":
            assert ev["action_id"] == pending
            pending = None
    assert pending is None


def test_every_event_is_documented():
    doc = (ROOT / "contracts/ws_events.md").read_text()
    for t in list(ws_events.AGENT_EVENTS) + list(ws_events.APP_EVENTS):
        assert f"### {t}" in doc, f"{t} missing from ws_events.md"


def test_audio_chunk_size():
    assert ws_events.MIC_CHUNK_BYTES == 1280
