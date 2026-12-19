import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import ScoreRing from "../components/ScoreRing";
import { Empty, ErrorState, Loading } from "../components/States";
import { SeverityBadge, StatusBadge } from "../components/StatusBadge";
import type { Report as ReportT } from "../types";

export default function Report() {
  const { id } = useParams();
  const [r, setR] = useState<ReportT | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.report(id!).then(setR).catch((e: Error) => setError(e.message));
  }, [id]);

  if (error) return <ErrorState message={error} action={<Link className="btn btn-secondary" to={`/analyses/${id}`}>Back to results</Link>} />;
  if (!r) return <Loading label="Building report…" />;

  async function copySummary() {
    const lines = [
      `PrivacyLens report for ${r!.document.filename}`,
      `Score: ${r!.score ?? "n/a"} / 100`,
      r!.summary,
      ...r!.groups.flatMap((g) => g.findings.filter((f) => f.status !== "met").map((f) => `- ${f.requirement_id} (${f.severity}): ${f.requirement_text} [${f.law_citation}]`)),
      "Guidance, not legal advice.",
    ];
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-lg">Compliance report</h1>
          <p className="text-sm text-muted">{r.document.filename} · {r.reviewed} of {r.total_findings} findings reviewed</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a className="btn btn-primary" href={api.reportUrl(id!, "pdf")} download>Download PDF</a>
          <a className="btn btn-secondary" href={api.reportUrl(id!, "markdown")} download>Download Markdown</a>
          <button className="btn btn-secondary" onClick={copySummary} aria-live="polite">{copied ? "Copied" : "Copy summary"}</button>
        </div>
      </div>

      {r.reviewed < r.total_findings && (
        <p className="rounded-md border border-partial bg-partial-soft p-3 text-sm" role="note">
          <span aria-hidden="true">! </span>{r.total_findings - r.reviewed} findings are still waiting for review and are not in this report.{" "}
          <Link to={`/analyses/${id}/review`}>Continue reviewing</Link>
        </p>
      )}

      <section className="card p-5 flex flex-col sm:flex-row gap-5 items-center">
        <ScoreRing score={r.score} size={120} />
        <div>
          <h2 className="font-semibold mb-1">Summary</h2>
          <p>{r.summary}</p>
        </div>
      </section>

      {r.groups.length === 0 ? (
        <Empty>No findings have been approved yet. <Link to={`/analyses/${id}/review`}>Review findings</Link> to build the report.</Empty>
      ) : r.groups.map((g) => (
        <section key={g.principle} className="space-y-2" aria-labelledby={`g-${g.principle}`}>
          <h2 id={`g-${g.principle}`} className="font-semibold border-b border-line pb-1">{g.principle.slice(1)}. {g.name}</h2>
          {g.findings.map((f) => (
            <article key={f.requirement_id} className="card p-4 space-y-2">
              <div className="flex flex-wrap gap-2 items-center">
                <StatusBadge status={f.status} />
                <SeverityBadge severity={f.severity} />
                <span className="text-sm text-muted ml-auto">{f.requirement_id}</span>
              </div>
              <p className="font-semibold">{f.requirement_text}</p>
              {f.evidence_quote && <blockquote className="border-l-4 border-line-strong pl-3 italic">“{f.evidence_quote}”</blockquote>}
              <p className="text-sm"><strong>Law:</strong> {f.law_citation}</p>
              <p className="text-sm"><strong>Why:</strong> {f.explanation}</p>
              {f.suggested_fix && <p className="text-sm"><strong>Suggested fix:</strong> {f.suggested_fix}</p>}
              {f.reviewer_note && <p className="text-sm text-muted"><strong>Reviewer note:</strong> {f.reviewer_note}</p>}
            </article>
          ))}
        </section>
      ))}

      <footer className="text-sm text-muted border-t border-line pt-3 space-y-1">
        <p>Model: {r.footer.model} · Prompt: {r.footer.prompt_version} · Retrieval: {r.footer.retrieval_mode} · Date: {r.footer.date}</p>
        <p>{r.footer.disclaimer}</p>
      </footer>
    </div>
  );
}
