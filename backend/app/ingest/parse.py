"""Turn an uploaded PDF, DOCX or text file into clean, sectioned text.

IBM Docling is the primary converter. It keeps headings, paragraphs and page numbers.
If Docling is not installed, or cannot run (for example, its PDF layout models are not
downloaded), the parser falls back to pypdf / python-docx so the app still works.
"""

from __future__ import annotations

import io
import logging
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

SUPPORTED = {".pdf": "pdf", ".docx": "docx", ".txt": "text", ".md": "text", ".html": "html", ".htm": "html"}
MIN_TEXT_CHARS = 200
MAX_SECTION_WORDS = 350


class ParseError(Exception):
    """A problem the user can fix. `code` is stable for the UI and tests."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Section:
    id: str
    heading: str
    text: str
    page: int | None = None
    order: int = 0


@dataclass
class ParsedDocument:
    filename: str
    kind: str
    parser: str
    sections: list[Section] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(
            (f"{s.heading}\n{s.text}" if s.heading else s.text) for s in self.sections
        )

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "kind": self.kind,
            "parser": self.parser,
            "sections": [asdict(s) for s in self.sections],
        }


# --------------------------------------------------------------------------- public


def detect_kind(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise ParseError(
            "unsupported_type",
            f"Files of type '{ext or 'unknown'}' are not supported. Upload a PDF, Word (.docx) or text file.",
        )
    return SUPPORTED[ext]


def parse_bytes(data: bytes, filename: str, max_bytes: int = 10 * 1024 * 1024, use_docling: bool = True) -> ParsedDocument:
    """Parse an uploaded file. Raises ParseError with a clear message when it can't."""
    kind = detect_kind(filename)
    if not data or not data.strip():
        raise ParseError("empty_file", "The file is empty.")
    if len(data) > max_bytes:
        raise ParseError(
            "too_large", f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit."
        )

    blocks: list[tuple[str, str, int | None]] | None = None  # (type, text, page)
    parser = ""
    if use_docling and kind in ("pdf", "docx", "html"):
        try:
            blocks = _docling_blocks(data, filename)
            parser = "docling"
        except Exception as exc:  # docling missing, model download blocked, etc.
            log.warning("Docling failed (%s); using fallback parser", exc)
            blocks = None

    if blocks is None:
        if kind == "pdf":
            blocks, parser = _pdf_blocks(data), "pypdf"
        elif kind == "docx":
            blocks, parser = _docx_blocks(data), "python-docx"
        elif kind == "html":
            blocks, parser = _text_blocks(_strip_html(data.decode("utf-8", "replace"))), "html"
        else:
            blocks, parser = _text_blocks(_decode(data)), "text"

    sections = blocks_to_sections(blocks)
    text_len = sum(len(s.text) for s in sections)
    if text_len < MIN_TEXT_CHARS:
        if kind == "pdf":
            raise ParseError(
                "no_text",
                "No readable text was found. This looks like a scanned PDF. Upload a text-based PDF or paste the text instead.",
            )
        raise ParseError("no_text", "The document has too little text to check (under 200 characters).")
    return ParsedDocument(filename=filename, kind=kind, parser=parser, sections=sections)


def parse_text(text: str, filename: str = "pasted.txt") -> ParsedDocument:
    return parse_bytes(text.encode("utf-8"), filename if filename.endswith((".txt", ".md")) else filename + ".txt")


# --------------------------------------------------------------------------- docling


def _docling_blocks(data: bytes, filename: str) -> list[tuple[str, str, int | None]]:
    from docling.datamodel.base_models import DocumentStream
    from docling.document_converter import DocumentConverter
    from docling_core.types.doc import DocItemLabel

    result = _converter(DocumentConverter).convert(DocumentStream(name=filename, stream=io.BytesIO(data)))
    doc = result.document
    skip = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER, DocItemLabel.PICTURE}
    heading_labels = {DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE}
    blocks: list[tuple[str, str, int | None]] = []
    for item, _level in doc.iterate_items():
        label = getattr(item, "label", None)
        if label in skip:
            continue
        text = getattr(item, "text", None)
        if not text or not text.strip():
            continue
        page = item.prov[0].page_no if getattr(item, "prov", None) else None
        blocks.append(("heading" if label in heading_labels else "para", text.strip(), page))
    if not blocks:
        raise RuntimeError("docling returned no text")
    return blocks


_CONVERTER = None


def _converter(cls):
    global _CONVERTER
    if _CONVERTER is None:
        _CONVERTER = cls()
    return _CONVERTER


# --------------------------------------------------------------------------- fallbacks


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _pdf_blocks(data: bytes) -> list[tuple[str, str, int | None]]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in reader.pages]
    except Exception as exc:
        raise ParseError("unreadable", f"The PDF could not be read: {exc}") from exc
    pages = remove_repeated_lines(pages)
    blocks: list[tuple[str, str, int | None]] = []
    for i, page_text in enumerate(pages, start=1):
        for btype, text, _ in _text_blocks(page_text):
            blocks.append((btype, text, i))
    return blocks


def _docx_blocks(data: bytes) -> list[tuple[str, str, int | None]]:
    import docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ParseError("unreadable", f"The Word file could not be read: {exc}") from exc
    blocks: list[tuple[str, str, int | None]] = []
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        is_heading = style.startswith("heading") or style == "title" or looks_like_heading(t)
        blocks.append(("heading" if is_heading else "para", t, None))
    return blocks


def _strip_html(html: str) -> str:
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    html = re.sub(r"(?i)<h[1-6][^>]*>(.*?)</h[1-6]>", r"\n\n\1\n\n", html)
    html = re.sub(r"(?i)</(p|div|li|br|tr)>|<br\s*/?>", "\n\n", html)
    html = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"&nbsp;", " ", html)


def _text_blocks(text: str) -> list[tuple[str, str, int | None]]:
    """Split plain text into heading and paragraph blocks."""
    text = clean_text(text)
    blocks: list[tuple[str, str, int | None]] = []
    for raw in re.split(r"\n\s*\n", text):
        lines = [ln.strip() for ln in raw.split("\n") if ln.strip()]
        if not lines:
            continue
        md = re.match(r"^#{1,6}\s+(.*)$", lines[0])
        if md:
            blocks.append(("heading", md.group(1).strip(), None))
            lines = lines[1:]
        elif len(lines) > 1 and looks_like_heading(lines[0]):
            blocks.append(("heading", lines[0], None))
            lines = lines[1:]
        elif len(lines) == 1 and looks_like_heading(lines[0]):
            blocks.append(("heading", lines[0], None))
            continue
        if lines:
            blocks.append(("para", " ".join(lines), None))
    return blocks


# --------------------------------------------------------------------------- cleaning


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[\u2018\u2019]", "'", text)
    text = re.sub(r"[\u201c\u201d]", '"', text)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # de-hyphenate wrapped words
    # Join wrapped lines: a line that doesn't end a sentence followed by a lowercase start.
    text = re.sub(r"([^\n.:;!?])\n(?=[a-z(])", r"\1 ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


PAGE_NUM_RE = re.compile(r"^(page\s*)?\d+(\s*(of|/)\s*\d+)?$", re.I)


def remove_repeated_lines(pages: list[str], min_share: float = 0.5) -> list[str]:
    """Drop page numbers and lines that repeat on most pages (headers and footers)."""
    if len(pages) < 3:
        return [
            "\n".join(ln for ln in p.split("\n") if not PAGE_NUM_RE.match(ln.strip())) for p in pages
        ]
    counts: Counter[str] = Counter()
    for p in pages:
        counts.update({ln.strip() for ln in p.split("\n") if ln.strip()})
    repeated = {ln for ln, c in counts.items() if c / len(pages) >= min_share and len(ln) < 120}
    out = []
    for p in pages:
        keep = [
            ln for ln in p.split("\n")
            if ln.strip() not in repeated and not PAGE_NUM_RE.match(ln.strip())
        ]
        out.append("\n".join(keep))
    return out


def looks_like_heading(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 90 or line.endswith((".", ",", ";")):
        return False
    words = line.split()
    if len(words) > 12:
        return False
    if re.match(r"^(\d+(\.\d+)*[.)]?|[A-Z][.)]|section\s+\d+)\s+\S", line, re.I):
        return True
    if line.isupper() and len(line) > 3:
        return True
    if line.endswith(":") and len(words) <= 8:
        return True
    letters = [w for w in words if w[0].isalpha()]
    if not letters:
        return False
    small = {"and", "or", "of", "the", "a", "an", "to", "in", "for", "on", "with", "we", "your", "how", "our", "is"}
    caps = sum(1 for w in letters if w[0].isupper() or w.lower() in small)
    return caps / len(letters) >= 0.8 and len(words) <= 8 and words[0][0].isupper()


# --------------------------------------------------------------------------- sectioning


def blocks_to_sections(blocks: list[tuple[str, str, int | None]]) -> list[Section]:
    """Group paragraphs under their heading. With no headings, each paragraph is a section."""
    has_headings = any(b[0] == "heading" for b in blocks)
    raw: list[tuple[str, list[str], int | None]] = []
    current: tuple[str, list[str], int | None] | None = None
    for btype, text, page in blocks:
        text = re.sub(r"\s+", " ", text).strip()
        if btype == "heading":
            if current and (current[1] or current[0]):
                raw.append(current)
            current = (text, [], page)
        else:
            if not has_headings:
                raw.append(("", [text], page))
                continue
            if current is None:
                current = ("", [], page)
            current[1].append(text)
    if current and (current[1] or current[0]):
        raw.append(current)

    sections: list[Section] = []
    for heading, paras, page in raw:
        if not paras:
            # A heading with no body (e.g. document title): keep it only if it is the first block.
            continue
        for chunk in _split_long(paras):
            sections.append(Section(id="", heading=heading, text=chunk, page=page))
    for i, s in enumerate(sections, start=1):
        s.id, s.order = f"s{i}", i
    return sections


def _split_long(paras: list[str]) -> list[str]:
    chunks, buf, n = [], [], 0
    for p in paras:
        w = len(p.split())
        if buf and n + w > MAX_SECTION_WORDS:
            chunks.append("\n\n".join(buf))
            buf, n = [], 0
        buf.append(p)
        n += w
    if buf:
        chunks.append("\n\n".join(buf))
    return chunks
