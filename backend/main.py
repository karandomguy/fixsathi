"""FastAPI entry point. Owner: Karan."""
from __future__ import annotations

import logging

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket

load_dotenv()

from backend.agent.bridge import Bridge  # noqa: E402

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="FixSathi")

# Tests replace these with fakes; in production they are built on first use.
app.state.connector = None
app.state.store = None


def _deps():
    if app.state.connector is None:
        from backend.agent.live import GeminiConnector
        app.state.connector = GeminiConnector()
    if app.state.store is None:
        from backend.agent.store import PgStore
        app.state.store = PgStore()
    return app.state.connector, app.state.store


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.websocket("/ws/session")
async def ws_session(ws: WebSocket) -> None:
    connector, store = _deps()
    await Bridge(ws, connector, store).run()
