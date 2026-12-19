"""Embeddings and the ChromaDB index of PIPEDA law chunks.

Build once with:  python -m app.rag.build_index
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from functools import lru_cache

import chromadb

from app.config import get_settings
from app.rag.knowledge import chunk_law, knowledge_hash

log = logging.getLogger(__name__)
LAW_COLLECTION = "pipeda_law"
TOKEN_RE = re.compile(r"[a-z0-9]+")
STOP = set(
    "a an and are as at be by for from has have in is it its of on or that the this to was were will with "
    "we our us you your they their which who may can such any all not".split()
)


def tokenize(text: str) -> list[str]:
    toks = [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP]
    return [_stem(t) for t in toks]


def _stem(t: str) -> str:
    for suf in ("ations", "ation", "ings", "ing", "ies", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


class HashEmbedder:
    """Offline embedding: hashed unigrams and bigrams. No downloads, deterministic, good for tests."""

    name = "hash-512"

    def __init__(self, dim: int = 512):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dim
            toks = tokenize(text)
            feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
            for f in feats:
                h = int(hashlib.md5(f.encode()).hexdigest(), 16)
                vec[h % self.dim] += 1.0 if (h >> 64) & 1 else -1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class SentenceTransformerEmbedder:
    """IBM Granite embedding model (or any sentence-transformers model)."""

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.name = model_name
        self.model = SentenceTransformer(model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, normalize_embeddings=True, batch_size=32).tolist()


@lru_cache
def get_embedder():
    s = get_settings()
    if s.embed_backend == "sentence_transformers":
        try:
            return SentenceTransformerEmbedder(s.embed_model)
        except Exception as exc:  # no network / package missing
            log.warning("Could not load %s (%s). Falling back to hash embeddings.", s.embed_model, exc)
    return HashEmbedder()


@lru_cache
def get_client() -> chromadb.ClientAPI:
    path = get_settings().resolve(get_settings().chroma_path)
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path), settings=chromadb.Settings(anonymized_telemetry=False))


def build_index(force: bool = False) -> dict:
    """Embed every law chunk into ChromaDB. Skips work when nothing changed."""
    client = get_client()
    embedder = get_embedder()
    version = f"{knowledge_hash()}|{embedder.name}"
    try:
        existing = client.get_collection(LAW_COLLECTION)
        if not force and (existing.metadata or {}).get("version") == version and existing.count() > 0:
            log.info("Law index is up to date (%s chunks)", existing.count())
            return {"status": "up_to_date", "chunks": existing.count(), "version": version}
        client.delete_collection(LAW_COLLECTION)
    except Exception:
        pass
    chunks = chunk_law()
    col = client.create_collection(LAW_COLLECTION, metadata={"version": version, "hnsw:space": "cosine"})
    col.add(
        ids=[c.id for c in chunks],
        documents=[c.text for c in chunks],
        metadatas=[c.metadata() for c in chunks],
        embeddings=embedder.embed([c.text for c in chunks]),
    )
    log.info("Built law index: %s chunks with %s", len(chunks), embedder.name)
    return {"status": "built", "chunks": len(chunks), "version": version}


def law_collection():
    client = get_client()
    try:
        col = client.get_collection(LAW_COLLECTION)
        if col.count() > 0:
            return col
    except Exception:
        pass
    build_index()
    return client.get_collection(LAW_COLLECTION)
