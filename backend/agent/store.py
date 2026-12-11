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
    async def get_state(self, session_id: str) -> dict: ...
    async def set_safety_sent(self, session_id: str) -> None: ...
    async def set_pending(self, session_id: str, action: dict | None, unclear_count: int = 0) -> None: ...
    async def audit(self, session_id: str, job_id: str, tool: str, params: dict, result: dict,
                    confirmed_by_voice: bool, transcript: str | None) -> None: ...
    async def has_failed_test(self, session_id: str) -> bool: ...
    async def record_turn(self, session_id: str, turn_id: int, row: dict) -> None: ...
    async def turn_rows(self, session_id: str | None = None) -> list[dict]: ...
    async def add_message(self, session_id: str, job_id: str, speaker: str, text: str) -> None: ...
    async def accepted_escalations(self, job_id: str) -> set[str]: ...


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

    async def get_state(self, session_id: str) -> dict:
        async with await self._conn() as c:
            cur = await c.execute("SELECT safety_sent, pending_action, unclear_count FROM sessions "
                                  "WHERE session_id = %s", (session_id,))
            row = await cur.fetchone()
        if row is None:
            return {"safety_sent": False, "pending_action": None, "unclear_count": 0}
        return {"safety_sent": row[0], "pending_action": row[1], "unclear_count": row[2]}

    async def set_safety_sent(self, session_id: str) -> None:
        async with await self._conn() as c:
            await c.execute("UPDATE sessions SET safety_sent = true, updated_at = now() WHERE session_id = %s",
                            (session_id,))

    async def set_pending(self, session_id: str, action: dict | None, unclear_count: int = 0) -> None:
        from psycopg.types.json import Jsonb
        async with await self._conn() as c:
            await c.execute("UPDATE sessions SET pending_action = %s, unclear_count = %s, updated_at = now() "
                            "WHERE session_id = %s", (None if action is None else Jsonb(action), unclear_count,
                                                      session_id))

    async def audit(self, session_id: str, job_id: str, tool: str, params: dict, result: dict,
                    confirmed_by_voice: bool, transcript: str | None) -> None:
        from psycopg.types.json import Jsonb
        async with await self._conn() as c:
            await c.execute("INSERT INTO audit_log (session_id, job_id, tool, params, result, confirmed_by_voice, "
                            "confirming_transcript) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                            (session_id, job_id, tool, Jsonb(params), Jsonb(result), confirmed_by_voice, transcript))

    async def has_failed_test(self, session_id: str) -> bool:
        async with await self._conn() as c:
            cur = await c.execute("SELECT 1 FROM audit_log WHERE session_id = %s AND tool = 'record_test_result' "
                                  "AND result->>'verdict' = 'FAIL' LIMIT 1", (session_id,))
            return await cur.fetchone() is not None

    async def record_turn(self, session_id: str, turn_id: int, row: dict) -> None:
        from psycopg.types.json import Jsonb
        async with await self._conn() as c:
            await c.execute("INSERT INTO turns (session_id, turn_id, first_audio_ms, start_source, had_tool_call, "
                            "tools) VALUES (%s, %s, %s, %s, %s, %s)",
                            (session_id, turn_id, row["first_audio_ms"], row["start_source"], row["had_tool_call"],
                             Jsonb(row["tools"])))

    async def turn_rows(self, session_id: str | None = None) -> list[dict]:
        q = "SELECT session_id, turn_id, first_audio_ms, start_source, had_tool_call, tools FROM turns"
        async with await self._conn() as c:
            cur = await (c.execute(q + " WHERE session_id = %s ORDER BY id", (session_id,)) if session_id
                         else c.execute(q + " ORDER BY id"))
            rows = await cur.fetchall()
        keys = ("session_id", "turn_id", "first_audio_ms", "start_source", "had_tool_call", "tools")
        return [dict(zip(keys, r)) for r in rows]

    async def add_message(self, session_id: str, job_id: str, speaker: str, text: str) -> None:
        async with await self._conn() as c:
            await c.execute("INSERT INTO messages (job_id, session_id, speaker, text) VALUES (%s, %s, %s, %s)",
                            (job_id, session_id, speaker, text))

    async def accepted_escalations(self, job_id: str) -> set[str]:
        async with await self._conn() as c:
            cur = await c.execute("SELECT escalation_id FROM escalations WHERE job_id = %s AND status = 'accepted'",
                                  (job_id,))
            return {r[0] for r in await cur.fetchall()}


class MemoryStore:
    """Same behaviour as PgStore, for tests only."""

    def __init__(self, jobs: dict[str, dict]) -> None:
        self.jobs = jobs
        self.sessions: dict[str, dict] = {}
        self.audit_log: list[dict] = []
        self.turns: list[dict] = []
        self.messages: list[dict] = []
        self.accepted: dict[str, set[str]] = {}     # job_id -> accepted escalation ids (tests set it)

    async def get_job(self, job_id: str) -> dict | None:
        job = self.jobs.get(job_id)
        return None if job is None else {**json.loads(json.dumps(job)), "mock": True}

    async def create_session(self, session_id: str, job_id: str) -> None:
        self.sessions[session_id] = {"job_id": job_id, "resume_handle": None, "turn_counter": 0,
                                     "safety_sent": False, "pending_action": None, "unclear_count": 0}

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

    async def get_state(self, session_id: str) -> dict:
        s = self.sessions[session_id]
        return {"safety_sent": s["safety_sent"], "pending_action": s["pending_action"],
                "unclear_count": s["unclear_count"]}

    async def set_safety_sent(self, session_id: str) -> None:
        self.sessions[session_id]["safety_sent"] = True

    async def set_pending(self, session_id: str, action: dict | None, unclear_count: int = 0) -> None:
        self.sessions[session_id].update(pending_action=action, unclear_count=unclear_count)

    async def audit(self, session_id: str, job_id: str, tool: str, params: dict, result: dict,
                    confirmed_by_voice: bool, transcript: str | None) -> None:
        self.audit_log.append({"session_id": session_id, "job_id": job_id, "tool": tool, "params": params,
                               "result": result, "confirmed_by_voice": confirmed_by_voice,
                               "confirming_transcript": transcript})

    async def has_failed_test(self, session_id: str) -> bool:
        return any(a["session_id"] == session_id and a["tool"] == "record_test_result"
                   and a["result"].get("verdict") == "FAIL" for a in self.audit_log)

    async def record_turn(self, session_id: str, turn_id: int, row: dict) -> None:
        self.turns.append({"session_id": session_id, "turn_id": turn_id, **row})

    async def turn_rows(self, session_id: str | None = None) -> list[dict]:
        return [t for t in self.turns if session_id is None or t["session_id"] == session_id]

    async def add_message(self, session_id: str, job_id: str, speaker: str, text: str) -> None:
        self.messages.append({"session_id": session_id, "job_id": job_id, "speaker": speaker, "text": text})

    async def accepted_escalations(self, job_id: str) -> set[str]:
        return set(self.accepted.get(job_id, set()))
