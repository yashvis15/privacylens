import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ErrorState } from "../components/States";
import { useMeta } from "../components/useAnalysis";
import type { Analysis } from "../types";

const STEPS = [
  { id: "parsing", label: "Reading the document" },
  { id: "retrieving", label: "Finding the relevant law" },
  { id: "checking", label: "Checking requirements" },
];

export default function Progress() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { meta } = useMeta();
  const [a, setA] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);

  useEffect(() => {
    let stop = false;
    let timer: number;
    async function poll() {
      try {
        const next = await api.analysis(id!);
        if (stop) return;
        setA(next);
        setError(null);
        if (next.status === "done") {
          navigate(`/analyses/${id}`, { replace: true });
          return;
        }
        if (next.status === "failed") return;
      } catch (e) {
        if (stop) return;
        setError((e as Error).message);
      }
      timer = window.setTimeout(poll, 1500);
    }
    poll();
    return () => { stop = true; window.clearTimeout(timer); };
  }, [id, navigate]);

  async function retry() {
    if (!a) return;
    setRetrying(true);
    try {
      const { analysis_id } = await api.analyze(a.document_id, a.principles);
      navigate(`/analyses/${analysis_id}/progress`, { replace: true });
      setRetrying(false);
    } catch (e) {
      setError((e as Error).message);
      setRetrying(false);
    }
  }

  if (a?.status === "failed") {
    return (
      <ErrorState
        title="The analysis did not finish"
        message={`Something went wrong while checking the document. ${a.error ?? ""}`}
        action={
          <div className="flex gap-3">
            <button className="btn btn-primary" onClick={retry} disabled={retrying}>Try again</button>
            <Link to="/" className="btn btn-secondary">Upload a different file</Link>
          </div>
        }
      />
    );
  }
  if (error && !a) return <ErrorState message={error} action={<Link to="/" className="btn btn-secondary">Back to upload</Link>} />;

  const done = a?.progress.done ?? 0;
  const total = a?.progress.total ?? 0;
  const pct = total ? Math.round((done / total) * 100) : 0;
  const stepIndex = Math.max(0, STEPS.findIndex((s) => s.id === a?.step));
  const chosen = meta?.principles.filter((p) => a?.principles.includes(p.id)) ?? [];

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-lg mb-1">Checking your document</h1>
      <p className="text-muted mb-6">This usually takes under a minute. You can keep this page open.</p>

      <div className="card p-5 sm:p-6 space-y-6">
        <div>
          <div className="flex justify-between text-sm mb-2">
            <span aria-live="polite">{STEPS[stepIndex]?.label ?? "Starting"}…</span>
            <span>{done} of {total} requirements checked</span>
          </div>
          <div className="h-3 rounded-sm bg-line overflow-hidden" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} aria-label="Requirements checked">
            <div className="h-3 bg-accent transition-[width] duration-500" style={{ width: `${pct}%` }} />
          </div>
        </div>

        <ol className="flex flex-col sm:flex-row gap-2 text-sm">
          {STEPS.map((s, i) => (
            <li key={s.id} className={`flex-1 rounded-md border px-3 py-2 ${i < stepIndex ? "border-met text-met" : i === stepIndex ? "border-accent text-ink font-semibold" : "border-line text-muted"}`}>
              <span aria-hidden="true">{i < stepIndex ? "✓ " : i === stepIndex ? "● " : "○ "}</span>{s.label}
            </li>
          ))}
        </ol>

        <div>
          <h2 className="text-sm font-semibold mb-2">Principles</h2>
          <ul className="grid sm:grid-cols-2 gap-1" aria-live="polite">
            {chosen.map((p) => {
              const isDone = a?.done_principles.includes(p.id);
              return (
                <li key={p.id} className={`text-sm flex items-center gap-2 ${isDone ? "text-ink" : "text-muted"}`}>
                  <span aria-hidden="true" className={isDone ? "text-met" : ""}>{isDone ? "✓" : "○"}</span>
                  {p.number}. {p.name} <span className="sr-only">{isDone ? "done" : "waiting"}</span>
                </li>
              );
            })}
          </ul>
        </div>
        {error && <p className="text-sm text-missing" role="alert">Connection problem: {error}. Retrying…</p>}
      </div>
    </div>
  );
}
