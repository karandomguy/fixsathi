"""Demo jobs, the shared job timeline and the per-job supervisor list (needs Postgres, like D's tests)."""
import pytest
from fastapi.testclient import TestClient

from backend.actions import demo_api, supervisor_api, tools as d
from backend.actions.db import connect
from backend.main import app
from db.seed_db import seed


@pytest.fixture(autouse=True)
def fresh_db():
    seed()
    yield


def _say(job_id: str, speaker: str, text: str) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO messages (job_id, session_id, speaker, text) VALUES (%s, 's_t', %s, %s)",
                    (job_id, speaker, text))


def test_demo_job_is_a_fresh_copy_with_van_stock():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE parts_stock SET quantity = 0 WHERE location = 'Van: Ravi'")
    a, b = demo_api.create_demo_job(), demo_api.create_demo_job()
    assert a["job_id"] != b["job_id"] and a["job_id"].startswith("4821-")
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM job_cards WHERE job_id = %s", (a["job_id"],))
        job = cur.fetchone()
        cur.execute("SELECT quantity FROM parts_stock WHERE location = 'Van: Ravi' AND part_code = 'CAP-2.5'")
        van = cur.fetchone()
    assert job["technician"] == "Ravi" and job["status"] == "open" and job["diagnosis"] == ""
    assert van["quantity"] >= 2
    assert demo_api.job_timeline(a["job_id"]) == []


def test_timeline_merges_chat_tests_parts_and_the_senior_accept_in_order():
    job = demo_api.create_demo_job()["job_id"]
    _say(job, "technician", "capacitor ka reading 0.3 aa raha hai")
    d.record_test_result(job, "fan_capacitor", 0.3, "uF", 2.5)
    _say(job, "technician", "haan")
    d.create_parts_request(job, "CAP-2.5", 1, "Van: Ravi")
    esc = d.escalate_to_senior(job, "Compressor trips after 2 min", "technician_request")
    supervisor_api.accept_escalation(esc["escalation_id"])
    kinds = [i["kind"] for i in demo_api.job_timeline(job)]
    assert kinds == ["message", "test", "message", "part", "escalation", "escalation_accepted"]
    items = demo_api.job_timeline(job)
    assert items[1]["verdict"] == "FAIL" and items[3]["part_name"].startswith("Fan capacitor")
    assert items[5]["technician"] == "Ravi" and items[0]["mock"] is False and items[1]["mock"] is True


def test_timeline_is_per_job_and_404_for_unknown():
    a, b = demo_api.create_demo_job()["job_id"], demo_api.create_demo_job()["job_id"]
    _say(a, "agent", "Pehle capacitor check karo")
    assert len(demo_api.job_timeline(a)) == 1 and demo_api.job_timeline(b) == []
    client = TestClient(app)
    assert client.get("/jobs/nope/timeline").status_code == 404
    assert client.get(f"/jobs/{a}/timeline").json()[0]["text"] == "Pehle capacitor check karo"


def test_supervisor_list_can_show_one_job():
    a, b = demo_api.create_demo_job()["job_id"], demo_api.create_demo_job()["job_id"]
    d.escalate_to_senior(a, "x", "technician_request")
    d.escalate_to_senior(b, "y", "technician_request")
    client = TestClient(app)
    only_a = client.get("/supervisor/escalations", params={"job_id": a}).json()
    assert [r["job_id"] for r in only_a] == [a]
    assert len(client.get("/supervisor/escalations").json()) == 2


def test_post_demo_job_route():
    r = TestClient(app).post("/demo/jobs")
    assert r.status_code == 200 and r.json()["job_id"].startswith("4821-")
