"""Final report built from approved findings only: JSON, Markdown and PDF."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from app.agent.checker import compute_score
from app.rag.knowledge import principles

DISCLAIMER = (
    "PrivacyLens gives guidance, not legal advice. Findings are produced with the help of an AI model "
    "and reviewed by a person. Consult a qualified lawyer before relying on them."
)
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
STATUS_ORDER = {"missing": 0, "partially_met": 1, "met": 2}
STATUS_LABEL = {"met": "Met", "partially_met": "Partially met", "missing": "Missing"}


def build_report(analysis: dict, document: dict, findings: list[dict]) -> dict:
    approved = [f for f in findings if f["review_status"] == "approved"]
    score = compute_score([{**f, "needs_review": False} for f in approved])
    groups = []
    for p in principles():
        items = sorted(
            (f for f in approved if f["principle"] == p["id"]),
            key=lambda f: (STATUS_ORDER[f["status"]], SEVERITY_ORDER[f["severity"]], f["requirement_id"]),
        )
        if items:
            groups.append({"principle": p["id"], "name": p["name"], "findings": [_slim(f) for f in items]})
    gaps = [f for f in approved if f["status"] != "met"]
    high_gaps = [f for f in gaps if f["severity"] == "high"]
    summary = (
        f"{len(approved)} of {len(findings)} findings were approved by a reviewer. "
        f"{score['counts']['met']} requirements are met, {score['counts']['partially_met']} are partially met "
        f"and {score['counts']['missing']} are missing"
        + (f", including {len(high_gaps)} high-severity gaps." if high_gaps else ".")
    )
    return {
        "analysis_id": analysis["id"],
        "document": {"filename": document["filename"], "document_type": document["document_type"]},
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "score": score["score"],
        "counts": score["counts"],
        "summary": summary,
        "reviewed": sum(1 for f in findings if f["review_status"] != "pending"),
        "total_findings": len(findings),
        "rejected": sum(1 for f in findings if f["review_status"] == "rejected"),
        "groups": groups,
        "footer": {
            "model": analysis["model"],
            "prompt_version": analysis["prompt_version"],
            "retrieval_mode": analysis["retrieval_mode"],
            "date": datetime.now(UTC).date().isoformat(),
            "disclaimer": DISCLAIMER,
        },
    }


def _slim(f: dict) -> dict:
    keys = ("requirement_id", "requirement_text", "severity", "status", "evidence_quote", "law_citation",
            "explanation", "suggested_fix", "confidence", "reviewer_note", "edited")
    return {k: f.get(k) for k in keys}


def to_markdown(r: dict) -> str:
    lines = [
        "# PrivacyLens compliance report",
        "",
        f"**Document:** {r['document']['filename']} ({r['document']['document_type'].replace('_', ' ')})  ",
        f"**Overall score:** {r['score'] if r['score'] is not None else 'n/a'} / 100  ",
        f"**Generated:** {r['generated_at']}",
        "",
        "## Summary",
        "",
        r["summary"],
        "",
    ]
    for g in r["groups"]:
        lines += [f"## {g['principle'][1:]}. {g['name']}", ""]
        for f in g["findings"]:
            lines += [
                f"### {f['requirement_id']}: {STATUS_LABEL[f['status']]} ({f['severity']} severity)",
                "",
                f"**Requirement:** {f['requirement_text']}",
                "",
            ]
            if f["evidence_quote"]:
                lines += [f"> {f['evidence_quote']}", ""]
            lines += [f"**Law:** {f['law_citation']}", "", f"**Why:** {f['explanation']}", ""]
            if f["suggested_fix"]:
                lines += [f"**Suggested fix:** {f['suggested_fix']}", ""]
            if f.get("reviewer_note"):
                lines += [f"**Reviewer note:** {f['reviewer_note']}", ""]
    ft = r["footer"]
    lines += [
        "---",
        "",
        f"Model: {ft['model']} · Prompt: {ft['prompt_version']} · Retrieval: {ft['retrieval_mode']} · Date: {ft['date']}",
        "",
        f"_{ft['disclaimer']}_",
        "",
    ]
    return "\n".join(lines)


def to_pdf(r: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    ft = r["footer"]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(0.75 * inch, 0.5 * inch,
                          f"Model: {ft['model']} | Prompt: {ft['prompt_version']} | {ft['date']} | Guidance, not legal advice")
        canvas.drawRightString(LETTER[0] - 0.75 * inch, 0.5 * inch, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=LETTER, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.75 * inch, bottomMargin=0.8 * inch, title="PrivacyLens report")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=17, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, spaceBefore=10)
    h3 = ParagraphStyle("h3", parent=ss["Heading3"], fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=6)
    quote = ParagraphStyle("q", parent=body, leftIndent=12, textColor=colors.HexColor("#333333"),
                           fontName="Helvetica-Oblique")
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=colors.HexColor("#555555"))
    status_color = {"met": "#1E7B34", "partially_met": "#8A5A00", "missing": "#B42318"}

    e = escape
    story = [
        Paragraph("PrivacyLens compliance report", h1),
        Paragraph(f"<b>Document:</b> {e(r['document']['filename'])}", body),
        Paragraph(f"<b>Overall score:</b> {r['score'] if r['score'] is not None else 'n/a'} / 100", body),
        Paragraph(f"<b>Generated:</b> {e(r['generated_at'])}", body),
        Spacer(1, 8),
        Paragraph("Summary", h2),
        Paragraph(e(r["summary"]), body),
    ]
    for g in r["groups"]:
        story += [Paragraph(f"{g['principle'][1:]}. {e(g['name'])}", h2),
                  HRFlowable(width="100%", color=colors.HexColor("#DDDDDD"), thickness=0.7)]
        for f in g["findings"]:
            c = status_color[f["status"]]
            story.append(Paragraph(
                f"{f['requirement_id']}: <font color='{c}'>{STATUS_LABEL[f['status']]}</font> "
                f"({f['severity']} severity)", h3))
            story.append(Paragraph(f"<b>Requirement:</b> {e(f['requirement_text'])}", body))
            if f["evidence_quote"]:
                story.append(Paragraph(f"\u201c{e(f['evidence_quote'])}\u201d", quote))
            story.append(Paragraph(f"<b>Law:</b> {e(f['law_citation'])}", body))
            story.append(Paragraph(f"<b>Why:</b> {e(f['explanation'])}", body))
            if f["suggested_fix"]:
                story.append(Paragraph(f"<b>Suggested fix:</b> {e(f['suggested_fix'])}", body))
            if f.get("reviewer_note"):
                story.append(Paragraph(f"<b>Reviewer note:</b> {e(f['reviewer_note'])}", body))
            story.append(Spacer(1, 4))
    story += [Spacer(1, 12), HRFlowable(width="100%", color=colors.HexColor("#DDDDDD")),
              Paragraph(f"Model: {e(ft['model'])} · Prompt: {e(ft['prompt_version'])} · "
                        f"Retrieval: {e(ft['retrieval_mode'])} · Date: {ft['date']}", small),
              Paragraph(e(ft["disclaimer"]), small)]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
