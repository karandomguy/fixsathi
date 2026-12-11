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


KEYWORD_WEIGHT = 0.06   # tuned offline on the real vectors: stable 0.04-0.12 (scripts/dump_vectors.py)
CANDIDATES = 60
STOP = set("a an the is are and or of to in on for with but at by it this that hai hain ka ki ke ko se me "
           "mein par nahi na kya aur bhi raha rahi rahe ho tha jo pe la le irukku aana illa".split())
_corpus: dict = {}


def _tokens(s: str) -> list[str]:
    import re
    return [t for t in re.findall(r"[a-z]+|\d+(?:\.\d+)?", s.lower()) if t not in STOP and len(t) > 1]


def _keyword_stats(conn) -> dict:
    """Word statistics of all chunks (BM25 idf), cached until the chunk count changes."""
    import math
    from collections import Counter
    n = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    if _corpus.get("n") != n:
        docs = [_tokens(f"{sec} {sec} {text}") for sec, text in
                conn.execute("SELECT section, text FROM chunks").fetchall()]
        df = Counter(t for d in docs for t in set(d))
        _corpus.update(n=n, avg=sum(map(len, docs)) / max(1, n),
                       idf={t: math.log(1 + (n - k + 0.5) / (k + 0.5)) for t, k in df.items()})
    return _corpus


def _bm25(query_words: set[str], doc: str, stats: dict, k1: float = 1.2, b: float = 0.75) -> float:
    from collections import Counter
    words = _tokens(doc)
    tf, length = Counter(words), len(words)
    return sum(stats["idf"].get(w, 0) * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * length / stats["avg"]))
               for w in query_words if w in tf)


def _rank(query: str, rows: list, stats: dict) -> list:
    """[(row, hybrid score)] best first: cosine plus a small keyword (BM25) boost.

    Real eval: plain vector search 53% top-3 -> hybrid 61%; Hinglish questions keep English
    words ("outdoor fan", "capacitor") that the boost rewards.
    """
    qw = set(_tokens(query))
    kw = [_bm25(qw, f"{r[2]} {r[2]} {r[3]}", stats) for r in rows]
    top_kw = max(kw) or 1.0
    scored = [(r, float(r[4]) + KEYWORD_WEIGHT * k / top_kw) for r, k in zip(rows, kw)]
    return sorted(scored, key=lambda x: -x[1])


MANUAL_WINDOW = 0.08    # the best manual chunk gets a slot if this close to the top (stable 0.06-0.10)
MAX_TICKETS = 2         # synthetic tickets repeat each other; leave room for the manual and bulletin


def _pick(ranked: list, top_k: int) -> list:
    """Best first, one chunk per document group, the best manual chunk guaranteed a slot when close.

    Real eval: tickets restating the technician's words pushed the manual's fault-table row out of
    the top 3 for the core demo question; with this rule 66% top-3 (from 63%) and the row appears
    for 4 of 5 core outdoor-fan questions.
    """
    distinct, seen = [], set()
    for r, score in ranked:
        g = _group(r[0], r[1], r[2])
        if g not in seen:
            seen.add(g)
            distinct.append((r, score))
    if not distinct:
        return []
    chosen = []
    best_manual = next(((r, sc) for r, sc in distinct if r[0] == "manual"), None)
    if best_manual and distinct[0][1] - best_manual[1] <= MANUAL_WINDOW:
        chosen.append(best_manual)
    for r, sc in distinct:
        if len(chosen) == top_k:
            break
        if (r, sc) in chosen:
            continue
        if r[0] == "ticket" and sum(c[0][0] == "ticket" for c in chosen) >= MAX_TICKETS:
            continue
        chosen.append((r, sc))
    return [r for r, _ in sorted(chosen, key=lambda x: -x[1])]


def search_knowledge(query: str, top_k: int = 3, url: str | None = None) -> SearchResult:
    """Search manuals, bulletins and past tickets. Works for Hinglish/Tanglish queries."""
    import numpy as np
    top_k = max(1, min(int(top_k or 3), 10))
    import logging
    import time
    t0 = time.perf_counter()
    q = np.array(get_embedder().embed([query], "RETRIEVAL_QUERY")[0], dtype=np.float32)
    t1 = time.perf_counter()
    with connect(url) as conn:
        rows = conn.execute(
            "SELECT source_type, title, section, text, 1 - (embedding <=> %s) AS score "
            "FROM chunks ORDER BY embedding <=> %s LIMIT %s", (q, q, CANDIDATES)).fetchall()
        stats = _keyword_stats(conn)
    picked = _pick(_rank(query, rows, stats), top_k)
    logging.getLogger("fixsathi.search").info("search timing: embed %.0f ms, database + ranking %.0f ms",
                                              (t1 - t0) * 1000, (time.perf_counter() - t1) * 1000)
    chunks = [Chunk(source_type=r[0], title=r[1], section=r[2], text=r[3], score=round(float(r[4]), 4))
              for r in picked]
    # grounded uses the plain cosine score of the best chunk (the threshold was set on cosine)
    best = max((c["score"] for c in chunks), default=0.0)
    return SearchResult(grounded=best >= GROUNDED_THRESHOLD, chunks=chunks)
