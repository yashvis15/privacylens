import type { Finding, Principle } from "../types";

type Summary = "missing" | "partially_met" | "met" | "none";

function summarize(findings: Finding[]): Summary {
  if (!findings.length) return "none";
  if (findings.some((f) => f.status === "missing")) return "missing";
  if (findings.some((f) => f.status === "partially_met")) return "partially_met";
  return "met";
}

const STYLE: Record<Summary, { cls: string; word: string; icon: string }> = {
  met: { cls: "border-met bg-met-soft", word: "All met", icon: "✓" },
  partially_met: { cls: "border-partial bg-partial-soft", word: "Some partial", icon: "◐" },
  missing: { cls: "border-missing bg-missing-soft", word: "Gaps found", icon: "✕" },
  none: { cls: "border-line bg-page", word: "Not checked", icon: "–" },
};

export default function PrincipleGrid({
  principles, findings, selected, onSelect,
}: {
  principles: Principle[];
  findings: Finding[];
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2" role="group" aria-label="Filter by principle">
      {principles.map((p) => {
        const fs = findings.filter((f) => f.principle === p.id);
        const s = STYLE[summarize(fs)];
        const gaps = fs.filter((f) => f.status !== "met").length;
        const active = selected === p.id;
        return (
          <button
            key={p.id}
            type="button"
            onClick={() => onSelect(active ? null : p.id)}
            aria-pressed={active}
            disabled={!fs.length}
            className={`text-left rounded-md border p-2 cursor-pointer disabled:cursor-default ${s.cls} ${active ? "outline-3 outline-accent" : ""}`}
          >
            <div className="text-sm font-semibold">{p.number}. {p.name}</div>
            <div className="text-sm text-muted">
              <span aria-hidden="true">{s.icon} </span>
              {s.word}{fs.length ? ` · ${gaps} of ${fs.length} gaps` : ""}
            </div>
          </button>
        );
      })}
    </div>
  );
}
