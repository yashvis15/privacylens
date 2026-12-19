"""Build the starter test set: eval/docs/*.txt, eval/labels.csv and eval/splits.json.

    python eval/build_testset.py
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from testset_source import BASES, VARIANTS  # noqa: E402

REQS = json.loads((HERE.parent / "data" / "requirements.json").read_text())["requirements"]
HELD_OUT_VARIANTS = {"no-retention", "no-security", "mixed"}  # about a third; never look at these while tuning


def build():
    docs_dir = HERE / "docs"
    docs_dir.mkdir(exist_ok=True)
    rows, splits, para_map = [], {"dev": [], "test": []}, {}
    for base_id, base in BASES.items():
        for variant, drop, weaken in VARIANTS:
            doc_id = f"synth-{base_id}-{variant}"
            parts, met, partial, evidence = [f"# {base['title']}"], set(), set(), {}
            last_heading = None
            for p in base["paras"]:
                if p["id"] in drop:
                    continue
                src = p["weak"] if (p["id"] in weaken and "weak" in p) else p
                if p.get("h") and p["h"] != last_heading:
                    parts.append(f"## {p['h']}")
                    last_heading = p["h"]
                parts.append(src["text"])
                for r in src.get("met", []):
                    met.add(r)
                    evidence.setdefault(r, []).append(src["text"])
                for r in src.get("partial", []):
                    partial.add(r)
                    evidence.setdefault(r, []).append(src["text"])
            (docs_dir / f"{doc_id}.txt").write_text("\n\n".join(parts) + "\n")
            para_map[doc_id] = evidence
            splits["test" if variant in HELD_OUT_VARIANTS else "dev"].append(doc_id)
            for r in REQS:
                rid = r["id"]
                label = "met" if rid in met else "partially_met" if rid in partial else "missing"
                note = f"constructed: {variant}"
                rows.append({"doc_id": doc_id, "requirement_id": rid, "label": label, "note": note})
    with open(HERE / "labels.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["doc_id", "requirement_id", "label", "note"])
        w.writeheader()
        w.writerows(rows)
    (HERE / "splits.json").write_text(json.dumps(splits, indent=2) + "\n")
    # Which text satisfies each requirement, used to score document retrieval (retrieval_eval.py).
    (HERE / "evidence.json").write_text(json.dumps(para_map, indent=1) + "\n")
    n_docs = len(splits["dev"]) + len(splits["test"])
    counts = {k: sum(1 for r in rows if r["label"] == k) for k in ("met", "partially_met", "missing")}
    print(f"{n_docs} documents ({len(splits['dev'])} dev, {len(splits['test'])} held-out test), {len(rows)} labels: {counts}")


if __name__ == "__main__":
    build()
