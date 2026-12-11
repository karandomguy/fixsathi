"""Shared job timeline and per-visitor demo jobs.

GET  /jobs/{job_id}/timeline  the job's chat history: what the technician and FixSathi said,
                              plus test results, part orders and escalations (with the senior's
                              accept), in time order. The phone and the split-screen demo poll it.
POST /demo/jobs               a fresh copy of the demo job card for one visitor, so every judge
                              starts clean and two judges never share a job.
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException

from .db import connect

router = APIRouter(tags=["demo"])

DEMO_TEMPLATE_JOB = "4821"
TIMELINE_LIMIT = 200
JOB_COPY_FIELDS = ("technician", "customer_area", "appliance", "model", "unit_type", "refrigerant",
                   "brand", "complaint", "error_code")


def _iso(row: dict, key: str) -> None:
    if row.get(key) is not None:
        row[key] = row[key].isoformat()


def job_timeline(job_id: str) -> list[dict]:
    """Every item of one job, oldest first. Each has `kind`, `at` (ISO time) and its own fields."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM job_cards WHERE job_id = %s", (job_id,))
        if cur.fetchone() is None:
            raise KeyError(job_id)
        cur.execute("""SELECT 'message' AS kind, created_at AS at, id AS seq, speaker, text
                       FROM messages WHERE job_id = %s ORDER BY id DESC LIMIT %s""", (job_id, TIMELINE_LIMIT))
        items = cur.fetchall()
        cur.execute("""SELECT 'test' AS kind, created_at AS at, result_id, test, value, unit, rated_value, verdict
                       FROM test_results WHERE job_id = %s""", (job_id,))
        items += cur.fetchall()
        cur.execute("""SELECT 'part' AS kind, r.created_at AS at, r.request_id, r.part_code, r.quantity,
                              r.source_location, COALESCE(s.part_name, r.part_code) AS part_name
                       FROM parts_requests r
                       LEFT JOIN (SELECT DISTINCT part_code, part_name FROM parts_stock) s USING (part_code)
                       WHERE r.job_id = %s""", (job_id,))
        items += cur.fetchall()
        cur.execute("""SELECT escalation_id, technician, reason, summary, status, created_at, accepted_at
                       FROM escalations WHERE job_id = %s""", (job_id,))
        for e in cur.fetchall():
            items.append({"kind": "escalation", "at": e["created_at"], "escalation_id": e["escalation_id"],
                          "reason": e["reason"], "summary": e["summary"]})
            if e["accepted_at"] is not None:
                items.append({"kind": "escalation_accepted", "at": e["accepted_at"],
                              "escalation_id": e["escalation_id"], "technician": e["technician"]})
    # same instant: a message before the event it caused; stable within a kind
    order = {"message": 0, "test": 1, "part": 2, "escalation": 3, "escalation_accepted": 4}
    items.sort(key=lambda r: (r["at"], order[r["kind"]], r.get("seq", 0)))
    for r in items:
        _iso(r, "at")
        r.pop("seq", None)
        r["mock"] = r["kind"] != "message"
    return items


def create_demo_job(template: str = DEMO_TEMPLATE_JOB) -> dict:
    """Copy the demo job card under a new short id, and top up the demo van so orders work."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {', '.join(JOB_COPY_FIELDS)} FROM job_cards WHERE job_id = %s", (template,))
        src = cur.fetchone()
        if src is None:
            raise KeyError(template)
        for _ in range(20):
            job_id = f"{template}-{secrets.token_hex(2)}"
            cur.execute("SELECT 1 FROM job_cards WHERE job_id = %s", (job_id,))
            if cur.fetchone() is None:
                break
        else:
            raise RuntimeError("could not pick a free demo job id")
        cur.execute(
            f"INSERT INTO job_cards (job_id, {', '.join(JOB_COPY_FIELDS)}) "
            f"VALUES (%s, {', '.join(['%s'] * len(JOB_COPY_FIELDS))})",
            (job_id, *[src[f] for f in JOB_COPY_FIELDS]),
        )
        # every visitor's demo needs the capacitor on the van (mock stock, so this is fair)
        cur.execute("UPDATE parts_stock SET quantity = GREATEST(quantity, 2) "
                    "WHERE location_type = 'van' AND technician = %s", (src["technician"],))
    return {"job_id": job_id, "technician": src["technician"], "customer_area": src["customer_area"],
            "appliance": src["appliance"], "mock": True}


@router.get("/jobs/{job_id}/timeline")
def get_timeline(job_id: str) -> list[dict]:
    try:
        return job_timeline(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="job not found")


@router.post("/demo/jobs")
def post_demo_job() -> dict:
    try:
        return create_demo_job()
    except KeyError:
        raise HTTPException(status_code=503, detail="demo job card is missing; run db/seed_db.py")
