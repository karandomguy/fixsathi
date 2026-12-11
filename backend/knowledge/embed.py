"""Embeddings for card B. Owner: Karan.

gemini-embedding-001 is multilingual, so a Hinglish or Tanglish question lands near the English
manual text. Vectors are cut to 768 numbers (the `chunks` table size) and normalised, which
the model needs for cosine similarity at a reduced size.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol

DIM = 768
MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")


class Embedder(Protocol):
    def embed(self, texts: list[str], task: str) -> list[list[float]]:
        """task: RETRIEVAL_DOCUMENT for chunks, RETRIEVAL_QUERY for questions."""


def normalise(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class GeminiEmbedder:
    def __init__(self) -> None:
        from google import genai
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        if not project:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT is not set (see docs/gcp_setup.md)")
        self.client = genai.Client(vertexai=True, project=project,
                                   location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"))

    def embed(self, texts: list[str], task: str) -> list[list[float]]:
        from google.genai import types
        out = []
        for t in texts:            # one text per call: the model's batch limit on Vertex AI
            r = self.client.models.embed_content(
                model=MODEL, contents=[t],
                config=types.EmbedContentConfig(task_type=task, output_dimensionality=DIM))
            out.append(normalise(list(r.embeddings[0].values)))
        return out


class FakeEmbedder:
    """Deterministic word-hash vectors for tests: same words -> similar vectors. No network."""

    def embed(self, texts: list[str], task: str) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * DIM
            for w in re.findall(r"\w+", t.lower()):
                h = int(hashlib.md5(w.encode()).hexdigest(), 16)
                v[h % DIM] += 1.0
            out.append(normalise(v))
        return out
