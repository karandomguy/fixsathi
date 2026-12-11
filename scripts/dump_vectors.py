"""Export the real embeddings for offline search tuning (card B). Owner: Karan.

    python scripts/dump_vectors.py --out ~/workspace/fixsathi-vectors.npz

Writes every chunk (type, title, section, text, vector) and the Gemini query vectors of every
eval question and off-topic probe, so ranking ideas can be scored without more API calls.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from backend.knowledge.embed import GeminiEmbedder  # noqa: E402
from backend.knowledge.eval_text import OFF_TOPIC  # noqa: E402
from backend.knowledge.search import connect  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    a = p.parse_args()
    with connect() as conn:
        rows = conn.execute("SELECT source_type, title, section, text, embedding FROM chunks ORDER BY id").fetchall()
    questions = list(csv.DictReader((ROOT / "eval" / "questions.csv").open(encoding="utf-8")))
    texts = [q["text"] for q in questions] + OFF_TOPIC
    emb = GeminiEmbedder()
    qv = np.array(emb.embed(texts, "RETRIEVAL_QUERY"), dtype=np.float32)
    meta = {"chunks": [{"source_type": r[0], "title": r[1], "section": r[2], "text": r[3]} for r in rows],
            "questions": questions, "off_topic": OFF_TOPIC}
    def as_list(v):            # pgvector returns Vector, numpy arrays or lists depending on version
        return v.to_list() if hasattr(v, "to_list") else list(v)
    np.savez_compressed(Path(a.out).expanduser(),
                        chunk_vecs=np.array([as_list(r[4]) for r in rows], dtype=np.float32),
                        query_vecs=qv, meta=np.array(json.dumps(meta)))
    print(f"wrote {len(rows)} chunk vectors and {len(texts)} query vectors to {a.out}")


if __name__ == "__main__":
    main()
