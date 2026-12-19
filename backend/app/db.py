"""SQLite storage: documents, analyses, findings, the review audit trail and the model-call cache.

Plain SQL on purpose: the schema is small and easy to read.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id            TEXT PRIMARY KEY,
    filename      TEXT NOT NULL,
    kind          TEXT NOT NULL,
    document_type TEXT NOT NULL,
    parser        TEXT NOT NULL,
    sha256        TEXT NOT NULL,
    size_bytes    INTEGER NOT NULL,
    sections_json TEXT NOT NULL,
    file_path     TEXT,
    is_sample     INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    expires_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
    id              TEXT PRIMARY KEY,
    document_id     TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    status          TEXT NOT NULL CHECK (status IN ('queued','running','done','failed')),
    step            TEXT NOT NULL DEFAULT 'queued',
    progress_done   INTEGER NOT NULL DEFAULT 0,
    progress_total  INTEGER NOT NULL DEFAULT 0,
    principles_json TEXT NOT NULL,
    done_principles_json TEXT NOT NULL DEFAULT '[]',
    prompt_version  TEXT NOT NULL,
    model           TEXT NOT NULL,
    retrieval_mode  TEXT NOT NULL,
    error           TEXT,
    created_at      TEXT NOT NULL,
    started_at      TEXT,
    finished_at     TEXT
);
CREATE TABLE IF NOT EXISTS findings (
    id                 TEXT PRIMARY KEY,
    analysis_id        TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    requirement_id     TEXT NOT NULL,
    principle          TEXT NOT NULL,
    severity           TEXT NOT NULL,
    status             TEXT NOT NULL,
    confidence         REAL NOT NULL,
    needs_review       INTEGER NOT NULL DEFAULT 0,
    data_json          TEXT NOT NULL,
    review_status      TEXT NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending','approved','rejected')),
    reviewer_note      TEXT,
    reject_reason      TEXT,
    edited_explanation TEXT,
    edited_fix         TEXT,
    edited_status      TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_findings_analysis ON findings(analysis_id);
CREATE TABLE IF NOT EXISTS review_actions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id  TEXT NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    analysis_id TEXT NOT NULL,
    action      TEXT NOT NULL,
    reason      TEXT,
    note        TEXT,
    before_json TEXT,
    after_json  TEXT,
    reviewer    TEXT,
    created_at  TEXT NOT NULL
);
-- Reviewer verdicts kept after documents expire (no document text), used as extra labeled data.
CREATE TABLE IF NOT EXISTS review_feedback (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    requirement_id TEXT NOT NULL,
    model_status   TEXT NOT NULL,
    verdict        TEXT NOT NULL,
    corrected_status TEXT,
    reason         TEXT,
    prompt_version TEXT,
    model          TEXT,
    created_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_cache (
    key        TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def db_path() -> Path:
    s = get_settings()
    p = s.resolve(s.db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


@contextmanager
def connect():
    conn = sqlite3.connect(db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.execute("PRAGMA journal_mode = WAL")
        c.executescript(SCHEMA)


# --------------------------------------------------------------------------- documents


def create_document(*, filename: str, kind: str, document_type: str, parser: str, sha256: str,
                    size_bytes: int, sections: list[dict], file_path: str | None, is_sample: bool = False) -> str:
    did = new_id("doc")
    expires = (datetime.now(UTC) + timedelta(hours=get_settings().retention_hours)).isoformat(timespec="seconds")
    with connect() as c:
        c.execute(
            "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (did, filename, kind, document_type, parser, sha256, size_bytes, json.dumps(sections), file_path,
             int(is_sample), now(), expires),
        )
    return did


def get_document(did: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM documents WHERE id = ?", (did,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["sections"] = json.loads(d.pop("sections_json"))
    return d


def expired_documents(at: str | None = None) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT id, file_path FROM documents WHERE expires_at <= ?", (at or now(),)).fetchall()
    return [dict(r) for r in rows]


def delete_document(did: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM documents WHERE id = ?", (did,))


# --------------------------------------------------------------------------- analyses


def create_analysis(document_id: str, principles: list[str], total: int, prompt_version: str,
                    model: str, retrieval_mode: str) -> str:
    aid = new_id("an")
    with connect() as c:
        c.execute(
            "INSERT INTO analyses (id, document_id, status, step, progress_total, principles_json, prompt_version,"
            " model, retrieval_mode, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (aid, document_id, "queued", "queued", total, json.dumps(principles), prompt_version, model,
             retrieval_mode, now()),
        )
    return aid


def update_analysis(aid: str, **fields) -> None:
    if "done_principles" in fields:
        fields["done_principles_json"] = json.dumps(fields.pop("done_principles"))
    cols = ", ".join(f"{k} = ?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE analyses SET {cols} WHERE id = ?", (*fields.values(), aid))


def get_analysis(aid: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM analyses WHERE id = ?", (aid,)).fetchone()
    if not row:
        return None
    a = dict(row)
    a["principles"] = json.loads(a.pop("principles_json"))
    a["done_principles"] = json.loads(a.pop("done_principles_json"))
    return a


# --------------------------------------------------------------------------- findings


def insert_findings(aid: str, findings: list[dict]) -> None:
    ts = now()
    with connect() as c:
        c.executemany(
            "INSERT INTO findings (id, analysis_id, requirement_id, principle, severity, status, confidence,"
            " needs_review, data_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [
                (new_id("f"), aid, f["requirement_id"], f["principle"], f["severity"], f["status"], f["confidence"],
                 int(f["needs_review"]), json.dumps(f), ts, ts)
                for f in findings
            ],
        )


def _finding_row(row: sqlite3.Row) -> dict:
    r = dict(row)
    data = json.loads(r.pop("data_json"))
    out = {**data, "id": r["id"], "analysis_id": r["analysis_id"], "review_status": r["review_status"],
           "reviewer_note": r["reviewer_note"], "reject_reason": r["reject_reason"],
           "original_status": data["status"], "edited": False, "updated_at": r["updated_at"]}
    if r["edited_explanation"] is not None:
        out["explanation"], out["edited"] = r["edited_explanation"], True
    if r["edited_fix"] is not None:
        out["suggested_fix"], out["edited"] = r["edited_fix"], True
    if r["edited_status"] is not None:
        out["status"], out["edited"] = r["edited_status"], True
    return out


def list_findings(aid: str) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM findings WHERE analysis_id = ? ORDER BY requirement_id", (aid,)).fetchall()
    order = {f"P{i}": i for i in range(1, 11)}
    out = [_finding_row(r) for r in rows]
    out.sort(key=lambda f: (order.get(f["principle"], 99), int(f["requirement_id"].split("-R")[1])))
    return out


def get_finding(fid: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM findings WHERE id = ?", (fid,)).fetchone()
    return _finding_row(row) if row else None


def review_finding(fid: str, action: str, *, reason: str | None = None, note: str | None = None,
                   explanation: str | None = None, suggested_fix: str | None = None, status: str | None = None,
                   reviewer: str | None = None) -> dict:
    before = get_finding(fid)
    if before is None:
        raise KeyError(fid)
    sets: dict = {"updated_at": now()}
    if note is not None:
        sets["reviewer_note"] = note
    if action == "approve":
        sets.update(review_status="approved", reject_reason=None)
    elif action == "reject":
        sets.update(review_status="rejected", reject_reason=reason)
    elif action == "reset":
        sets.update(review_status="pending", reject_reason=None)
    elif action == "edit":
        if explanation is not None:
            sets["edited_explanation"] = explanation
        if suggested_fix is not None:
            sets["edited_fix"] = suggested_fix
        if status is not None:
            sets["edited_status"] = status
    cols = ", ".join(f"{k} = ?" for k in sets)
    with connect() as c:
        c.execute(f"UPDATE findings SET {cols} WHERE id = ?", (*sets.values(), fid))
    after = get_finding(fid)
    with connect() as c:
        c.execute(
            "INSERT INTO review_actions (finding_id, analysis_id, action, reason, note, before_json, after_json,"
            " reviewer, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (fid, before["analysis_id"], action, reason, note,
             json.dumps({k: before[k] for k in ("status", "review_status", "explanation", "suggested_fix")}),
             json.dumps({k: after[k] for k in ("status", "review_status", "explanation", "suggested_fix")}),
             reviewer, now()),
        )
        if action in ("approve", "reject"):
            c.execute(
                "INSERT INTO review_feedback (requirement_id, model_status, verdict, corrected_status, reason,"
                " prompt_version, model, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (after["requirement_id"], after["original_status"], action, after["status"] if after["edited"] else None,
                 reason, after.get("prompt_version"), after.get("model"), now()),
            )
    return after


def review_actions(aid: str) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM review_actions WHERE analysis_id = ? ORDER BY id", (aid,)).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- cache


def cache_get(key: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT value_json FROM llm_cache WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value_json"]) if row else None


def cache_set(key: str, value: dict) -> None:
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO llm_cache VALUES (?,?,?)", (key, json.dumps(value), now()))


def cache_prune(older_than_hours: int) -> None:
    cutoff = (datetime.now(UTC) - timedelta(hours=older_than_hours)).isoformat(timespec="seconds")
    with connect() as c:
        c.execute("DELETE FROM llm_cache WHERE created_at <= ?", (cutoff,))
