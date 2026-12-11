"""Database connection and id helper for Feature D (mock systems). Owner: Bodke."""
from __future__ import annotations

import os

import psycopg
from psycopg.rows import dict_row

DEFAULT_URL = "postgresql://fixsathi:fixsathi@localhost:5433/fixsathi"  # docker compose port (CLAUDE.md)


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def connect() -> psycopg.Connection:
    """A new connection that returns rows as dicts. Use it in a `with` block."""
    return psycopg.connect(database_url(), row_factory=dict_row)


def next_id(cur: psycopg.Cursor, table: str, column: str, prefix: str, start: int) -> str:
    """Next readable id like PR-1042. Fine for a single-user mock system."""
    cur.execute(
        f"SELECT {column} AS id FROM {table} WHERE {column} LIKE %s",  # table/column are constants
        (prefix + "-%",),
    )
    numbers = [int(r["id"].split("-", 1)[1]) for r in cur.fetchall() if r["id"].split("-", 1)[1].isdigit()]
    return f"{prefix}-{max(numbers, default=start - 1) + 1}"
