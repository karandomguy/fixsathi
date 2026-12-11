"""Supervisor API for Feature F (senior engineer page). Owner: Bodke.

Karan: mount it in backend/main.py with one line:
    from backend.actions.supervisor_api import router as supervisor_router
    app.include_router(supervisor_router)

Until then, run it alone for building F:
    uvicorn backend.actions.dev_server:app --port 8081
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .db import connect

router = APIRouter(prefix="/supervisor", tags=["supervisor"])


def list_escalations(limit: int = 50, job_id: str | None = None) -> list[dict]:
    """Newest first. With job_id, only that job's (the split-screen demo shows one visitor's job)."""
    where, args = ("WHERE e.job_id = %s", (job_id, limit)) if job_id else ("", (limit,))
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"""SELECT e.escalation_id, e.job_id, e.technician, e.reason, e.summary, e.status,
                       e.created_at, e.accepted_at, j.appliance, j.customer_area
                FROM escalations e JOIN job_cards j USING (job_id)
                {where} ORDER BY e.created_at DESC LIMIT %s""",
            args,
        )
        rows = cur.fetchall()
    for r in rows:
        r["created_at"] = r["created_at"].isoformat()
        r["accepted_at"] = r["accepted_at"].isoformat() if r["accepted_at"] else None
        r["mock"] = True
    return rows


def accept_escalation(escalation_id: str) -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """UPDATE escalations SET status = 'accepted', accepted_at = COALESCE(accepted_at, now())
               WHERE escalation_id = %s RETURNING escalation_id, job_id, status""",
            (escalation_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise KeyError(escalation_id)
    return {**row, "mock": True}


@router.get("/escalations")
def get_escalations(job_id: str | None = None) -> list[dict]:
    return list_escalations(job_id=job_id)


@router.post("/escalations/{escalation_id}/accept")
def post_accept(escalation_id: str) -> dict:
    try:
        return accept_escalation(escalation_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="escalation not found")
