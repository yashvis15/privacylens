import re

from app.rag.knowledge import chunk_law, chunk_words, load_law, principles, requirements


def test_ten_principles():
    assert [p["id"] for p in principles()] == [f"P{i}" for i in range(1, 11)]


def test_every_principle_has_requirements_and_valid_fields():
    ids = set()
    for r in requirements():
        assert re.fullmatch(r"P\d+-R\d+", r["id"])
        assert r["id"] not in ids
        ids.add(r["id"])
        assert r["severity"] in {"high", "medium", "low"}
        assert r["source_section"]
        for pats in r["patterns"].values():
            for p in pats:
                re.compile(p)
    assert {r["principle"] for r in requirements()} == {p["id"] for p in principles()}


def test_requirement_filter():
    assert all(r["principle"] == "P5" for r in requirements(["P5"]))


def test_chunk_words_overlap():
    words = [str(i) for i in range(10)]
    chunks = chunk_words(words, size=4, overlap=1)
    assert chunks[0] == ["0", "1", "2", "3"] and chunks[1][0] == "3"
    assert chunks[-1][-1] == "9"


def test_law_chunks_are_tagged_and_cover_every_clause():
    chunks = chunk_law()
    law = load_law()
    all_sections = {(p["id"], c["section"]) for p in law["principles"] for c in p["clauses"]}
    covered = {(c.principle, s) for c in chunks for s in c.sections}
    assert all_sections == covered
    for c in chunks:
        assert c.id.startswith(c.principle + "-")
        assert c.metadata()["principle"] == c.principle
