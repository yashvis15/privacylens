from app.rag.embed import build_index, get_embedder, law_collection
from app.rag.knowledge import requirement
from app.rag.retrieve import DocumentIndex, bm25_scores, retrieve_law


def test_index_build_is_skipped_when_unchanged():
    build_index()
    assert build_index()["status"] == "up_to_date"


def test_law_retrieval_is_filtered_by_principle():
    for rid in ("P1-R1", "P5-R2", "P10-R2"):
        req = requirement(rid)
        hits = retrieve_law(req, k=3)
        assert hits and all(h.id.startswith(req["principle"] + "-") for h in hits)
        assert all(h.citation for h in hits)


def test_retention_query_hits_retention_principle():
    req = requirement("P5-R2")
    top = retrieve_law(req, k=1)[0]
    assert "4.5" in top.citation


def test_unfiltered_retention_query_ranks_p5_in_top_results():
    col = law_collection()
    res = col.query(query_embeddings=get_embedder().embed(["retention periods how long personal information is retained"]),
                    n_results=5, include=["metadatas"])
    assert "P5" in [m["principle"] for m in res["metadatas"][0]]


def test_document_index_finds_relevant_section(sample_sections):
    idx = DocumentIndex(sample_sections)
    try:
        hits = idx.search(requirement("P5-R2"), k=3, mode="hybrid")
        assert any("Retention" in h.heading for h in hits)
        assert all(0 <= h.score <= 1.0001 for h in hits)
    finally:
        idx.close()


def test_bm25_prefers_matching_doc():
    s = bm25_scores("retention period", ["we retain data for a period", "cookies and tracking"])
    assert s[0] > s[1]
