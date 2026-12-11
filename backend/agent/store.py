"""Session state in the `sessions` table (card A1). Owner: Karan.

Nothing about a live session is kept only in memory, so a reconnect that lands on another
Cloud Run instance finds the same job, resume handle and turn counter.
"""
from __future__ import annotations

import json
import os
from typing import Protocol

JOB_FIELDS = ("job_id", "technician", "customer_area", "appliance", "model", "unit_type",
              "refrigerant", "brand", "complaint", "error_code", "status")


class Store(Protocol):
    async def get_job(self, job_id: str) -> dict | None: ...
    async def create_session(self, session_id: str, job_id: str) -> None: ...
    async def find_by_handle(self, handle: str) -> dict | None: ...
    async def save_handle(self, session_id: str, handle: str) -> None: ...
    async def next_turn(self, session_id: str) -> int: ...


class PgStore:
    """Postgres store. Opens a short connection per call (low traffic, safe across instances)."""

    def __init__(self, url: str | None = None) -> None:
        self.url = url or os.environ["DATABASE_URL"]

    async def _conn(self):
        import psycopg
        return await psycopg.AsyncConnection.connect(self.url, autocommit=True)

    async def get_job(self, job_id: str) -> dict | None:
        async with await self._conn() as c:
            cur = await c.execute(f"SELECT {', '.join(JOB_FIELDS)} FROM job_cards WHERE job_id = %s", (job_id,))
            row = await cur.fetchone()
        return None if row is None else {**dict(zip(JOB_FIELDS, row)), "mock": True}

    async def create_session(self, session_id: str, job_id: str) -> None:
        async with await self._conn() as c:
            await c.execute("INSERT INTO sessions (session_id, job_id) VALUES (%s, %s)", (session_id, job_id))

    async def find_by_handle(self, handle: str) -> dict | None:
        async with await self._conn() as c:
            cur = await c.execute("SELECT session_id, job_id FROM sessions WHERE resume_handle = %s", (handle,))
            row = await cur.fetchone()
        return None if row is None else {"session_id": row[0], "job_id": row[1]}

    async def save_handle(self, session_id: str, handle: str) -> None:
        async with await self._conn() as c:
            await c.execute("UPDATE sessions SET resume_handle = %s, updated_at = now() WHERE session_id = %s",
                            (handle, session_id))

    async def next_turn(self, session_id: str) -> int:
        async with await self._conn() as c:
            cur = await c.execute("UPDATE sessions SET turn_counter = turn_counter + 1, updated_at = now() "
                                  "WHERE session_id = %s RETURNING turn_counter", (session_id,))
            row = await cur.fetchone()
        return int(row[0]) if row else 0


class MemoryStore:
    """Same behaviour as PgStore, for tests only."""

    def __init__(self, jobs: dict[str, dict]) -> None:
        self.jobs = jobs
        self.sessions: dict[str, dict] = {}

    async def get_job(self, job_id: str) -> dict | None:
        job = self.jobs.get(job_id)
        return None if job is None else {**json.loads(json.dumps(job)), "mock": True}

    async def create_session(self, session_id: str, job_id: str) -> None:
        self.sessions[session_id] = {"job_id": job_id, "resume_handle": None, "turn_counter": 0}

    async def find_by_handle(self, handle: str) -> dict | None:
        for sid, s in self.sessions.items():
            if s["resume_handle"] == handle:
                return {"session_id": sid, "job_id": s["job_id"]}
        return None

    async def save_handle(self, session_id: str, handle: str) -> None:
        self.sessions[session_id]["resume_handle"] = handle

    async def next_turn(self, session_id: str) -> int:
        self.sessions[session_id]["turn_counter"] += 1
        return self.sessions[session_id]["turn_counter"]
