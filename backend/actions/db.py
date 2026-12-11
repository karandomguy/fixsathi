"""Database connection and audit context for Feature D (mock systems). Owner: Bodke."""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
from dataclasses import dataclass
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

DEFAULT_URL = "postgresql://fixsathi:fixsathi@localhost:5432/fixsathi"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def connect() -> psycopg.Connection:
    """A new connection that returns rows as dicts. Use it in a `with` block."""
    return psycopg.connect(database_url(), row_factory=dict_row)


@dataclass(frozen=True)
class AuditContext:
    """Who is calling the tools, for audit_log.

    The tool signatures are fixed by contracts/tools.py, so the agent (A2) passes the
    session and the read-back result through this context instead of extra arguments:

        with audit_context(session_id="s_01", job_id="4821",
                           confirmed_by_voice=True, confirming_transcript="haan"):
            create_parts_request("4821", "CAP-2.5", 1, "Van: Ravi")
    """
    session_id: str = "no-session"
    job_id: str | None = None
    confirmed_by_voice: bool = False
    confirming_transcript: str | None = None


_current: contextvars.ContextVar[AuditContext] = contextvars.ContextVar("audit", default=AuditContext())


@contextlib.contextmanager
def audit_context(**kwargs) -> Iterator[AuditContext]:
    token = _current.set(AuditContext(**kwargs))
    try:
        yield _current.get()
    finally:
        _current.reset(token)


def current_audit() -> AuditContext:
    return _current.get()


def write_audit(cur: psycopg.Cursor, tool: str, params: dict, result: dict, job_id: str | None) -> None:
    """Insert one audit_log row inside the caller's transaction."""
    ctx = current_audit()
    cur.execute(
        """INSERT INTO audit_log (session_id, job_id, tool, params, result,
                                  confirmed_by_voice, confirming_transcript)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (ctx.session_id, job_id or ctx.job_id, tool, json.dumps(params), json.dumps(result),
         ctx.confirmed_by_voice, ctx.confirming_transcript),
    )


def next_id(cur: psycopg.Cursor, table: str, column: str, prefix: str, start: int) -> str:
    """Next readable id like PR-1042. Fine for a single-user mock system."""
    cur.execute(
        f"SELECT {column} AS id FROM {table} WHERE {column} LIKE %s",  # table/column are constants
        (prefix + "-%",),
    )
    numbers = [int(r["id"].split("-", 1)[1]) for r in cur.fetchall() if r["id"].split("-", 1)[1].isdigit()]
    return f"{prefix}-{max(numbers, default=start - 1) + 1}"
