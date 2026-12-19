import time

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def wait_done(client, aid, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        a = client.get(f"/analyses/{aid}").json()
        if a["status"] in ("done", "failed"):
            return a
        time.sleep(0.2)
    raise AssertionError("analysis did not finish")


def test_health_and_meta(client):
    assert client.get("/health").json() == {"status": "ok"}
    meta = client.get("/meta").json()
    assert len(meta["principles"]) == 10 and meta["model"] == "rules-baseline"
    assert "not legal advice" in meta["disclaimer"]


def test_upload_errors(client):
    r = client.post("/documents", data={"document_type": "privacy_policy"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "no_input"
    r = client.post("/documents", files={"file": ("x.exe", b"abc", "application/octet-stream")})
    assert r.json()["detail"]["code"] == "unsupported_type"
    r = client.post("/documents", data={"text": "short", "document_type": "privacy_policy"})
    assert r.json()["detail"]["code"] == "no_text"
    r = client.post("/documents", data={"text": "x" * 500, "document_type": "banana"})
    assert r.json()["detail"]["code"] == "bad_document_type"


def test_full_flow(client, sample_text):
    r = client.post("/documents", files={"file": ("policy.txt", sample_text.encode(), "text/plain")},
                    data={"document_type": "privacy_policy"})
    assert r.status_code == 201
    did = r.json()["id"]
    assert client.get(f"/documents/{did}").json()["sections"]

    r = client.post(f"/documents/{did}/analyze", json={"principles": ["P5", "P10"]})
    assert r.status_code == 202
    aid = r.json()["analysis_id"]
    a = wait_done(client, aid)
    assert a["status"] == "done", a.get("error")
    assert a["progress"]["done"] == a["progress"]["total"] == 7
    assert set(a["done_principles"]) == {"P5", "P10"}
    findings = a["findings"]
    assert all(f["review_status"] == "pending" for f in findings)

    # Nothing approved yet -> empty report
    rep = client.get(f"/analyses/{aid}/report").json()
    assert rep["groups"] == [] and rep["score"] is None

    f0, f1 = findings[0], findings[1]
    assert client.patch(f"/findings/{f0['id']}", json={"action": "approve"}).json()["review_status"] == "approved"
    r = client.patch(f"/findings/{f1['id']}", json={"action": "reject"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "reason_required"
    r = client.patch(f"/findings/{f1['id']}", json={"action": "reject", "reason": "Quote is out of context"})
    assert r.json()["review_status"] == "rejected"
    r = client.patch(f"/findings/{f0['id']}", json={"action": "edit", "suggested_fix": "Say 24 months."})
    assert r.json()["suggested_fix"] == "Say 24 months." and r.json()["edited"]

    audit = client.get(f"/analyses/{aid}/audit").json()
    assert [x["action"] for x in audit] == ["approve", "reject", "edit"]

    rep = client.get(f"/analyses/{aid}/report").json()
    ids = [f["requirement_id"] for g in rep["groups"] for f in g["findings"]]
    assert ids == [f0["requirement_id"]]
    assert rep["footer"]["prompt_version"] and "legal advice" in rep["footer"]["disclaimer"]

    md = client.get(f"/analyses/{aid}/report?format=markdown")
    assert md.status_code == 200 and "# PrivacyLens compliance report" in md.text and "Say 24 months." in md.text
    pdf = client.get(f"/analyses/{aid}/report?format=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_bulk_approve_and_sample(client):
    did = client.post("/documents/sample").json()["id"]
    aid = client.post(f"/documents/{did}/analyze", json={}).json()["analysis_id"]
    a = wait_done(client, aid)
    r = client.post(f"/analyses/{aid}/bulk-approve", json={"min_confidence": 0.6, "statuses": ["met"]}).json()
    expected = [f for f in a["findings"] if f["status"] == "met" and f["confidence"] >= 0.6 and not f["needs_review"]]
    assert r["approved"] == len(expected) > 0


def test_not_found_and_validation(client):
    assert client.get("/analyses/nope").status_code == 404
    assert client.patch("/findings/nope", json={"action": "approve"}).status_code == 404
    did = client.post("/documents/sample").json()["id"]
    r = client.post(f"/documents/{did}/analyze", json={"principles": ["P99"]})
    assert r.json()["detail"]["code"] == "no_principles"


def test_retention_purge(client):
    from app import db
    from app.main import purge_expired

    did = client.post("/documents/sample").json()["id"]
    with db.connect() as c:
        c.execute("UPDATE documents SET expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (did,))
    assert purge_expired() >= 1
    assert client.get(f"/documents/{did}").status_code == 404
