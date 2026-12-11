"""Shared test setup. Tests always use the contract stubs unless a test plugs in tools itself:
the ACTIONS / SEARCH switches from a developer's .env or shell must never leak into them
(a local run with SEARCH=db once made agent tests wait forever on real Gemini calls)."""
import pytest


@pytest.fixture(autouse=True)
def _stub_switches(monkeypatch):
    monkeypatch.delenv("ACTIONS", raising=False)
    monkeypatch.delenv("SEARCH", raising=False)
    from backend.main import app
    app.state.parts = None
    yield
    app.state.parts = None
