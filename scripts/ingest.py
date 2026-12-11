"""Load data/ into the `chunks` table with Gemini embeddings (card B). Owner: Karan.

Usage:
    python scripts/ingest.py --dry-run      # show the chunks, no embeddings, no database
    python scripts/ingest.py                # embed and replace everything in `chunks`

Reads data/*.pdf (manuals), data/bulletin*.md and data/tickets.jsonl (contracts/data_formats.md).
Re-running replaces the table, so it is safe after any data change.
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from backend.knowledge.chunking import load_all  # noqa: E402

load_dotenv(ROOT / ".env")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", default=str(ROOT / "data"))
    p.add_argument("--dry-run", action="store_true", help="print chunks only")
    p.add_argument("--fake-embeddings", action="store_true", help="tests only: no Gemini calls")
    a = p.parse_args()

    chunks = load_all(Path(a.data))
    if not chunks:
        sys.exit(f"No data found in {a.data} (expected *.pdf, bulletin*.md, tickets.jsonl)")
    counts = Counter(c.source_type for c in chunks)
    print(f"{len(chunks)} chunks: " + ", ".join(f"{n} {t}" for t, n in counts.items()))
    if a.dry_run:
        for c in chunks:
            print(f"- [{c.source_type}] {c.section} ({len(c.text)} chars): {c.text[:90]!r}")
        return

    import numpy as np
    from backend.knowledge.embed import FakeEmbedder, GeminiEmbedder
    from backend.knowledge.search import connect
    emb = FakeEmbedder() if a.fake_embeddings else GeminiEmbedder()
    t0 = time.perf_counter()
    vectors = []
    for i, c in enumerate(chunks, 1):
        # the section name goes into the embedded text: it carries the topic ("Outdoor fan ...")
        vectors.append(emb.embed([f"{c.title}\n{c.section}\n{c.text}"], "RETRIEVAL_DOCUMENT")[0])
        if i % 10 == 0 or i == len(chunks):
            print(f"  embedded {i}/{len(chunks)}")
    with connect() as conn, conn.transaction():
        conn.execute("DELETE FROM chunks")
        for c, v in zip(chunks, vectors):
            conn.execute("INSERT INTO chunks (source_type, title, section, text, embedding) "
                         "VALUES (%s, %s, %s, %s, %s)",
                         (c.source_type, c.title, c.section, c.text, np.array(v, dtype=np.float32)))
    print(f"Loaded {len(chunks)} chunks in {time.perf_counter() - t0:.0f} s. "
          "Set SEARCH=db in .env so the agent uses them.")


if __name__ == "__main__":
    main()
