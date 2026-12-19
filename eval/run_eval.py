"""Run the checker on the labeled test set and score it.

    python eval/run_eval.py --split test                 # final numbers (held-out)
    python eval/run_eval.py --split dev --prompt checker_v3
    LLM_BACKEND=ollama LLM_MODEL=granite3.3:8b python eval/run_eval.py --split test

A "missing" or "partially_met" finding counts as a flagged gap (positive class).
Writes eval/results/<prompt>__<model>__<split>.csv, eval/results/summary.json (shown on the
Evaluation page) and charts in eval/charts/.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app.agent.checker import run_checks  # noqa: E402
from app.agent.llm import get_backend  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.ingest.parse import parse_bytes  # noqa: E402
from app.rag.knowledge import requirements  # noqa: E402


def load_labels() -> dict[str, dict[str, str]]:
    labels: dict[str, dict[str, str]] = {}
    with open(HERE / "labels.csv") as f:
        for row in csv.DictReader(f):
            labels.setdefault(row["doc_id"], {})[row["requirement_id"]] = row["label"]
    return labels


def doc_path(doc_id: str) -> Path:
    for ext in (".txt", ".md", ".pdf", ".docx", ".html"):
        p = HERE / "docs" / f"{doc_id}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(doc_id)


async def predict(doc_ids: list[str], prompt_version: str) -> tuple[list[dict], float]:
    backend = get_backend()
    reqs = requirements()
    rows, total_s = [], 0.0
    for doc_id in doc_ids:
        p = doc_path(doc_id)
        parsed = parse_bytes(p.read_bytes(), p.name)
        sections = parsed.to_dict()["sections"]
        t = time.perf_counter()
        findings = await run_checks(sections, reqs, doc_hash=doc_id, prompt_version=prompt_version, backend=backend)
        dt = time.perf_counter() - t
        total_s += dt
        for f in findings:
            rows.append({
                "doc_id": doc_id, "requirement_id": f.requirement_id, "principle": f.principle,
                "predicted": f.status, "confidence": f.confidence, "needs_review": f.needs_review,
                "quote": f.evidence_quote, "quote_verified": f.quote_verified, "flags": "|".join(f.flags),
                "model_quote_invalid": "quote_not_found" in f.flags,
            })
        print(f"  {doc_id}: {dt:.2f}s")
    return rows, total_s / max(1, len(doc_ids))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--prompt", default=None, help="prompt version, e.g. checker_v2")
    ap.add_argument("--no-summary", action="store_true", help="don't overwrite results/summary.json")
    args = ap.parse_args()

    s = get_settings()
    prompt_version = args.prompt or s.prompt_version
    backend_name = get_backend().name
    splits = json.loads((HERE / "splits.json").read_text())
    doc_ids = splits["dev"] + splits["test"] if args.split == "all" else splits[args.split]
    labels = load_labels()

    print(f"Running {backend_name} / {prompt_version} / {s.retrieval_mode} on {len(doc_ids)} {args.split} documents")
    rows, sec_per_doc = asyncio.run(predict(doc_ids, prompt_version))
    for r in rows:
        r["label"] = labels[r["doc_id"]][r["requirement_id"]]

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{prompt_version}__{backend_name}__{s.retrieval_mode}__{args.split}")
    csv_path = out_dir / f"{slug}.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"Saved predictions to {csv_path.relative_to(HERE.parent)}")

    from analyze import analyze  # noqa: E402

    meta = {
        "prompt_version": prompt_version, "model": backend_name, "retrieval_mode": s.retrieval_mode,
        "date": date.today().isoformat(), "split": args.split, "documents": len(doc_ids),
        "requirements": len(requirements()),
        "synthetic": all(d.startswith("synth-") for d in doc_ids),
    }
    analyze(csv_path, meta, sec_per_doc, write_summary=not args.no_summary)


if __name__ == "__main__":
    main()
