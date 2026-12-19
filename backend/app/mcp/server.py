"""PrivacyLens as an MCP server, so any AI assistant can call it.

Run (stdio):  python -m app.mcp.server
Claude Desktop / Claude Code config:
  {"mcpServers": {"privacylens": {"command": "python", "args": ["-m", "app.mcp.server"], "cwd": "<repo>/backend"}}}

Findings from check_document are created with review_status "pending": the assistant gets the
agent's suggestions, and a person still approves them in the web UI before they reach a report.
"""

from __future__ import annotations

import hashlib

from mcp.server import MCPServer

from app import db
from app.agent.checker import compute_score, run_checks
from app.agent.llm import get_backend
from app.config import get_settings
from app.ingest.parse import ParseError, parse_text
from app.rag import knowledge
from app.rag.embed import build_index
from app.report.build import DISCLAIMER

server = MCPServer(
    name="privacylens",
    instructions=(
        "PrivacyLens checks privacy policies and consent forms against Canada's PIPEDA (10 fair information "
        "principles). Use check_document on the document text, then get_findings for details, and "
        "explain_requirement to see the law behind a requirement. Results are guidance, not legal advice; "
        "always tell the user that findings need human review."
    ),
)

_ready = False


def _ensure_ready() -> None:
    global _ready
    if not _ready:
        db.init_db()
        build_index()
        _ready = True


def _slim(f: dict) -> dict:
    keys = ("id", "requirement_id", "principle_name", "requirement_text", "severity", "status", "evidence_quote",
            "quote_verified", "law_citation", "explanation", "suggested_fix", "confidence", "needs_review",
            "review_status")
    return {k: f.get(k) for k in keys}


@server.tool(description="Check a document's text against PIPEDA. Returns an analysis id, a score and the gaps found.")
async def check_document(text: str, document_type: str = "privacy_policy", principles: list[str] | None = None) -> dict:
    """text: full document text. principles: optional subset like ["P3", "P5"] (default: all 10)."""
    _ensure_ready()
    try:
        parsed = parse_text(text)
    except ParseError as exc:
        return {"error": exc.code, "message": exc.message}
    s = get_settings()
    valid = {p["id"] for p in knowledge.principles()}
    chosen = [p for p in (principles or sorted(valid, key=lambda x: int(x[1:]))) if p in valid]
    reqs = knowledge.requirements(chosen)
    sections = parsed.to_dict()["sections"]
    sha = hashlib.sha256(text.encode()).hexdigest()
    did = db.create_document(filename="mcp-input.txt", kind="text", document_type=document_type, parser=parsed.parser,
                             sha256=sha, size_bytes=len(text.encode()), sections=sections, file_path=None)
    backend = get_backend()
    aid = db.create_analysis(did, chosen, len(reqs), s.prompt_version, backend.name, s.retrieval_mode)
    db.update_analysis(aid, status="running", step="checking", started_at=db.now())
    findings = await run_checks(sections, reqs, doc_hash=sha, document_type=document_type, backend=backend,
                                cache=(db.cache_get, db.cache_set))
    db.insert_findings(aid, [f.model_dump() for f in findings])
    db.update_analysis(aid, status="done", step="done", progress_done=len(reqs), finished_at=db.now())
    stored = db.list_findings(aid)
    gaps = [_slim(f) for f in stored if f["status"] != "met"]
    return {
        "analysis_id": aid,
        "score": compute_score(stored),
        "gaps": gaps,
        "requirements_checked": len(stored),
        "review_url_path": f"/analyses/{aid}/review",
        "note": DISCLAIMER + " All findings are pending human review.",
    }


@server.tool(description="Get every finding of an analysis, optionally only one status (met, partially_met, missing).")
def get_findings(analysis_id: str, status: str | None = None) -> dict:
    _ensure_ready()
    a = db.get_analysis(analysis_id)
    if not a:
        return {"error": "not_found", "message": "No analysis with that id (results are deleted after 24 hours)."}
    fs = [f for f in db.list_findings(analysis_id) if not status or f["status"] == status]
    return {"analysis_id": analysis_id, "status": a["status"], "findings": [_slim(f) for f in fs]}


@server.tool(description="Explain a PIPEDA requirement (e.g. P5-R2) and show the law text it is based on.")
def explain_requirement(requirement_id: str) -> dict:
    req = knowledge.requirement(requirement_id.upper())
    if not req:
        return {"error": "not_found", "message": "Unknown requirement id. Use list_requirements to see them."}
    principle = next(p for p in knowledge.load_law()["principles"] if p["id"] == req["principle"])
    return {
        "requirement_id": req["id"], "principle": principle["name"], "text": req["text"],
        "severity": req["severity"], "source_section": req["source_section"],
        "law": [c for c in principle["clauses"]],
    }


@server.tool(description="List all checkable PIPEDA requirements with their ids, principles and severities.")
def list_requirements() -> list[dict]:
    return [{k: r[k] for k in ("id", "principle", "text", "severity")} for r in knowledge.requirements()]


if __name__ == "__main__":
    server.run("stdio")
