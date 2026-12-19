import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api";
import ConfidenceMeter from "../components/ConfidenceMeter";
import { ErrorState, Loading } from "../components/States";
import { ReviewBadge, SeverityBadge, StatusBadge } from "../components/StatusBadge";
import { useAnalysis } from "../components/useAnalysis";
import type { DocumentInfo, Finding, Section, Status } from "../types";

function escapeRe(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function highlight(text: string, quote: string): ReactNode {
  if (!quote) return text;
  const words = quote.trim().replace(/[.\s"']+$/, "").split(/\s+/).map(escapeRe);
  const m = new RegExp(words.join("\\s+"), "i").exec(text);
  if (!m) return text;
  return (
    <>
      {text.slice(0, m.index)}
      <mark data-testid="quote-highlight">{m[0]}</mark>
      {text.slice(m.index + m[0].length)}
    </>
  );
}

const FLAG_TEXT: Record<string, string> = {
  quote_not_found: "The model quoted text that is not in the document, so the quote was removed.",
  no_evidence: "The model said this is (partly) met but gave no quote that could be verified.",
  citation_not_retrieved: "The model cited a section that was not in the retrieved law, so the citation was replaced.",
  invalid_model_output: "The model did not return a valid answer.",
};

export default function Review() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const { analysis: a, error, reload } = useAnalysis(id);
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [mode, setMode] = useState<"view" | "reject" | "edit">("view");
  const [reason, setReason] = useState("");
  const [editExplanation, setEditExplanation] = useState("");
  const [editFix, setEditFix] = useState("");
  const [editStatus, setEditStatus] = useState<Status>("missing");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [showWhy, setShowWhy] = useState(false);
  const [showLaw, setShowLaw] = useState(false);
  const docPane = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (a?.document_id) api.document(a.document_id).then(setDoc).catch(() => setDoc(null));
  }, [a?.document_id]);

  const findings = a?.findings ?? [];
  const index = useMemo(() => {
    const fid = params.get("finding");
    const i = findings.findIndex((f) => f.id === fid);
    return i >= 0 ? i : 0;
  }, [params, findings]);
  const f: Finding | undefined = findings[index];

  const go = useCallback((i: number) => {
    if (!findings.length) return;
    const next = findings[(i + findings.length) % findings.length];
    setParams({ finding: next.id }, { replace: true });
    setMode("view");
    setActionError(null);
  }, [findings, setParams]);

  useEffect(() => {
    if (!f) return;
    const pane = docPane.current;
    const target = f.quote_section_id ? document.getElementById(`sec-${f.quote_section_id}`) : null;
    // Scroll only the document pane, never the whole page.
    if (pane && target) pane.scrollTo({ top: Math.max(0, target.offsetTop - 40), behavior: "smooth" });
  }, [f]);

  const act = useCallback(async (body: Record<string, unknown>, advance = true) => {
    if (!f) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.review(f.id, body);
      await reload();
      setFlash(f.id);
      setMode("view");
      setReason("");
      if (advance) go(index + 1);
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [f, reload, go, index]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement;
      if (mode !== "view" || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || e.metaKey || e.ctrlKey) return;
      if (e.key === "a" || e.key === "A") { e.preventDefault(); act({ action: "approve" }); }
      else if (e.key === "r" || e.key === "R") { e.preventDefault(); setMode("reject"); }
      else if (e.key === "e" || e.key === "E") { e.preventDefault(); startEdit(); }
      else if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); go(index + 1); }
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); go(index - 1); }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function startEdit() {
    if (!f) return;
    setEditExplanation(f.explanation);
    setEditFix(f.suggested_fix);
    setEditStatus(f.status);
    setMode("edit");
  }

  async function bulk() {
    setBusy(true);
    try {
      const r = await api.bulkApprove(id!, 0.8);
      await reload();
      setActionError(r.approved ? null : "No pending high-confidence \"met\" findings to approve.");
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <ErrorState message={error} />;
  if (!a) return <Loading />;
  if (!f) return <ErrorState title="Nothing to review" message="This analysis has no findings." />;

  const reviewed = findings.filter((x) => x.review_status !== "pending").length;

  return (
    <div className="space-y-4">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div>
          <h1 className="text-lg">Review findings</h1>
          <p className="text-sm text-muted" aria-live="polite" data-testid="review-counter">
            {reviewed} of {findings.length} reviewed · Only approved findings go into the report.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-secondary" onClick={bulk} disabled={busy}>Bulk approve high-confidence "met"</button>
          <Link to={`/analyses/${id}`} className="btn btn-secondary">Back to results</Link>
          <Link to={`/analyses/${id}/report`} className="btn btn-primary">View report</Link>
        </div>
      </div>
      <div className="h-2 rounded-sm bg-line overflow-hidden" aria-hidden="true">
        <div className="h-2 bg-accent transition-[width]" style={{ width: `${(reviewed / findings.length) * 100}%` }} />
      </div>

      <div className="grid lg:grid-cols-2 gap-4 items-start">
        {/* Document pane */}
        <section aria-label="Document" className="card p-0 order-2 lg:order-1">
          <div className="px-4 py-2 border-b border-line text-sm text-muted flex justify-between">
            <span>{doc?.filename ?? "Document"}</span>
            {doc && <span>Parsed with {doc.parser}</span>}
          </div>
          <div ref={docPane} className="relative max-h-[70vh] overflow-y-auto p-4 space-y-4 text-[0.95rem]">
            {!doc && <p className="text-muted text-sm">The document text is not available (it may have been deleted after 24 hours).</p>}
            {doc?.sections.map((s: Section) => {
              const active = s.id === f.quote_section_id;
              return (
                <div key={s.id} id={`sec-${s.id}`} className={`rounded-sm p-2 ${active ? "bg-accent-soft border-l-4 border-accent" : ""}`}>
                  {s.heading && <h3 className="font-semibold mb-1">{s.heading}{s.page ? <span className="text-sm text-muted font-normal"> · page {s.page}</span> : null}</h3>}
                  <p className="whitespace-pre-line">{active ? highlight(s.text, f.evidence_quote) : s.text}</p>
                </div>
              );
            })}
          </div>
        </section>

        {/* Finding pane */}
        <section aria-label="Finding" className={`card p-5 space-y-4 order-1 lg:order-2 ${flash === f.id ? "fade-approved" : ""}`} data-testid="finding-card">
          <div className="flex items-center justify-between text-sm text-muted">
            <span>Finding {index + 1} of {findings.length} · {f.requirement_id}</span>
            <div className="flex gap-1">
              <button className="btn btn-secondary !min-h-8 !px-2" onClick={() => go(index - 1)} aria-label="Previous finding">←</button>
              <button className="btn btn-secondary !min-h-8 !px-2" onClick={() => go(index + 1)} aria-label="Next finding">→</button>
            </div>
          </div>
          <div>
            <p className="text-sm text-muted">{f.principle.slice(1)}. {f.principle_name}</p>
            <h2 className="text-lg leading-snug">{f.requirement_text}</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            <StatusBadge status={f.status} />
            <SeverityBadge severity={f.severity} />
            <ReviewBadge status={f.review_status} />
            {f.edited && <span className="text-sm text-muted border border-line rounded-sm px-2 py-0.5">Edited</span>}
          </div>

          {f.flags.length > 0 && (
            <div className="rounded-md border border-partial bg-partial-soft p-3 text-sm" role="note">
              <strong><span aria-hidden="true">! </span>Check this one carefully.</strong>
              <ul className="list-disc ml-5">{f.flags.map((x) => <li key={x}>{FLAG_TEXT[x] ?? x}</li>)}</ul>
            </div>
          )}

          <div>
            <h3 className="text-sm font-semibold">Evidence from the document</h3>
            {f.evidence_quote ? (
              <blockquote className="border-l-4 border-line-strong pl-3 mt-1 italic">
                “{f.evidence_quote}”
                <span className="block not-italic text-sm text-met mt-1"><span aria-hidden="true">✓ </span>Quote found in the document</span>
              </blockquote>
            ) : <p className="text-sm text-muted mt-1">No quote. Nothing in the document was found for this requirement.</p>}
          </div>

          <div>
            <h3 className="text-sm font-semibold">Law</h3>
            <button className="text-accent underline text-left cursor-pointer" aria-expanded={showLaw} onClick={() => setShowLaw(!showLaw)}>
              {f.law_citation} {showLaw ? "(hide text)" : "(show text)"}
            </button>
            {showLaw && (
              <div className="mt-2 space-y-2 text-sm bg-page rounded-md p-3 border border-line">
                {f.retrieved_law.map((h) => <p key={h.id} className="whitespace-pre-line">{h.text}</p>)}
              </div>
            )}
          </div>

          {mode === "edit" ? (
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); act({ action: "edit", explanation: editExplanation, suggested_fix: editFix, status: editStatus }, false); }}>
              <div>
                <label className="label" htmlFor="edit-status">Status</label>
                <select id="edit-status" className="field" value={editStatus} onChange={(e) => setEditStatus(e.target.value as Status)}>
                  <option value="met">Met</option><option value="partially_met">Partially met</option><option value="missing">Missing</option>
                </select>
              </div>
              <div>
                <label className="label" htmlFor="edit-expl">Explanation</label>
                <textarea id="edit-expl" className="field min-h-24" value={editExplanation} onChange={(e) => setEditExplanation(e.target.value)} />
              </div>
              <div>
                <label className="label" htmlFor="edit-fix">Suggested fix</label>
                <textarea id="edit-fix" className="field min-h-20" value={editFix} onChange={(e) => setEditFix(e.target.value)} />
              </div>
              <div className="flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={busy}>Save changes</button>
                <button type="button" className="btn btn-secondary" onClick={() => setMode("view")}>Cancel</button>
              </div>
            </form>
          ) : (
            <>
              <div>
                <h3 className="text-sm font-semibold">Why</h3>
                <p>{f.explanation}</p>
              </div>
              {f.suggested_fix && (
                <div>
                  <h3 className="text-sm font-semibold">Suggested fix</h3>
                  <p>{f.suggested_fix}</p>
                </div>
              )}
            </>
          )}

          <ConfidenceMeter value={f.confidence} />
          {f.reject_reason && <p className="text-sm"><strong>Rejection reason:</strong> {f.reject_reason}</p>}

          {mode === "reject" && (
            <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); act({ action: "reject", reason }); }}>
              <label className="label" htmlFor="reason">Why are you rejecting this finding?</label>
              <textarea id="reason" autoFocus className="field min-h-20" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: the quote is about marketing emails, not consent in general." />
              <div className="flex gap-2">
                <button type="submit" className="btn btn-danger" disabled={busy || !reason.trim()}>Reject finding</button>
                <button type="button" className="btn btn-secondary" onClick={() => setMode("view")}>Cancel</button>
              </div>
            </form>
          )}

          {actionError && <p className="text-sm text-missing" role="alert">{actionError}</p>}

          {mode === "view" && (
            <div className="flex flex-wrap gap-2 pt-2 border-t border-line">
              <button className="btn btn-primary" onClick={() => act({ action: "approve" })} disabled={busy}>Approve <span className="kbd text-ink">A</span></button>
              <button className="btn btn-danger" onClick={() => setMode("reject")} disabled={busy}>Reject <span className="kbd">R</span></button>
              <button className="btn btn-secondary" onClick={startEdit} disabled={busy}>Edit <span className="kbd">E</span></button>
              {f.review_status !== "pending" && (
                <button className="btn btn-secondary" onClick={() => act({ action: "reset" }, false)} disabled={busy}>Undo review</button>
              )}
            </div>
          )}
          <p className="text-sm text-muted">Shortcuts: <span className="kbd">A</span> approve, <span className="kbd">R</span> reject, <span className="kbd">E</span> edit, <span className="kbd">←</span> <span className="kbd">→</span> previous and next.</p>

          <div className="border-t border-line pt-3">
            <button className="text-accent underline cursor-pointer" aria-expanded={showWhy} onClick={() => setShowWhy(!showWhy)}>
              Why this finding? {showWhy ? "(hide)" : "(show retrieved passages and scores)"}
            </button>
            {showWhy && (
              <div className="mt-3 space-y-4 text-sm">
                <p className="text-muted">The model only saw these passages. Score combines meaning similarity (vector) and keyword overlap (BM25).</p>
                <div>
                  <h4 className="font-semibold mb-1">Law passages</h4>
                  <ScoreTable rows={f.retrieved_law.map((h) => ({ ...h, label: h.citation }))} />
                </div>
                <div>
                  <h4 className="font-semibold mb-1">Document passages</h4>
                  <ScoreTable rows={f.retrieved_sections.map((h) => ({ ...h, label: h.heading || h.id }))} />
                </div>
                <p className="text-muted">Model: {f.model} · Prompt: {f.prompt_version}</p>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function ScoreTable({ rows }: { rows: { id: string; label: string; score: number; vector_score: number; keyword_score: number }[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left border-collapse">
        <thead><tr className="border-b border-line text-muted"><th className="py-1 pr-2">Passage</th><th className="pr-2">Score</th><th className="pr-2">Vector</th><th>Keyword</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b border-line">
              <td className="py-1 pr-2">{r.label}</td>
              <td className="pr-2">{r.score.toFixed(2)}</td>
              <td className="pr-2">{r.vector_score.toFixed(2)}</td>
              <td>{r.keyword_score.toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
