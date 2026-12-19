"""Retrieval experiment: does the retriever find the right passages? (vector vs hybrid, several k)

    python eval/retrieval_eval.py --split dev

Document recall@k: share of (document, requirement) pairs with known evidence where at least one
of the top-k retrieved sections contains that evidence text.
Law hit@k: share of requirements where a top-k law chunk contains a clause named in source_section.
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app.ingest.parse import parse_bytes  # noqa: E402
from app.rag.embed import get_embedder  # noqa: E402
from app.rag.knowledge import requirements  # noqa: E402
from app.rag.retrieve import DocumentIndex, retrieve_law  # noqa: E402

KS = [1, 3, 5]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    args = ap.parse_args()
    splits = json.loads((HERE / "splits.json").read_text())
    evidence = json.loads((HERE / "evidence.json").read_text())
    reqs = requirements()
    out = {"embedder": get_embedder().name, "split": args.split, "doc_recall": {}, "law_hit": {}}

    for mode in ("vector", "hybrid"):
        hits = {k: 0 for k in KS}
        total = 0
        for doc_id in splits[args.split]:
            p = HERE / "docs" / f"{doc_id}.txt"
            sections = parse_bytes(p.read_bytes(), p.name).to_dict()["sections"]
            idx = DocumentIndex(sections)
            try:
                for r in reqs:
                    ev = evidence[doc_id].get(r["id"])
                    if not ev:
                        continue
                    total += 1
                    ranked = idx.search(r, k=max(KS), mode=mode)
                    for k in KS:
                        if any(any(e[:60] in h.text for e in ev) for h in ranked[:k]):
                            hits[k] += 1
            finally:
                idx.close()
        out["doc_recall"][mode] = {f"@{k}": round(hits[k] / total, 3) for k in KS} | {"pairs": total}

        law = {k: 0 for k in KS}
        for r in reqs:
            clauses = re.findall(r"\d+\.\d+(?:\.\d+)?|s\. ?\d+(?:\.\d+)?", r["source_section"])
            ranked = retrieve_law(r, k=max(KS), mode=mode)
            for k in KS:
                if any(any(c in h.citation for c in clauses) for h in ranked[:k]):
                    law[k] += 1
        out["law_hit"][mode] = {f"@{k}": round(law[k] / len(reqs), 3) for k in KS}

    print(json.dumps(out, indent=2))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"retrieval_{out['embedder']}_{args.split}.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
