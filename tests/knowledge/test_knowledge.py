"""Card B: chunking, search shape and the grounded flag (fake embeddings, real pgvector if available)."""
from __future__ import annotations

import json
import os

import pytest

from backend.knowledge.chunking import (chunk_bulletin, chunk_manual_pages, chunk_tickets, is_heading,
                                        split_sections, windows)
from backend.knowledge.eval_text import hit, suggest_threshold

MANUAL_PAGES = [
    "Split Air Conditioner Service Manual\nModel ABC-18\n"
    "1. Safety Precautions\nAlways disconnect power before servicing. Discharge capacitors before touching.\n",
    "5.3 Troubleshooting: Outdoor fan does not run\n"
    "Condition: compressor runs but outdoor fan motor does not rotate.\n"
    "Step 1: Check the fan capacitor with a capacitance meter. Rated value 2.5 uF. Replace if out of range.\n"
    "Step 2: Measure fan motor winding resistance between terminals. Normal 100 to 130 ohm.\n"
    "Step 3: Check 230 V supply from the PCB relay to the fan motor.\n"
    "COMPRESSOR DOES NOT START\nCheck the compressor capacitor and the overload protector. "
    "Measure winding resistance C-R, C-S, R-S.\n",
]
BULLETIN = """# SB-07 Handling R32 refrigerant (synthetic)
## Before you start
R32 is mildly flammable. No flame, no spark, ventilate the room.
## Leak testing
Use an electronic leak detector. Never use a flame test.
"""
TICKET = {"ticket_id": "T-118", "appliance": "1.5 ton split AC", "unit_type": "fixed_speed", "brand": "Brand X",
          "error_code": "", "symptom": "Outdoor fan not running, compressor running",
          "tests_done": [{"test": "fan_capacitor", "value": 0.4, "unit": "uF", "rated_value": 2.5, "verdict": "FAIL"}],
          "root_cause": "Fan capacitor failed", "fix": "Replaced 2.5 uF fan capacitor", "parts": ["CAP-2.5"],
          "first_visit_fix": True}


def test_headings():
    assert is_heading("5.3 Troubleshooting: Outdoor fan does not run")
    assert is_heading("COMPRESSOR DOES NOT START")
    assert not is_heading("Step 1: Check the fan capacitor with a capacitance meter. Rated value 2.5 uF.")
    assert not is_heading("Always disconnect power before servicing.")
    assert not is_heading("230 V / 50 Hz / 1 Ph")
    assert not is_heading("5. Using the vacuum pump, evacuate the system for")     # a step, not a title
    assert is_heading("2.14 Leak detection methods") and is_heading("8. Check Procedures")


def test_manual_sections_keep_names_and_the_fan_flow_whole():
    chunks = chunk_manual_pages(MANUAL_PAGES, "ABC-18 service manual")
    names = [c.section for c in chunks]
    assert "5.3 Troubleshooting: Outdoor fan does not run" in names and "COMPRESSOR DOES NOT START" in names
    fan = next(c for c in chunks if c.section.startswith("5.3"))
    assert "Step 1" in fan.text and "Step 3" in fan.text            # the whole flow in one chunk


def test_long_sections_split_with_part_names():
    long = "Check this. " * 400
    chunks = chunk_manual_pages(["7. Electrical checks\n" + long], "M")
    assert len(chunks) > 1 and chunks[1].section == "7. Electrical checks (part 2)"
    assert all(len(c.text) <= 1600 for c in chunks)
    assert windows("short") == ["short"]


def test_bulletin_and_tickets():
    b = chunk_bulletin(BULLETIN)
    assert [c.section for c in b] == ["Before you start", "Leak testing"]
    assert b[0].title == "SB-07 Handling R32 refrigerant (synthetic)"
    [t] = chunk_tickets(json.dumps(TICKET))
    assert t.section == "T-118" and "synthetic" in t.title
    assert "fan_capacitor 0.4 uF vs 2.5 rated: FAIL" in t.text and "Root cause: Fan capacitor failed" in t.text
    with pytest.raises(ValueError):
        chunk_tickets("{not json")


def test_eval_helpers():
    assert hit("T-118", [{"section": "T-118"}])
    assert hit("7. Electrical checks", [{"section": "7. Electrical checks (part 2)"}])
    assert not hit("T-118", [{"section": "T-119"}])
    assert hit("Field maintenance: X|T-103", [{"section": "T-103"}])
    assert suggest_threshold([0.8] * 9 + [0.7], [0.4, 0.5]) == 0.65   # (10th pct 0.8 + max off 0.5) / 2


# ------------------------------------------------------------------ search on a real pgvector database
def db_url():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        return None
    try:
        from backend.knowledge.search import connect
        with connect(url) as c:
            c.execute("SELECT 1 FROM chunks LIMIT 1")
        return url
    except Exception:  # noqa: BLE001
        return None


@pytest.fixture()
def loaded_db():
    url = db_url()
    if not url:
        pytest.skip("no Postgres with pgvector and the schema (set TEST_DATABASE_URL)")
    import numpy as np
    from backend.knowledge import search
    from backend.knowledge.embed import FakeEmbedder
    search.set_embedder(FakeEmbedder())
    chunks = chunk_manual_pages(MANUAL_PAGES, "ABC-18") + chunk_bulletin(BULLETIN) + chunk_tickets(json.dumps(TICKET))
    emb = FakeEmbedder()
    with search.connect(url) as c, c.transaction():
        c.execute("DELETE FROM chunks")
        for ch in chunks:
            v = np.array(emb.embed([f"{ch.title}\n{ch.section}\n{ch.text}"], "RETRIEVAL_DOCUMENT")[0], dtype=np.float32)
            c.execute("INSERT INTO chunks (source_type, title, section, text, embedding) VALUES (%s,%s,%s,%s,%s)",
                      (ch.source_type, ch.title, ch.section, ch.text, v))
    yield url
    with search.connect(url) as c:
        c.execute("DELETE FROM chunks")


def test_search_returns_contract_shape_and_best_section_first(loaded_db):
    from backend.knowledge.search import search_knowledge
    r = search_knowledge("outdoor fan does not run, check fan capacitor", top_k=3, url=loaded_db)
    assert set(r) == {"grounded", "chunks"} and len(r["chunks"]) == 3
    assert set(r["chunks"][0]) == {"source_type", "title", "section", "text", "score"}
    assert r["chunks"][0]["section"].startswith("5.3 Troubleshooting")
    scores = [c["score"] for c in r["chunks"]]
    assert scores == sorted(scores, reverse=True)


def test_off_topic_is_not_grounded(loaded_db):
    from backend.knowledge.search import search_knowledge
    r = search_knowledge("mobile phone screen crack ho gaya", url=loaded_db)
    assert r["grounded"] is False


def test_one_chunk_per_bulletin_in_the_top_results(loaded_db):
    from backend.knowledge.search import search_knowledge
    r = search_knowledge("R32 flammable no flame leak detector", top_k=3, url=loaded_db)
    assert sum(1 for c in r["chunks"] if c["source_type"] == "bulletin") <= 1


def test_pick_reserves_the_best_manual_chunk_and_caps_tickets():
    from backend.knowledge.search import _pick
    rows = [(("ticket", "T", "T-112", "", 0.76), 0.79), (("bulletin", "SB", "Cause", "", 0.78), 0.78),
            (("ticket", "T", "T-108", "", 0.756), 0.77), (("ticket", "T", "T-118", "", 0.75), 0.765),
            (("manual", "M", "Field maintenance: Condenser (Outdoor) fan will not start", "", 0.725), 0.74)]
    picked = [r[2] for r in _pick(rows, 3)]
    assert "Field maintenance: Condenser (Outdoor) fan will not start" in picked
    assert sum(1 for r in _pick(rows, 3) if r[0] == "ticket") <= 2
