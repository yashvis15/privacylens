"""Metrics and charts from a predictions CSV (pandas + scikit-learn + matplotlib).

    python eval/analyze.py eval/results/<file>.csv      # re-analyze an existing run
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support  # noqa: E402

HERE = Path(__file__).resolve().parent
CHARTS = HERE / "charts"
LAW = json.loads((HERE.parent / "data" / "pipeda_law.json").read_text())
NAMES = {p["id"]: p["name"] for p in LAW["principles"]}
ORDER = [f"P{i}" for i in range(1, 11)]
STATUSES = ["met", "partially_met", "missing"]

INK, MUTED, ACCENT, LINE = "#1f2328", "#57606a", "#1f5fbf", "#dde1e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": LINE, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "figure.dpi": 150,
})


def gap(s: pd.Series) -> pd.Series:
    return (s != "met").astype(int)


def metrics(df: pd.DataFrame) -> dict:
    p, r, f, _ = precision_recall_fscore_support(gap(df["label"]), gap(df["predicted"]), average="binary", zero_division=0)
    return {"precision": round(float(p), 4), "recall": round(float(r), 4), "f1": round(float(f), 4),
            "support": int(gap(df["label"]).sum())}


def by_principle(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pid in ORDER:
        sub = df[df["principle"] == pid]
        if len(sub):
            rows.append({"principle": pid, "name": NAMES[pid], **metrics(sub)})
    return pd.DataFrame(rows)


def chart_f1(table: pd.DataFrame, title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.6))
    labels = [f"{p[1:]}. {n}" for p, n in zip(table["principle"], table["name"])]
    bars = ax.barh(labels[::-1], table["f1"][::-1], color=ACCENT, height=0.6)
    ax.bar_label(bars, labels=[f"{v:.2f}" for v in table["f1"][::-1]], padding=3, color=INK, fontsize=9)
    ax.set_xlim(0, 1.08)
    ax.set_xlabel("F1 for flagging gaps")
    ax.set_title(title, loc="left", color=INK, fontsize=11, fontweight="bold")
    ax.grid(axis="x", color=LINE, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_confusion(df: pd.DataFrame, title: str, path: Path) -> None:
    cm = confusion_matrix(df["label"], df["predicted"], labels=STATUSES)
    fig, ax = plt.subplots(figsize=(4.6, 3.8))
    ax.imshow(cm, cmap="Blues")
    names = ["Met", "Partially met", "Missing"]
    ax.set_xticks(range(3), names)
    ax.set_yticks(range(3), names)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Hand label")
    for i in range(3):
        for j in range(3):
            ax.text(j, i, cm[i, j], ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else INK)
    ax.set_title(title, loc="left", color=INK, fontsize=11, fontweight="bold")
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_versions(split: str, path: Path) -> bool:
    """Grouped bars comparing every saved run on the same split (prompt / model / retrieval)."""
    runs = []
    for csv_path in sorted((HERE / "results").glob(f"*__{split}.csv")):
        df = pd.read_csv(csv_path, keep_default_na=False)
        runs.append((csv_path.stem.rsplit("__", 1)[0].replace("__", "\n"), metrics(df)))
    if len(runs) < 2:
        return False
    fig, ax = plt.subplots(figsize=(max(6, 1.8 * len(runs)), 3.6))
    width = 0.26
    shades = ["#9db8e3", "#5b88cf", ACCENT]
    for k, (metric, shade) in enumerate(zip(["precision", "recall", "f1"], shades)):
        xs = [i + (k - 1) * width for i in range(len(runs))]
        ax.bar(xs, [m[metric] for _, m in runs], width, label=metric.capitalize(), color=shade)
    ax.set_xticks(range(len(runs)), [n for n, _ in runs], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.legend(frameon=False, ncol=3, loc="upper left")
    ax.set_title(f"Runs compared ({split} split)", loc="left", color=INK, fontsize=11, fontweight="bold")
    ax.grid(axis="y", color=LINE, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def misses(df: pd.DataFrame) -> pd.DataFrame:
    fn = df[(gap(df["label"]) == 1) & (gap(df["predicted"]) == 0)].assign(error="false_negative")
    fp = df[(gap(df["label"]) == 0) & (gap(df["predicted"]) == 1)].assign(error="false_positive")
    return pd.concat([fn, fp])[["error", "doc_id", "requirement_id", "label", "predicted", "quote", "flags"]]


def analyze(csv_path: Path, meta: dict, sec_per_doc: float | None = None, write_summary: bool = True) -> dict:
    CHARTS.mkdir(exist_ok=True)
    df = pd.read_csv(csv_path, keep_default_na=False)
    overall = metrics(df)
    table = by_principle(df)
    quoted = df[df["quote"] != ""]
    attempted = len(quoted) + int(df["model_quote_invalid"].astype(str).eq("True").sum())
    overall["quote_valid_rate"] = round(len(quoted) / attempted, 4) if attempted else 1.0
    overall["seconds_per_doc"] = round(sec_per_doc or 0.0, 3)
    overall["three_class_accuracy"] = round(float((df["label"] == df["predicted"]).mean()), 4)

    split = meta["split"]
    chart_f1(table, f"F1 by principle ({meta['model']}, {split})", CHARTS / f"f1_by_principle_{split}.png")
    chart_confusion(df, f"Confusion matrix ({split})", CHARTS / f"confusion_matrix_{split}.png")
    charts = [f"f1_by_principle_{split}.png", f"confusion_matrix_{split}.png"]
    if chart_versions(split, CHARTS / f"runs_compared_{split}.png"):
        charts.append(f"runs_compared_{split}.png")

    miss = misses(df)
    miss.to_csv(csv_path.with_name(csv_path.stem + "__misses.csv"), index=False)

    print("\nOverall (gap = missing or partially met):", json.dumps(overall))
    print(table.to_string(index=False))
    print(f"\n{len(miss)} misses written next to the predictions file.")

    summary = {"run": meta, "overall": overall, "by_principle": table.to_dict(orient="records"), "charts": charts,
               "notes": ("Starter test set of constructed documents with known, deliberately removed sections. "
                         "Add hand-labeled real policies before quoting these numbers anywhere.")
               if meta.get("synthetic") else ""}
    if write_summary:
        (HERE / "results" / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    path = Path(sys.argv[1])
    parts = path.stem.split("__")
    meta = {"prompt_version": parts[0], "model": parts[1], "retrieval_mode": parts[2], "split": parts[3],
            "date": "", "documents": 0, "requirements": 32, "synthetic": True}
    analyze(path, meta, write_summary=False)
