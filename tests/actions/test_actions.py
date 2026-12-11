"""Feature D tests: the 5 action tools and the supervisor API on freshly seeded data.

Needs Postgres with contracts/schema.sql loaded (`docker compose up -d db`, or CI's service).
Each test reseeds the mock tables first.
"""
import inspect

import pytest

from backend.actions import supervisor_api, tools as d
from backend.actions.db import audit_context, connect
from contracts import tools as contract
from db.seed_db import seed


@pytest.fixture(autouse=True)
def fresh_db():
    seed()
    yield


def _audit_rows():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM audit_log ORDER BY id")
        return cur.fetchall()


def test_signatures_match_the_contract():
    for name, fn in d.TOOLS.items():
        assert inspect.signature(fn).parameters.keys() == inspect.signature(contract.STUBS[name]).parameters.keys(), name


def test_record_test_result_fail_and_pass_use_shared_rule():
    fail = d.record_test_result("4821", "fan_capacitor", 0.3, "uF", 2.5)
    ok = d.record_test_result("4821", "fan_motor_winding", 118, "ohm", 115)
    assert fail["verdict"] == "FAIL" and ok["verdict"] == "PASS"
    assert set(fail) == set(contract.TestResult.__annotations__)
    assert fail["mock"] is True and fail["result_id"] != ok["result_id"]
    assert [r["tool"] for r in _audit_rows()] == ["record_test_result"] * 2


def test_stock_check_returns_the_technicians_van_first():
    with audit_context(session_id="s_t", job_id="4821"):
        res = d.check_part_stock("CAP-2.5", "HSR Layout")
    assert res["location_type"] == "van" and res["location"] == "Van: Ravi"
    assert res["quantity"] == 2 and res["distance_km"] == 0.0 and res["mock"] is True
    assert set(res) == set(contract.StockResult.__annotations__)


def test_stock_check_without_job_uses_van_in_area_then_warehouse():
    assert d.check_part_stock("CAP-2.5", "HSR Layout")["location"] == "Van: Ravi"
    res = d.check_part_stock("FM-15", "HSR Layout")
    assert res["location_type"] == "warehouse" and res["location"] == "Koramangala service centre"


def test_stock_check_skips_empty_locations_and_reports_zero():
    with audit_context(job_id="4823"):  # Suresh's van has 0 x CAP-2.5
        assert d.check_part_stock("CAP-2.5", "Koramangala")["location"] == "Koramangala service centre"
    assert d.check_part_stock("NOPE-1", "HSR Layout")["quantity"] == 0


def test_parts_request_reserves_stock_and_logs_confirmation():
    with audit_context(session_id="s_t", job_id="4821", confirmed_by_voice=True, confirming_transcript="haan"):
        req = d.create_parts_request("4821", "CAP-2.5", 1, "Van: Ravi")
        assert d.check_part_stock("CAP-2.5", "HSR Layout")["quantity"] == 1
    assert req["status"] == "raised" and req["mock"] is True and req["request_id"].startswith("PR-")
    assert set(req) == set(contract.PartsRequest.__annotations__)
    row = _audit_rows()[-1]
    assert row["tool"] == "create_parts_request" and row["confirmed_by_voice"] is True
    assert row["confirming_transcript"] == "haan" and row["session_id"] == "s_t"


def test_update_job_card():
    card = d.update_job_card("4821", "Fan capacitor failed (0.3 uF vs 2.5 uF)", "parts_ordered", "CAP-2.5 from van")
    assert card == {"job_id": "4821", "diagnosis": "Fan capacitor failed (0.3 uF vs 2.5 uF)",
                    "status": "parts_ordered", "notes": "CAP-2.5 from van", "mock": True}
    with pytest.raises(ValueError):
        d.update_job_card("4821", "x", "done")
    with pytest.raises(ValueError):
        d.update_job_card("9999", "x", "open")


def test_escalation_shows_on_supervisor_api_and_can_be_accepted():
    esc = d.escalate_to_senior("4821", "1.5T split; compressor trips; capacitor and winding OK", "no_grounded_source")
    assert esc["status"] == "new" and esc["mock"] is True
    listed = supervisor_api.get_escalations()
    assert listed[0]["escalation_id"] == esc["escalation_id"] and listed[0]["technician"] == "Ravi"
    accepted = supervisor_api.post_accept(esc["escalation_id"])
    assert accepted["status"] == "accepted"
    assert supervisor_api.get_escalations()[0]["accepted_at"] is not None
    with pytest.raises(Exception):
        supervisor_api.post_accept("E-0")
    with pytest.raises(ValueError):
        d.escalate_to_senior("4821", "s", "bored")


def test_every_write_is_audited():
    d.record_test_result("4821", "fan_capacitor", 0.3, "uF", 2.5)
    d.create_parts_request("4821", "CAP-2.5", 1, "Van: Ravi")
    d.update_job_card("4821", "Fan capacitor failed", "parts_ordered")
    d.escalate_to_senior("4821", "summary", "technician_request")
    d.check_part_stock("CAP-2.5", "HSR Layout")  # a read: not audited
    assert [r["tool"] for r in _audit_rows()] == [
        "record_test_result", "create_parts_request", "update_job_card", "escalate_to_senior"]
