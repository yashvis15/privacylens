"""Load the PIPEDA knowledge base and the checkable requirements, and chunk the law text."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import get_settings

# Schedule 1 clauses are short (30-100 words), so a 300-500 word chunk would swallow a whole
# principle and make the principle filter pointless. ~150 words with a one-clause overlap keeps
# chunks focused while still giving the model surrounding context.
CHUNK_WORDS = 150
OVERLAP_CLAUSES = 1


@dataclass
class LawChunk:
    id: str
    principle: str
    principle_name: str
    sections: list[str]
    kinds: list[str]
    text: str

    @property
    def citation(self) -> str:
        return "; ".join(self.sections)

    def metadata(self) -> dict:
        return {
            "principle": self.principle,
            "principle_name": self.principle_name,
            "citation": self.citation,
            "kind": ",".join(sorted(set(self.kinds))),
        }


@lru_cache
def load_law(path: str | None = None) -> dict:
    p = Path(path) if path else get_settings().data_dir / "pipeda_law.json"
    return json.loads(p.read_text(encoding="utf-8"))


@lru_cache
def load_requirements(path: str | None = None) -> dict:
    p = Path(path) if path else get_settings().data_dir / "requirements.json"
    return json.loads(p.read_text(encoding="utf-8"))


def principles() -> list[dict]:
    return [
        {"id": p["id"], "number": p["number"], "name": p["name"], "clause": p["clause"]}
        for p in load_law()["principles"]
    ]


def principle_name(pid: str) -> str:
    return next((p["name"] for p in load_law()["principles"] if p["id"] == pid), pid)


def requirements(principle_ids: list[str] | None = None) -> list[dict]:
    reqs = load_requirements()["requirements"]
    if principle_ids:
        wanted = set(principle_ids)
        reqs = [r for r in reqs if r["principle"] in wanted]
    return reqs


def requirement(req_id: str) -> dict | None:
    return next((r for r in load_requirements()["requirements"] if r["id"] == req_id), None)


def chunk_words(words: list[str], size: int, overlap: int) -> list[list[str]]:
    """Generic word-window chunker (used for long free text)."""
    if size <= overlap:
        raise ValueError("size must be larger than overlap")
    out, start = [], 0
    while start < len(words):
        out.append(words[start : start + size])
        if start + size >= len(words):
            break
        start += size - overlap
    return out


def chunk_law(law: dict | None = None, size: int = CHUNK_WORDS, overlap: int = OVERLAP_CLAUSES) -> list[LawChunk]:
    """Group consecutive clauses of one principle into ~size-word chunks, overlapping by whole clauses."""
    law = law or load_law()
    chunks: list[LawChunk] = []
    for p in law["principles"]:
        clauses = p["clauses"]
        i, n = 0, 0
        while i < len(clauses):
            group, words = [], 0
            j = i
            while j < len(clauses) and (not group or words + len(clauses[j]["text"].split()) <= size):
                group.append(clauses[j])
                words += len(clauses[j]["text"].split())
                j += 1
            n += 1
            chunks.append(
                LawChunk(
                    id=f"{p['id']}-C{n}",
                    principle=p["id"],
                    principle_name=p["name"],
                    sections=[c["section"] for c in group],
                    kinds=[c["kind"] for c in group],
                    text="\n".join(f"[{c['section']}] {c['text']}" for c in group),
                )
            )
            if j >= len(clauses):
                break
            i = max(j - overlap, i + 1)
    return chunks


def knowledge_hash() -> str:
    s = get_settings()
    h = hashlib.sha256()
    h.update((s.data_dir / "pipeda_law.json").read_bytes())
    h.update(f"{s.embed_backend}|{s.embed_model}|{CHUNK_WORDS}|{OVERLAP_CLAUSES}".encode())
    return h.hexdigest()[:16]
