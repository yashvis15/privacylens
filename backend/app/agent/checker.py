"""The compliance checker agent.

For each requirement: retrieve law + document passages -> prompt the model -> validate JSON with
Pydantic (retry once with the error) -> verify the quote really appears in the document -> verify
the citation came from the retrieved law text -> Finding.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from pydantic import ValidationError

from app.agent.llm import CallContext, LLMBackend, get_backend
from app.agent.schemas import Finding, LLMFinding
from app.config import get_settings
from app.rag.knowledge import load_requirements, principle_name
from app.rag.retrieve import DocumentIndex, Hit, retrieve_law

log = logging.getLogger(__name__)

STATUS_CREDIT = {"met": 1.0, "partially_met": 0.5, "missing": 0.0}

Cache = tuple[Callable[[str], dict | None], Callable[[str, dict], None]]
Progress = Callable[[int, int, str], Awaitable[None] | None]


# --------------------------------------------------------------------------- helpers


def load_prompt(version: str) -> str:
    path = Path(get_settings().prompts_dir) / f"{version}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt version '{version}' not found at {path}")
    return path.read_text(encoding="utf-8")


def build_prompt(template: str, req: dict, law_hits: list[Hit], doc_hits: list[Hit], document_type: str) -> str:
    law_text = "\n\n".join(h.text for h in law_hits) or "(none retrieved)"
    doc_text = "\n\n".join(
        f"[Passage {i} | {h.heading or 'no heading'}{f' | page {h.page}' if h.page else ''}]\n{h.text}"
        for i, h in enumerate(doc_hits, start=1)
    ) or "(no passages)"
    return template.format(
        requirement_id=req["id"], requirement_text=req["text"], principle_name=principle_name(req["principle"]),
        severity=req["severity"], law_text=law_text, doc_text=doc_text,
        document_type=document_type.replace("_", " "),
    )


def extract_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def normalise(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[\u2018\u2019`]", "'", text)
    text = re.sub(r"[\u201c\u201d]", '"', text)
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def find_quote(quote: str, sections: list[dict]) -> str | None:
    """Return the id of the section containing the quote (whitespace/case-insensitive), else None."""
    q = normalise(quote).strip(" .\"'")
    if len(q) < 8:
        return None
    for s in sections:
        if q in normalise(f"{s.get('heading') or ''} {s['text']}"):
            return s["id"]
    return None


def compute_score(findings: list[dict], weights: dict[str, float] | None = None) -> dict:
    """Severity-weighted share of requirements met (partially met counts half). 0-100."""
    weights = weights or load_requirements()["severity_weights"]
    counts = {"met": 0, "partially_met": 0, "missing": 0, "needs_review": 0}
    num = den = 0.0
    for f in findings:
        if f.get("needs_review") and f.get("review_status", "pending") == "pending":
            counts["needs_review"] += 1
            continue
        counts[f["status"]] += 1
        w = weights.get(f["severity"], 1)
        num += w * STATUS_CREDIT[f["status"]]
        den += w
    return {"score": round(100 * num / den, 1) if den else None, "counts": counts, "total": len(findings)}


def cache_key(doc_hash: str, req_id: str, prompt_version: str, model: str) -> str:
    s = get_settings()
    raw = f"{doc_hash}|{req_id}|{prompt_version}|{model}|{s.retrieval_mode}|{s.top_k_law}|{s.top_k_doc}"
    return hashlib.sha256(raw.encode()).hexdigest()


# --------------------------------------------------------------------------- core


async def check_requirement(
    req: dict, index: DocumentIndex, sections: list[dict], backend: LLMBackend,
    template: str, prompt_version: str, document_type: str,
) -> Finding:
    law_hits = retrieve_law(req)
    doc_hits = index.search(req)
    prompt = build_prompt(template, req, law_hits, doc_hits, document_type)
    ctx = CallContext(requirement=req, law_hits=law_hits, doc_hits=doc_hits, sections=sections)

    flags: list[str] = []
    parsed: LLMFinding | None = None
    error = ""
    for attempt in range(2):
        p = prompt if attempt == 0 else (
            f"{prompt}\n\nYour previous reply was invalid: {error}\nReturn only the corrected JSON object."
        )
        try:
            raw = await backend.generate(p, ctx)
            parsed = LLMFinding.model_validate(extract_json(raw))
            break
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            error = str(exc)[:800]
            log.info("Invalid model output for %s (attempt %s): %s", req["id"], attempt + 1, error)
        except Exception as exc:  # network, timeout
            error = f"{type(exc).__name__}: {exc}"[:800]
            log.warning("Model call failed for %s: %s", req["id"], error)

    base = dict(
        requirement_id=req["id"], principle=req["principle"], principle_name=principle_name(req["principle"]),
        requirement_text=req["text"], severity=req["severity"],
        retrieved_law=[h.to_dict() for h in law_hits], retrieved_sections=[h.to_dict() for h in doc_hits],
        prompt_version=prompt_version, model=backend.name,
    )
    if parsed is None:
        return Finding(
            **base, status="missing", law_citation=req["source_section"], needs_review=True,
            explanation="The model did not return a valid answer after one retry, so a person needs to check this requirement.",
            flags=["invalid_model_output"],
        )

    quote, section_id, verified = parsed.evidence_quote.strip(), None, False
    if quote:
        section_id = find_quote(quote, sections)
        verified = section_id is not None
        if not verified:
            flags.append("quote_not_found")
            quote = ""
    if parsed.status != "missing" and not verified:
        flags.append("no_evidence")

    citation = parsed.law_citation.strip()
    retrieved_sections = [c.strip() for h in law_hits for c in h.citation.split(";")]
    if not any(citation and (citation in c or c in citation) for c in retrieved_sections):
        flags.append("citation_not_retrieved")
        citation = law_hits[0].citation.split(";")[0].strip() if law_hits else req["source_section"]

    return Finding(
        **base, status=parsed.status, evidence_quote=quote, quote_verified=verified, quote_section_id=section_id,
        law_citation=citation, explanation=parsed.explanation, suggested_fix=parsed.suggested_fix,
        confidence=parsed.confidence,
        needs_review=bool({"quote_not_found", "no_evidence"} & set(flags)), flags=flags,
    )


async def run_checks(
    sections: list[dict], requirements: list[dict], *, doc_hash: str, document_type: str = "privacy_policy",
    prompt_version: str | None = None, backend: LLMBackend | None = None,
    progress: Progress | None = None, cache: Cache | None = None,
) -> list[Finding]:
    """Check every requirement concurrently (bounded), using the cache when possible."""
    s = get_settings()
    prompt_version = prompt_version or s.prompt_version
    backend = backend or get_backend()
    template = load_prompt(prompt_version)
    index = DocumentIndex(sections)
    sem = asyncio.Semaphore(max(1, s.max_concurrency))
    done = 0
    total = len(requirements)
    lock = asyncio.Lock()

    async def one(req: dict) -> Finding:
        nonlocal done
        key = cache_key(doc_hash, req["id"], prompt_version, backend.name)
        cached = cache[0](key) if cache else None
        if cached:
            finding = Finding.model_validate(cached)
        else:
            async with sem:
                finding = await check_requirement(req, index, sections, backend, template, prompt_version, document_type)
            if cache and "invalid_model_output" not in finding.flags:
                cache[1](key, finding.model_dump())
        async with lock:
            done += 1
            if progress:
                r = progress(done, total, req["principle"])
                if asyncio.iscoroutine(r):
                    await r
        return finding

    try:
        return list(await asyncio.gather(*(one(r) for r in requirements)))
    finally:
        index.close()
