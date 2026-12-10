"""FastAPI entry point. Owner: Karan. Feature A adds /ws/session here (card A1)."""
from fastapi import FastAPI

app = FastAPI(title="FixSathi")


@app.get("/health")
def health() -> dict:
    return {"ok": True}
