"""Stand-alone server for building Feature F before integration. Owner: Bodke.

    uvicorn backend.actions.dev_server:app --port 8081

Not used in production: there the router is mounted in backend/main.py (Karan).
"""
from fastapi import FastAPI

from .supervisor_api import router

app = FastAPI(title="FixSathi mock systems (dev)")
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "mock": True}
