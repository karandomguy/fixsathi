"""FastAPI entry point. Owner: Karan."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()
_SCHEMA = Path(__file__).resolve().parents[1] / "contracts" / "schema.sql"

from backend.actions.demo_api import router as demo_router  # noqa: E402
from backend.actions.supervisor_api import router as supervisor_router  # noqa: E402
from backend.agent.bridge import Bridge  # noqa: E402

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="FixSathi")
app.include_router(supervisor_router)   # Feature F's console reads escalations here (card D)
app.include_router(demo_router)         # shared job timeline + one fresh demo job per visitor


@app.on_event("startup")
def _ensure_tables() -> None:
    """Tables added after the first deploy (CREATE ... IF NOT EXISTS, so safe on every start)."""
    if os.getenv("ACTIONS", "stub") != "db":
        return
    from backend.actions.db import connect
    sql = (_SCHEMA.read_text().split("CREATE TABLE IF NOT EXISTS messages", 1)[1])
    with connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS messages" + sql)

# The supervisor console and phone page may be served from another origin once deployed.
_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                       allow_headers=["*"])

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
    """Real tool code that replaces contract stubs.

    ACTIONS=db: Feature D's mock company systems on Postgres (run `python db/seed_db.py` first).
    SEARCH=db: Feature B's search over `chunks` (run `python scripts/ingest.py` first).
    Unset, the agent uses the contract stubs (tests rely on that).
    """
    if app.state.actions is not None:
        return app.state.actions
    acts = {}
    if os.getenv("ACTIONS", "stub") == "db":
        from backend.actions.tools import TOOLS as D_TOOLS
        acts.update(D_TOOLS)
    if os.getenv("SEARCH", "stub") == "db":
        from backend.knowledge.search import search_knowledge
        acts["search_knowledge"] = search_knowledge
    return acts


def _parts() -> dict:
    """The parts catalogue Gemini is told about. Filled from D's stock tables when ACTIONS=db."""
    if app.state.parts is None:
        app.state.parts = {}
        if os.getenv("ACTIONS", "stub") == "db":
            try:
                from backend.actions.db import connect
                with connect() as conn, conn.cursor() as cur:
                    cur.execute("SELECT DISTINCT part_code, part_name FROM parts_stock ORDER BY part_code")
                    app.state.parts = {r["part_code"]: r["part_name"] for r in cur.fetchall()}
            except Exception as e:  # noqa: BLE001  no seeds yet: Gemini just gets no catalogue
                logging.getLogger("fixsathi").warning("parts catalogue not loaded: %s", e)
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


# ---------------------------------------------------------------- built web pages (deployed image)
# One service serves everything from one HTTPS origin: no CORS, one link.
#   /             demo hub: start the split-screen demo or pick a role (frontend/app)
#   /demo/<job>   laptop split screen: technician phone + senior page on one shared job
#   /j/<job id>   technician phone page (frontend/app, built with base /)
#   /console/     senior engineer page (frontend/supervisor, built with base /console/)
_ROOT = Path(__file__).resolve().parents[1]
_APP = _ROOT / "frontend" / "app" / "dist"
_CONSOLE = _ROOT / "frontend" / "supervisor" / "dist"

if _CONSOLE.is_dir():
    app.mount("/console", StaticFiles(directory=_CONSOLE, html=True), name="console")

if _APP.is_dir():
    @app.get("/j/{job_id}", include_in_schema=False)
    def phone_page(job_id: str) -> FileResponse:
        return FileResponse(_APP / "index.html")

    @app.get("/demo/{job_id}", include_in_schema=False)
    def demo_page(job_id: str) -> FileResponse:
        return FileResponse(_APP / "index.html")

    @app.get("/", include_in_schema=False)
    def home() -> FileResponse:
        return FileResponse(_APP / "index.html")    # the app shows the hub at /

    app.mount("/", StaticFiles(directory=_APP), name="app")   # assets, mic-worklet.js, favicon
