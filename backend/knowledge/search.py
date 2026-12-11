"""search_knowledge (card B): the real version of the contract stub. Owner: Karan.

Same signature and return shape as contracts/tools.py. Sync on purpose: the agent runs it in a
worker thread, and the eval calls it directly.
"""
from __future__ import annotations

import os

from contracts.tools import GROUNDED_THRESHOLD, Chunk, SearchResult
from backend.knowledge.embed import Embedder, GeminiEmbedder

_embedder: Embedder | None = None


def set_embedder(e: Embedder) -> None:
    """Tests use FakeEmbedder; production builds GeminiEmbedder on first use."""
    global _embedder
    _embedder = e


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = GeminiEmbedder()
    return _embedder


def connect(url: str | None = None):
    import psycopg
    from pgvector.psycopg import register_vector
    conn = psycopg.connect(url or os.environ["DATABASE_URL"], autocommit=True)
    register_vector(conn)
    return conn


def search_knowledge(query: str, top_k: int = 3, url: str | None = None) -> SearchResult:
    """Search manuals, bulletins and past tickets. Works for Hinglish/Tanglish queries."""
    import numpy as np
    top_k = max(1, min(int(top_k or 3), 10))
    q = np.array(get_embedder().embed([query], "RETRIEVAL_QUERY")[0], dtype=np.float32)
    with connect(url) as conn:
        rows = conn.execute(
            "SELECT source_type, title, section, text, 1 - (embedding <=> %s) AS score "
            "FROM chunks ORDER BY embedding <=> %s LIMIT %s", (q, q, top_k)).fetchall()
    chunks = [Chunk(source_type=r[0], title=r[1], section=r[2], text=r[3], score=round(float(r[4]), 4))
              for r in rows]
    return SearchResult(grounded=bool(chunks) and chunks[0]["score"] >= GROUNDED_THRESHOLD, chunks=chunks)
