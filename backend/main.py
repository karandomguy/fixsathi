"""FastAPI entry point. Owner: Karan."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket

load_dotenv()

from backend.agent.bridge import Bridge  # noqa: E402

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="FixSathi")

# Tests replace these with fakes; in production they are built on first use.
app.state.connector = None
app.state.store = None
app.state.actions = None            # real tool functions (B, D) plug in here at integration
app.state.confirm_timeout_s = None  # tests shorten the 30 s read-back timeout
app.state.parts = None              # part_code -> part_name, from the mock stock (ACTIONS=db)


def _store():
    if app.state.store is None:
        from backend.agent.store import PgStore
        app.state.store = PgStore()
    return app.state.store


def _deps():
    if app.state.connector is None:
        from backend.agent.live import GeminiConnector
        app.state.connector = GeminiConnector()
    return app.state.connector, _store()


def _actions() -> dict:
    """Real tool code that replaces contract stubs. SEARCH=db once scripts/ingest.py has run."""
    if app.state.actions is not None:
        return app.state.actions
    acts = {}
    if os.getenv("SEARCH", "stub") == "db":
        from backend.knowledge.search import search_knowledge
        acts["search_knowledge"] = search_knowledge
    return acts


def _parts() -> dict:
    """The parts catalogue Gemini is told about. Filled from D's stock tables when ACTIONS=db."""
    if app.state.parts is None:
        app.state.parts = {}
    return app.state.parts


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/metrics/latency")
async def metrics_latency(session_id: str | None = None) -> dict:
    """p50/p95 time to first reply audio, overall and split by tool use (contracts/latency.md)."""
    from backend.metrics.latency import summary
    return summary(await _store().turn_rows(session_id))


@app.websocket("/ws/session")
async def ws_session(ws: WebSocket) -> None:
    connector, store = _deps()
    await Bridge(ws, connector, store, _actions(), app.state.confirm_timeout_s, _parts()).run()
