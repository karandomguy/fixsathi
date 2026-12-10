"""Contract tests. They protect the seams between Karan's and Bodke's features.

If one of these fails, someone changed a shape the other side depends on.
"""
import inspect
import json
from pathlib import Path

from contracts import tools, ws_events

ROOT = Path(__file__).resolve().parents[1]


def test_every_stub_has_a_declaration_and_matching_params():
    declared = {d["name"]: d for d in tools.DECLARATIONS}
    assert set(declared) == set(tools.STUBS) == tools.READ_TOOLS | tools.WRITE_TOOLS
    for name, fn in tools.STUBS.items():
        params = set(inspect.signature(fn).parameters)
        props = set(declared[name]["parameters"]["properties"])
        assert params == props, f"{name}: function params {params} != declared {props}"
        for req in declared[name]["parameters"]["required"]:
            assert req in params


def test_stub_return_shapes():
    chunks = tools.search_knowledge("E5 outdoor fan nahi chal raha", top_k=2)
    assert len(chunks) == 2
    assert set(chunks[0]) == {"source_type", "title", "section", "text", "score"}
    assert chunks[0]["source_type"] in ws_events.SOURCE_TYPES
    for name in ("check_part_stock", "create_parts_request", "update_job_card", "escalate_to_senior"):
        fn = tools.STUBS[name]
        args = {p: ("x" if p != "quantity" else 1) for p in inspect.signature(fn).parameters}
        if name == "escalate_to_senior":
            args["reason"] = "no_grounded_source"
        if name == "update_job_card":
            args["status"] = "parts_ordered"
        assert fn(**args)["mock"] is True


def test_demo_fixture_only_uses_contract_events():
    demo = json.loads((ROOT / "contracts/fixtures/demo_events.json").read_text())
    for item in demo["events"]:
        ev = item["event"]
        assert ev["type"] in ws_events.AGENT_EVENTS, ev["type"]
        assert ws_events.missing_keys(ev) == [], (ev["type"], ws_events.missing_keys(ev))


def test_every_agent_event_is_documented():
    doc = (ROOT / "contracts/ws_events.md").read_text()
    for t in list(ws_events.AGENT_EVENTS) + list(ws_events.APP_EVENTS):
        assert f"### {t}" in doc, f"{t} missing from ws_events.md"


def test_audio_chunk_size():
    assert ws_events.MIC_CHUNK_BYTES == 1280
