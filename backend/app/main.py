"""PrivacyLens API. Interactive docs at /docs."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from app import db
from app.agent.checker import compute_score, run_checks
from app.agent.llm import get_backend
from app.agent.schemas import ReviewAction
from app.config import get_settings
from app.ingest.parse import ParseError, parse_bytes
from app.rag import knowledge
from app.rag.embed import build_index
from app.report.build import DISCLAIMER, build_report, to_markdown, to_pdf

log = logging.getLogger("privacylens")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DOCUMENT_TYPES = ["privacy_policy", "consent_form", "sign_up_form", "other"]
_tasks: set[asyncio.Task] = set()


def error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


# --------------------------------------------------------------------------- lifecycle


async def retention_loop() -> None:
    while True:
        try:
            purge_expired()
        except Exception:  # never let cleanup kill the app
            log.exception("Retention cleanup failed")
        await asyncio.sleep(600)


def purge_expired() -> int:
    expired = db.expired_documents()
    for d in expired:
        if d.get("file_path"):
            Path(d["file_path"]).unlink(missing_ok=True)
        db.delete_document(d["id"])
    db.cache_prune(get_settings().retention_hours)
    if expired:
        log.info("Deleted %s expired documents", len(expired))
    return len(expired)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    await asyncio.to_thread(build_index)
    task = asyncio.create_task(retention_loop())
    yield
    task.cancel()


app = FastAPI(
    title="PrivacyLens API",
    description="Checks documents against PIPEDA's 10 fair information principles. Guidance, not legal advice.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------- rate limit

_hits: dict[str, deque] = defaultdict(deque)
LIMITED = ("/documents", "/analyze")


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    limit = get_settings().rate_limit_per_minute
    if limit > 0 and request.method == "POST" and request.url.path.endswith(LIMITED):
        ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0]
        q, t = _hits[ip], time.monotonic()
        while q and t - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse(status_code=429, content={"detail": {
                "code": "rate_limited", "message": "Too many requests. Please wait a minute and try again."}})
        q.append(t)
    return await call_next(request)


# --------------------------------------------------------------------------- meta


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/meta")
def meta():
    s = get_settings()
    return {
        "principles": knowledge.principles(),
        "requirement_counts": {
            p["id"]: len(knowledge.requirements([p["id"]])) for p in knowledge.principles()
        },
        "document_types": DOCUMENT_TYPES,
        "model": get_backend().name,
        "prompt_version": s.prompt_version,
        "retrieval_mode": s.retrieval_mode,
        "retention_hours": s.retention_hours,
        "max_upload_mb": s.max_upload_mb,
        "disclaimer": DISCLAIMER,
    }


@app.get("/requirements")
def list_requirements(principle: str | None = None):
    reqs = knowledge.requirements([principle] if principle else None)
    return [{k: r[k] for k in ("id", "principle", "text", "source_section", "severity")} for r in reqs]


# --------------------------------------------------------------------------- documents


def _store(data: bytes, filename: str, document_type: str, is_sample: bool = False) -> dict:
    if document_type not in DOCUMENT_TYPES:
        raise error(422, "bad_document_type", f"document_type must be one of {DOCUMENT_TYPES}")
    s = get_settings()
    try:
        parsed = parse_bytes(data, filename, max_bytes=s.max_upload_mb * 1024 * 1024)
    except ParseError as exc:
        raise error(413 if exc.code == "too_large" else 422, exc.code, exc.message) from exc
    sections = parsed.to_dict()["sections"]
    # The raw file is never written to disk; only the extracted sections are stored, and they expire.
    did = db.create_document(
        filename=filename, kind=parsed.kind, document_type=document_type, parser=parsed.parser,
        sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data), sections=sections, file_path=None,
        is_sample=is_sample,
    )
    doc = db.get_document(did)
    return {"id": did, "filename": filename, "parser": parsed.parser, "sections": len(sections),
            "expires_at": doc["expires_at"]}


@app.post("/documents", status_code=201)
async def upload_document(
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    document_type: str = Form(default="privacy_policy"),
):
    """Upload a PDF, DOCX or text file, or paste text. Returns a document id."""
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    if file is not None and file.filename:
        data = await file.read(max_bytes + 1)
        return await asyncio.to_thread(_store, data, file.filename, document_type)
    if text and text.strip():
        return await asyncio.to_thread(_store, text.encode("utf-8"), "pasted-text.txt", document_type)
    raise error(422, "no_input", "Upload a file or paste some text.")


@app.post("/documents/sample", status_code=201)
async def upload_sample():
    path = get_settings().data_dir / "samples" / "sample_privacy_policy.txt"
    return await asyncio.to_thread(_store, path.read_bytes(), "sample_privacy_policy.txt", "privacy_policy", True)


@app.get("/documents/{document_id}")
def get_document(document_id: str):
    doc = db.get_document(document_id)
    if not doc:
        raise error(404, "not_found", "Document not found. It may have been deleted after 24 hours.")
    doc.pop("file_path", None)
    return doc


@app.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str):
    db.delete_document(document_id)
    return Response(status_code=204)


# --------------------------------------------------------------------------- analyses


class AnalyzeRequest(BaseModel):
    principles: list[str] = Field(default_factory=lambda: [f"P{i}" for i in range(1, 11)])
    prompt_version: str | None = None


async def _run_analysis(aid: str, doc: dict, principles: list[str], prompt_version: str) -> None:
    reqs = knowledge.requirements(principles)
    per_principle = defaultdict(int)
    for r in reqs:
        per_principle[r["principle"]] += 1
    finished = defaultdict(int)
    done_principles: list[str] = []
    try:
        db.update_analysis(aid, status="running", step="parsing", started_at=db.now())
        await asyncio.sleep(0)
        db.update_analysis(aid, step="retrieving")

        def progress(done: int, total: int, principle: str):
            finished[principle] += 1
            if finished[principle] == per_principle[principle]:
                done_principles.append(principle)
            db.update_analysis(aid, step="checking", progress_done=done, done_principles=done_principles)

        findings = await run_checks(
            doc["sections"], reqs, doc_hash=doc["sha256"], document_type=doc["document_type"],
            prompt_version=prompt_version, progress=progress, cache=(db.cache_get, db.cache_set),
        )
        db.insert_findings(aid, [f.model_dump() for f in findings])
        db.update_analysis(aid, status="done", step="done", finished_at=db.now())
    except Exception as exc:
        log.exception("Analysis %s failed", aid)
        db.update_analysis(aid, status="failed", step="failed", error=f"{type(exc).__name__}: {exc}"[:500],
                           finished_at=db.now())


@app.post("/documents/{document_id}/analyze", status_code=202)
async def analyze(document_id: str, body: AnalyzeRequest | None = None):
    body = body or AnalyzeRequest()
    doc = db.get_document(document_id)
    if not doc:
        raise error(404, "not_found", "Document not found.")
    valid = {p["id"] for p in knowledge.principles()}
    principles = [p for p in body.principles if p in valid]
    if not principles:
        raise error(422, "no_principles", "Choose at least one principle to check.")
    s = get_settings()
    prompt_version = body.prompt_version or s.prompt_version
    if not (s.prompts_dir / f"{prompt_version}.txt").exists():
        raise error(422, "bad_prompt_version", f"Unknown prompt version '{prompt_version}'.")
    total = len(knowledge.requirements(principles))
    aid = db.create_analysis(document_id, principles, total, prompt_version, get_backend().name, s.retrieval_mode)
    task = asyncio.create_task(_run_analysis(aid, doc, principles, prompt_version))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"analysis_id": aid, "status": "queued", "total": total}


def _analysis_or_404(aid: str) -> dict:
    a = db.get_analysis(aid)
    if not a:
        raise error(404, "not_found", "Analysis not found. It may have been deleted after 24 hours.")
    return a


@app.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: str):
    a = _analysis_or_404(analysis_id)
    findings = db.list_findings(analysis_id) if a["status"] == "done" else []
    return {
        **a,
        "progress": {"done": a["progress_done"], "total": a["progress_total"]},
        "findings": findings,
        "score": compute_score(findings) if findings else None,
        "reviewed": sum(1 for f in findings if f["review_status"] != "pending"),
    }


@app.patch("/findings/{finding_id}")
def patch_finding(finding_id: str, action: ReviewAction):
    if action.action == "reject" and not (action.reason and action.reason.strip()):
        raise error(422, "reason_required", "Give a reason when rejecting a finding.")
    try:
        return db.review_finding(
            finding_id, action.action, reason=action.reason, note=action.note, explanation=action.explanation,
            suggested_fix=action.suggested_fix, status=action.status, reviewer=action.reviewer,
        )
    except KeyError:
        raise error(404, "not_found", "Finding not found.") from None


class BulkApprove(BaseModel):
    min_confidence: float = Field(default=0.8, ge=0, le=1)
    statuses: list[Literal["met", "partially_met", "missing"]] = ["met"]


@app.post("/analyses/{analysis_id}/bulk-approve")
def bulk_approve(analysis_id: str, body: BulkApprove | None = None):
    body = body or BulkApprove()
    _analysis_or_404(analysis_id)
    approved = []
    for f in db.list_findings(analysis_id):
        if (f["review_status"] == "pending" and f["status"] in body.statuses
                and f["confidence"] >= body.min_confidence and not f["needs_review"]):
            db.review_finding(f["id"], "approve", note="Bulk approved (high confidence)", reviewer="bulk")
            approved.append(f["id"])
    return {"approved": len(approved), "ids": approved}


@app.get("/analyses/{analysis_id}/audit")
def audit(analysis_id: str):
    _analysis_or_404(analysis_id)
    return db.review_actions(analysis_id)


@app.get("/analyses/{analysis_id}/report")
def report(analysis_id: str, format: Literal["json", "markdown", "pdf"] = "json"):
    a = _analysis_or_404(analysis_id)
    if a["status"] != "done":
        raise error(409, "not_ready", "The analysis has not finished yet.")
    doc = db.get_document(a["document_id"])
    r = build_report(a, doc, db.list_findings(analysis_id))
    if format == "markdown":
        return PlainTextResponse(to_markdown(r), media_type="text/markdown",
                                 headers={"Content-Disposition": 'attachment; filename="privacylens-report.md"'})
    if format == "pdf":
        return Response(to_pdf(r), media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="privacylens-report.pdf"'})
    return r


# --------------------------------------------------------------------------- evaluation


@app.get("/evaluation")
def evaluation():
    path = get_settings().eval_dir / "results" / "summary.json"
    if not path.exists():
        return {"available": False}
    return {"available": True, **json.loads(path.read_text())}


@app.get("/evaluation/charts/{name}")
def evaluation_chart(name: str):
    charts = (get_settings().eval_dir / "charts").resolve()
    path = (charts / name).resolve()
    if path.parent != charts or path.suffix != ".png" or not path.exists():
        raise error(404, "not_found", "Chart not found.")
    return FileResponse(path, media_type="image/png")
