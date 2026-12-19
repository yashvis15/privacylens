import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import PrincipleGrid from "../components/PrincipleGrid";
import ScoreRing from "../components/ScoreRing";
import { Empty, ErrorState, Loading } from "../components/States";
import { ReviewBadge, SeverityBadge, StatusBadge } from "../components/StatusBadge";
import { useAnalysis, useMeta } from "../components/useAnalysis";
import type { Finding } from "../types";

type SortKey = "severity" | "principle" | "confidence";
const SEV = { high: 0, medium: 1, low: 2 };
const STAT = { missing: 0, partially_met: 1, met: 2 };

export default function Results() {
  const { id } = useParams();
  const { meta } = useMeta();
  const { analysis: a, error } = useAnalysis(id);
  const [principle, setPrinciple] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("all");
  const [sort, setSort] = useState<SortKey>("severity");

  const list = useMemo(() => {
    if (!a) return [];
    let fs = a.findings.filter((f) => !principle || f.principle === principle);
    if (status === "needs_review") fs = fs.filter((f) => f.needs_review);
    else if (status !== "all") fs = fs.filter((f) => f.status === status);
    const order = (f: Finding) => Number(f.principle.slice(1)) * 100 + Number(f.requirement_id.split("-R")[1]);
    return [...fs].sort((x, y) =>
      sort === "severity" ? SEV[x.severity] - SEV[y.severity] || STAT[x.status] - STAT[y.status] || order(x) - order(y)
        : sort === "confidence" ? x.confidence - y.confidence
          : order(x) - order(y));
  }, [a, principle, status, sort]);

  if (error) return <ErrorState message={error} action={<Link className="btn btn-secondary" to="/">Back to upload</Link>} />;
  if (!a || !meta) return <Loading />;
  if (a.status !== "done") {
    return <ErrorState title="Results are not ready yet" message="The analysis is still running." action={<Link className="btn btn-primary" to={`/analyses/${id}/progress`}>View progress</Link>} />;
  }

  const counts = a.score!.counts;
  const cards = [
    { key: "met", label: "Met", n: counts.met, status: "met" as const },
    { key: "partially_met", label: "Partially met", n: counts.partially_met, status: "partially_met" as const },
    { key: "missing", label: "Missing", n: counts.missing, status: "missing" as const },
    { key: "needs_review", label: "Needs review", n: counts.needs_review, status: "needs_review" as const },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-lg">Results</h1>
          <p className="text-muted text-sm">{a.findings.length} requirements checked · {a.reviewed} of {a.findings.length} reviewed</p>
        </div>
        <div className="flex gap-2">
          <Link className="btn btn-primary" to={`/analyses/${id}/review`}>Review findings</Link>
          <Link className="btn btn-secondary" to={`/analyses/${id}/report`}>View report</Link>
        </div>
      </div>

      <div className="grid md:grid-cols-[auto_1fr] gap-4">
        <div className="card p-5 flex flex-col items-center justify-center">
          <ScoreRing score={a.score!.score} />
          <p className="text-sm text-muted mt-2 text-center max-w-48">Before review. Weighted by severity; partially met counts half.</p>
        </div>
        <div className="grid grid-cols-2 gap-3">
          {cards.map((c) => (
            <button key={c.key} type="button" onClick={() => setStatus(status === c.key ? "all" : c.key)} aria-pressed={status === c.key}
              className={`card p-4 text-left cursor-pointer ${status === c.key ? "outline-3 outline-accent" : ""}`}>
              <div className="text-[2rem] font-bold leading-none mb-2">{c.n}</div>
              <StatusBadge status={c.status} />
            </button>
          ))}
        </div>
      </div>

      <section aria-labelledby="principles-h">
        <h2 id="principles-h" className="font-semibold mb-2">By principle</h2>
        <PrincipleGrid principles={meta.principles} findings={a.findings} selected={principle} onSelect={setPrinciple} />
      </section>

      <section aria-labelledby="findings-h" className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 id="findings-h" className="font-semibold">Findings ({list.length})</h2>
          <div className="flex gap-2 items-center text-sm">
            <label htmlFor="status-filter">Status</label>
            <select id="status-filter" className="field !w-auto !py-1" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">All</option>
              <option value="missing">Missing</option>
              <option value="partially_met">Partially met</option>
              <option value="met">Met</option>
              <option value="needs_review">Needs review</option>
            </select>
            <label htmlFor="sort">Sort by</label>
            <select id="sort" className="field !w-auto !py-1" value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
              <option value="severity">Severity</option>
              <option value="principle">Principle</option>
              <option value="confidence">Confidence (lowest first)</option>
            </select>
            {(principle || status !== "all") && (
              <button className="text-accent underline cursor-pointer" onClick={() => { setPrinciple(null); setStatus("all"); }}>Clear filters</button>
            )}
          </div>
        </div>
        {list.length === 0 ? <Empty>No findings match these filters.</Empty> : (
          <ul className="space-y-2">
            {list.map((f) => (
              <li key={f.id} className="card p-4">
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <StatusBadge status={f.status} />
                  {f.needs_review && <StatusBadge status="needs_review" />}
                  <SeverityBadge severity={f.severity} />
                  <ReviewBadge status={f.review_status} />
                  <span className="text-sm text-muted ml-auto">{f.requirement_id} · {f.principle_name}</span>
                </div>
                <p className="font-semibold">{f.requirement_text}</p>
                <p className="text-sm text-muted mt-1">{f.explanation}</p>
                <div className="mt-2 flex justify-between items-center text-sm">
                  <span>Law: {f.law_citation}</span>
                  <Link to={`/analyses/${id}/review?finding=${f.id}`}>Review this finding</Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
