"""Feature D: the 5 action tools on the mock Postgres systems. Owner: Bodke.

Signatures and return shapes are EXACTLY those in contracts/tools.py. Every response has
"mock": True. These functions do NOT write audit_log: the agent logs every tool call with
the technician's spoken yes (contracts/gates.md, section 5).

The read-back gate itself lives in the agent (backend/agent, Karan): these functions run
only after the gate has heard a yes. They do not check that themselves.
"""
from __future__ import annotations

from contracts.tools import (STEP_KINDS, Escalation, JobCard, PartsRequest, StockResult,  # noqa: F401
                             TestResult, verdict_for)

from .db import connect, next_id

JOB_STATUSES = {"open", "parts_ordered", "escalated", "closed"}
ESCALATION_REASONS = {"no_grounded_source", "asked_twice", "unclear_audio", "technician_request"}


def _job(cur, job_id: str) -> dict:
    cur.execute("SELECT * FROM job_cards WHERE job_id = %s", (job_id,))
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"unknown job_id {job_id!r}")
    return row


# ------------------------------------------------------------------ logged write

def record_test_result(job_id: str, test: str, value: float, unit: str, rated_value: float) -> TestResult:
    """LOGGED WRITE (no read-back). Save a reading and judge it with the shared verdict rule."""
    verdict = verdict_for(value, rated_value)
    with connect() as conn, conn.cursor() as cur:
        _job(cur, job_id)
        result_id = next_id(cur, "test_results", "result_id", "TR", 1)
        cur.execute(
            """INSERT INTO test_results (result_id, job_id, test, value, unit, rated_value, verdict)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (result_id, job_id, test, value, unit, rated_value, verdict),
        )
        out = TestResult(result_id=result_id, test=test, value=float(value), unit=unit,
                         rated_value=float(rated_value), verdict=verdict, mock=True)
    return out


# ------------------------------------------------------------------------- read

def check_part_stock(part_code: str, location: str) -> StockResult:
    """READ. A van in the job's area first, then the nearest warehouse with stock.

    `location` is the job's area (the agent passes the job's customer_area). Order: a van in
    that area, a warehouse in that area, then the warehouse with the smallest
    distance_hint_km. If nothing is in stock anywhere, quantity is 0.
    """
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT * FROM parts_stock
               WHERE part_code = %s AND quantity > 0
                 AND (location_type = 'warehouse' OR lower(area) = lower(%s))
               ORDER BY
                 CASE WHEN location_type = 'van' THEN 0
                      WHEN lower(area) = lower(%s) THEN 1
                      ELSE 2 END,
                 distance_hint_km""",
            (part_code, location, location),
        )
        r = cur.fetchone()
        if r:
            return StockResult(part_code=r["part_code"], part_name=r["part_name"], quantity=r["quantity"],
                               location_type=r["location_type"], location=r["location"],
                               distance_km=0.0 if r["location_type"] == "van" else float(r["distance_hint_km"]),
                               mock=True)

        cur.execute("SELECT part_name FROM parts_stock WHERE part_code = %s LIMIT 1", (part_code,))
        known = cur.fetchone()
        return StockResult(part_code=part_code, part_name=known["part_name"] if known else "unknown part",
                           quantity=0, location_type="warehouse", location="not in stock",
                           distance_km=0.0, mock=True)


# ----------------------------------------------------------------- gated writes

def create_parts_request(job_id: str, part_code: str, quantity: int, source_location: str) -> PartsRequest:
    """GATED WRITE. Raise a parts request and reserve the stock at the source location."""
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    with connect() as conn, conn.cursor() as cur:
        _job(cur, job_id)
        request_id = next_id(cur, "parts_requests", "request_id", "PR", 1042)
        cur.execute(
            """INSERT INTO parts_requests (request_id, job_id, part_code, quantity, source_location)
               VALUES (%s, %s, %s, %s, %s)""",
            (request_id, job_id, part_code, quantity, source_location),
        )
        cur.execute(
            """UPDATE parts_stock SET quantity = GREATEST(quantity - %s, 0)
               WHERE part_code = %s AND location = %s""",
            (quantity, part_code, source_location),
        )
        out = PartsRequest(request_id=request_id, job_id=job_id, part_code=part_code, quantity=quantity,
                           source_location=source_location, status="raised", mock=True)
    return out


def update_job_card(job_id: str, diagnosis: str, status: str, notes: str = "") -> JobCard:
    """GATED WRITE. Set diagnosis, status and notes on the job card."""
    if status not in JOB_STATUSES:
        raise ValueError(f"status must be one of {sorted(JOB_STATUSES)}")
    with connect() as conn, conn.cursor() as cur:
        _job(cur, job_id)
        cur.execute(
            """UPDATE job_cards SET diagnosis = %s, status = %s, notes = %s, updated_at = now()
               WHERE job_id = %s""",
            (diagnosis, status, notes, job_id),
        )
        out = JobCard(job_id=job_id, diagnosis=diagnosis, status=status, notes=notes, mock=True)
    return out


def escalate_to_senior(job_id: str, summary: str, reason: str) -> Escalation:
    """GATED WRITE. Put the job in the senior engineer's queue (the supervisor page)."""
    if reason not in ESCALATION_REASONS:
        raise ValueError(f"reason must be one of {sorted(ESCALATION_REASONS)}")
    with connect() as conn, conn.cursor() as cur:
        job = _job(cur, job_id)
        escalation_id = next_id(cur, "escalations", "escalation_id", "E", 311)
        cur.execute(
            """INSERT INTO escalations (escalation_id, job_id, technician, reason, summary)
               VALUES (%s, %s, %s, %s, %s)""",
            (escalation_id, job_id, job["technician"], reason, summary),
        )
        out = Escalation(escalation_id=escalation_id, job_id=job_id, status="new", mock=True)
    return out


# Same keys as contracts.tools.STUBS, for the agent's tool loop (integration task 1).
TOOLS = {
    "record_test_result": record_test_result,
    "check_part_stock": check_part_stock,
    "create_parts_request": create_parts_request,
    "update_job_card": update_job_card,
    "escalate_to_senior": escalate_to_senior,
}
