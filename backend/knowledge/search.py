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


def _group(source_type: str, title: str, section: str) -> str:
    """Chunks that would crowd the top 3 with one document: a bulletin, or one long manual section.

    First real eval: the outdoor-fan bulletin's sections filled all three slots on most fan
    questions, and '8.2 Fan Motor Check (part 1/4/14)' did the same for winding questions.
    """
    import re
    if source_type == "bulletin":
        return "bulletin:" + title
    if source_type == "manual":
        return "manual:" + re.sub(r"\s*\(part \d+\)$", "", section)
    return f"{source_type}:{section}"


MIX_WINDOW = 0.08     # a manual or ticket chunk this close to the top score gets a guaranteed slot


def _pick(rows: list, top_k: int) -> list:
    """Top results with variety: the best manual chunk and the best past ticket each get a slot
    (if close to the top score), the rest by score, never two chunks of one document group.

    Second real eval: tickets restate the technician's words, so they outscored the manual's
    terse fault table, and the top 3 often had no manual entry at all (or no ticket at all).
    """
    distinct, seen = [], set()
    for r in rows:                                    # rows come best first
        g = _group(r[0], r[1], r[2])
        if g not in seen:
            seen.add(g)
            distinct.append(r)
    if not distinct:
        return []
    top = float(distinct[0][4])
    chosen = []
    for kind in ("manual", "ticket"):
        best = next((r for r in distinct if r[0] == kind), None)
        if best is not None and top - float(best[4]) <= MIX_WINDOW and len(chosen) < top_k:
            chosen.append(best)
    for r in distinct:
        if len(chosen) >= top_k:
            break
        if r not in chosen:
            chosen.append(r)
    return sorted(chosen, key=lambda r: -float(r[4]))


def search_knowledge(query: str, top_k: int = 3, url: str | None = None) -> SearchResult:
    """Search manuals, bulletins and past tickets. Works for Hinglish/Tanglish queries."""
    import numpy as np
    top_k = max(1, min(int(top_k or 3), 10))
    q = np.array(get_embedder().embed([query], "RETRIEVAL_QUERY")[0], dtype=np.float32)
    with connect(url) as conn:
        rows = conn.execute(
            "SELECT source_type, title, section, text, 1 - (embedding <=> %s) AS score "
            "FROM chunks ORDER BY embedding <=> %s LIMIT %s", (q, q, top_k * 6)).fetchall()
    picked = _pick(rows, top_k)
    chunks = [Chunk(source_type=r[0], title=r[1], section=r[2], text=r[3], score=round(float(r[4]), 4))
              for r in picked]
    return SearchResult(grounded=bool(chunks) and chunks[0]["score"] >= GROUNDED_THRESHOLD, chunks=chunks)
