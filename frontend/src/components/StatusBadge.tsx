import type { ReviewStatus, Severity, Status } from "../types";

const STATUS: Record<Status | "needs_review", { label: string; cls: string; icon: string }> = {
  met: { label: "Met", cls: "text-met bg-met-soft border-met", icon: "✓" },
  partially_met: { label: "Partially met", cls: "text-partial bg-partial-soft border-partial", icon: "◐" },
  missing: { label: "Missing", cls: "text-missing bg-missing-soft border-missing", icon: "✕" },
  needs_review: { label: "Needs review", cls: "text-review bg-review-soft border-review", icon: "?" },
};

export function StatusBadge({ status }: { status: Status | "needs_review" }) {
  const s = STATUS[status];
  return (
    <span className={`inline-flex items-center gap-1 rounded-sm border px-2 py-0.5 text-sm font-semibold ${s.cls}`}>
      <span aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  );
}

export function statusLabel(status: Status) {
  return STATUS[status].label;
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const bars = { high: 3, medium: 2, low: 1 }[severity];
  return (
    <span className="inline-flex items-center gap-1.5 rounded-sm border border-line-strong px-2 py-0.5 text-sm">
      <span aria-hidden="true" className="inline-flex items-end gap-px h-3">
        {[1, 2, 3].map((i) => (
          <span key={i} className={`w-1 ${i <= bars ? "bg-ink" : "bg-line"}`} style={{ height: `${i * 4}px` }} />
        ))}
      </span>
      {severity[0].toUpperCase() + severity.slice(1)} severity
    </span>
  );
}

export function ReviewBadge({ status }: { status: ReviewStatus }) {
  const map = {
    pending: { label: "Pending review", cls: "text-muted border-line-strong", icon: "○" },
    approved: { label: "Approved", cls: "text-met border-met", icon: "✓" },
    rejected: { label: "Rejected", cls: "text-missing border-missing", icon: "✕" },
  }[status];
  return (
    <span className={`inline-flex items-center gap-1 rounded-sm border px-2 py-0.5 text-sm ${map.cls}`}>
      <span aria-hidden="true">{map.icon}</span>
      {map.label}
    </span>
  );
}
