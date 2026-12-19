"""Retrieval: law chunks for a requirement (filtered by principle) and the matching document sections.

Modes:
  vector  - cosine similarity from the embedding model only
  hybrid  - 0.6 * vector + 0.4 * BM25 keyword score (min-max normalised within the candidates)
Every result carries its scores so the UI can show "why this chunk was picked".
"""

from __future__ import annotations

import logging
import math
import uuid
from collections import Counter
from dataclasses import asdict, dataclass

import chromadb

from app.config import get_settings
from app.rag.embed import get_embedder, law_collection, tokenize

log = logging.getLogger(__name__)
VECTOR_WEIGHT = 0.6


@dataclass
class Hit:
    id: str
    text: str
    score: float
    vector_score: float
    keyword_score: float
    citation: str = ""
    heading: str = ""
    page: int | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("score", "vector_score", "keyword_score"):
            d[k] = round(d[k], 4)
        return d


def bm25_scores(query: str, docs: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    q = tokenize(query)
    toks = [tokenize(d) for d in docs]
    if not docs or not q:
        return [0.0] * len(docs)
    avg = sum(len(t) for t in toks) / len(toks) or 1.0
    df = Counter(w for t in toks for w in set(t))
    n = len(docs)
    scores = []
    for t in toks:
        tf = Counter(t)
        s = 0.0
        for w in q:
            if w not in tf:
                continue
            idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
            s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(t) / avg))
        scores.append(s)
    return scores


def _normalise(xs: list[float]) -> list[float]:
    if not xs:
        return xs
    lo, hi = min(xs), max(xs)
    return [0.0 if hi == lo else (x - lo) / (hi - lo) for x in xs]


def _combine(query: str, texts: list[str], vec: list[float], mode: str) -> list[tuple[float, float]]:
    kw = bm25_scores(query, texts)
    if mode == "vector":
        return [(v, k) for v, k in zip(vec, kw)]
    kwn, vn = _normalise(kw), _normalise(vec)
    return [(VECTOR_WEIGHT * a + (1 - VECTOR_WEIGHT) * b, k) for a, b, k in zip(vn, kwn, kw)]


def retrieve_law(requirement: dict, k: int | None = None, mode: str | None = None) -> list[Hit]:
    """Top-k law chunks for a requirement, restricted to the requirement's principle."""
    s = get_settings()
    k = k or s.top_k_law
    mode = mode or s.retrieval_mode
    col = law_collection()
    query = f"{requirement['text']} {requirement.get('query', '')}"
    qvec = get_embedder().embed([query])[0]
    # Pull all candidates for the principle (a few dozen at most) so hybrid re-ranking sees them all.
    res = col.query(
        query_embeddings=[qvec], n_results=min(50, col.count()),
        where={"principle": requirement["principle"]},
        include=["documents", "metadatas", "distances"],
    )
    ids, docs, metas, dists = res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
    vec = [1.0 - d for d in dists]
    combined = _combine(query, docs, vec, mode)
    hits = [
        Hit(id=i, text=t, score=c[0], vector_score=v, keyword_score=c[1], citation=m.get("citation", ""))
        for i, t, m, v, c in zip(ids, docs, metas, vec, combined)
    ]
    hits.sort(key=lambda h: h.score, reverse=True)
    top = hits[:k]
    log.debug("law retrieval %s: %s", requirement["id"], [(h.id, round(h.score, 3)) for h in top])
    return top


class DocumentIndex:
    """A temporary, in-memory Chroma collection holding one uploaded document's sections."""

    _client: chromadb.ClientAPI | None = None

    def __init__(self, sections: list[dict]):
        if DocumentIndex._client is None:
            DocumentIndex._client = chromadb.EphemeralClient(
                settings=chromadb.Settings(anonymized_telemetry=False)
            )
        self.sections = {s["id"]: s for s in sections}
        self.name = f"doc_{uuid.uuid4().hex[:12]}"
        self.col = DocumentIndex._client.create_collection(self.name, metadata={"hnsw:space": "cosine"})
        texts = [self._text(s) for s in sections]
        if texts:
            self.col.add(
                ids=[s["id"] for s in sections],
                documents=texts,
                metadatas=[{"heading": s.get("heading") or "", "page": s.get("page") or 0} for s in sections],
                embeddings=get_embedder().embed(texts),
            )

    @staticmethod
    def _text(s: dict) -> str:
        return f"{s['heading']}\n{s['text']}" if s.get("heading") else s["text"]

    def search(self, requirement: dict, k: int | None = None, mode: str | None = None) -> list[Hit]:
        s = get_settings()
        k = k or s.top_k_doc
        mode = mode or s.retrieval_mode
        n = self.col.count()
        if n == 0:
            return []
        query = f"{requirement['text']} {requirement.get('query', '')}"
        res = self.col.query(
            query_embeddings=get_embedder().embed([query]), n_results=n,
            include=["documents", "metadatas", "distances"],
        )
        ids, docs, dists = res["ids"][0], res["documents"][0], res["distances"][0]
        vec = [1.0 - d for d in dists]
        combined = _combine(query, docs, vec, mode)
        hits = []
        for i, v, c in zip(ids, vec, combined):
            sec = self.sections[i]
            hits.append(Hit(id=i, text=sec["text"], score=c[0], vector_score=v, keyword_score=c[1],
                            heading=sec.get("heading") or "", page=sec.get("page")))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]

    def close(self) -> None:
        try:
            DocumentIndex._client.delete_collection(self.name)
        except Exception:
            pass
