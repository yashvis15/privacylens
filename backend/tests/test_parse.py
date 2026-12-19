import io

import pytest
from app.ingest.parse import (
    ParseError,
    blocks_to_sections,
    clean_text,
    looks_like_heading,
    parse_bytes,
    parse_text,
    remove_repeated_lines,
)


def test_sample_splits_by_heading(sample_text):
    doc = parse_text(sample_text)
    headings = [s.heading for s in doc.sections]
    assert "Information We Collect" in headings
    assert "Data Storage and Retention" in headings
    assert all(s.id == f"s{i}" for i, s in enumerate(doc.sections, start=1))


def test_no_headings_gives_one_section_per_paragraph():
    text = ("We collect your name and email address to create your account and to send receipts. " * 3
            + "\n\n" + "We keep records for two years and then securely delete them from our systems. " * 3)
    doc = parse_text(text)
    assert len(doc.sections) == 2
    assert all(s.heading == "" for s in doc.sections)


def test_clean_text_fixes_wraps_and_hyphens():
    raw = "We collect infor-\nmation about\nyour account.\n\n\n\nNext   para."
    out = clean_text(raw)
    assert "information about your account." in out
    assert "\n\n\n" not in out
    assert "Next para." in out


def test_repeated_headers_and_page_numbers_removed():
    pages = [f"ACME Corp Confidential\nBody text {i} goes here.\nPage {i} of 4" for i in range(1, 5)]
    cleaned = remove_repeated_lines(pages)
    assert all("ACME Corp Confidential" not in p for p in cleaned)
    assert all("Page" not in p for p in cleaned)
    assert "Body text 2 goes here." in cleaned[1]


@pytest.mark.parametrize("line,expected", [
    ("1. Information We Collect", True),
    ("HOW WE USE YOUR DATA", True),
    ("Your Rights", True),
    ("We collect your name and email when you sign up for an account.", False),
    ("", False),
])
def test_heading_heuristic(line, expected):
    assert looks_like_heading(line) is expected


def test_long_sections_are_split():
    para = "word " * 200
    secs = blocks_to_sections([("heading", "Long", None), ("para", para, 1), ("para", para, 1)])
    assert len(secs) == 2 and all(s.heading == "Long" for s in secs)


def test_errors():
    with pytest.raises(ParseError) as e:
        parse_bytes(b"", "a.txt")
    assert e.value.code == "empty_file"
    with pytest.raises(ParseError) as e:
        parse_bytes(b"hello", "a.exe")
    assert e.value.code == "unsupported_type"
    with pytest.raises(ParseError) as e:
        parse_bytes(b"x" * 2000, "a.txt", max_bytes=1000)
    assert e.value.code == "too_large"
    with pytest.raises(ParseError) as e:
        parse_bytes(b"too short", "a.txt")
    assert e.value.code == "no_text"


def _pdf(text_lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=LETTER)
    y = 720
    for line in text_lines:
        c.drawString(72, y, line)
        y -= 16
    c.showPage()
    c.save()
    return buf.getvalue()


def test_scanned_pdf_without_text_is_rejected():
    with pytest.raises(ParseError) as e:
        parse_bytes(_pdf([]), "scan.pdf", use_docling=False)
    assert e.value.code == "no_text"


def test_text_pdf_fallback_keeps_page_numbers():
    lines = ["Retention"] + ["We keep account records for 24 months after you close your account."] * 6
    doc = parse_bytes(_pdf(lines), "policy.pdf", use_docling=False)
    assert doc.parser == "pypdf"
    assert doc.sections[0].page == 1
    assert "24 months" in doc.full_text


def test_docx_fallback():
    import docx

    d = docx.Document()
    d.add_heading("Retention", 1)
    d.add_paragraph("We keep account records for 24 months after you close your account. " * 4)
    buf = io.BytesIO()
    d.save(buf)
    doc = parse_bytes(buf.getvalue(), "p.docx", use_docling=False)
    assert doc.sections[0].heading == "Retention"
