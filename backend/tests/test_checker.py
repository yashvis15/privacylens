import asyncio
import json

from app.agent.checker import compute_score, extract_json, find_quote, run_checks
from app.agent.llm import LLMBackend
from app.rag.knowledge import requirements


class ScriptedBackend(LLMBackend):
    """A fake model: returns queued replies in order, then the last one forever."""

    name = "fake"

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def generate(self, prompt, ctx):
        self.calls.append(prompt)
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def good(**kw):
    base = {"status": "partially_met", "evidence_quote": "We keep your information for as long as necessary to provide our services.",
            "law_citation": "Sch. 1, 4.5.2", "explanation": "No period is given.", "suggested_fix": "Add a period.",
            "confidence": 0.8}
    return json.dumps({**base, **kw})


def run(sections, replies, rid="P5-R2"):
    backend = ScriptedBackend(replies)
    reqs = [r for r in requirements() if r["id"] == rid]
    findings = asyncio.run(run_checks(sections, reqs, doc_hash="t", backend=backend, prompt_version="checker_v2"))
    return findings[0], backend


def test_extract_json_handles_fences_and_prose():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": 2} hope this helps') == {"a": 2}


def test_find_quote_ignores_case_and_whitespace(sample_sections):
    assert find_quote("we keep your   information for as long as necessary", sample_sections)
    assert find_quote("we delete everything after 30 days", sample_sections) is None


def test_valid_output_with_real_quote(sample_sections):
    f, backend = run(sample_sections, [good()])
    assert f.status == "partially_met" and f.quote_verified and not f.needs_review
    assert f.law_citation == "Sch. 1, 4.5.2"
    assert len(backend.calls) == 1
    assert "REQUIREMENT P5-R2" in backend.calls[0]


def test_invalid_json_retried_once_with_error(sample_sections):
    f, backend = run(sample_sections, ['{"status": "maybe"}', good()])
    assert len(backend.calls) == 2
    assert "previous reply was invalid" in backend.calls[1]
    assert f.status == "partially_met" and not f.needs_review


def test_two_invalid_replies_mark_needs_review(sample_sections):
    f, backend = run(sample_sections, ["not json at all"])
    assert len(backend.calls) == 2
    assert f.needs_review and "invalid_model_output" in f.flags


def test_invented_quote_is_dropped_and_flagged(sample_sections):
    f, _ = run(sample_sections, [good(status="met", evidence_quote="We delete all data after 30 days.")])
    assert f.evidence_quote == "" and not f.quote_verified
    assert "quote_not_found" in f.flags and f.needs_review


def test_citation_not_in_retrieved_law_is_replaced(sample_sections):
    f, _ = run(sample_sections, [good(law_citation="GDPR Art. 5")])
    assert "citation_not_retrieved" in f.flags
    assert f.law_citation.startswith("Sch. 1, 4.5") or f.law_citation.startswith("PIPEDA")


def test_score_weights_by_severity():
    fs = [
        {"status": "met", "severity": "high", "needs_review": False},
        {"status": "missing", "severity": "low", "needs_review": False},
        {"status": "partially_met", "severity": "medium", "needs_review": False},
        {"status": "missing", "severity": "high", "needs_review": True},
    ]
    s = compute_score(fs, {"high": 3, "medium": 2, "low": 1})
    assert s["score"] == round(100 * (3 + 1) / 6, 1)
    assert s["counts"]["needs_review"] == 1


def test_rules_baseline_runs_all_requirements(sample_sections):
    findings = asyncio.run(run_checks(sample_sections, requirements(), doc_hash="sample"))
    assert len(findings) == len(requirements())
    by_id = {f.requirement_id: f for f in findings}
    assert by_id["P5-R2"].status == "partially_met"   # "as long as necessary", no period
    assert by_id["P10-R2"].status == "missing"         # no Privacy Commissioner mention
    assert all(f.quote_verified for f in findings if f.evidence_quote)


def test_cache_is_used(sample_sections):
    store = {}
    reqs = [r for r in requirements() if r["id"] == "P5-R2"]
    b1 = ScriptedBackend([good()])
    asyncio.run(run_checks(sample_sections, reqs, doc_hash="c", backend=b1, cache=(store.get, store.__setitem__)))
    b2 = ScriptedBackend([good()])
    asyncio.run(run_checks(sample_sections, reqs, doc_hash="c", backend=b2, cache=(store.get, store.__setitem__)))
    assert len(b1.calls) == 1 and len(b2.calls) == 0
