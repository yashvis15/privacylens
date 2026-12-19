import { useEffect, useState } from "react";
import { api, type EvaluationData } from "../api";
import { ErrorState, Loading } from "../components/States";

const pct = (x: number) => `${(x * 100).toFixed(0)}%`;

export default function Evaluation() {
  const [d, setD] = useState<EvaluationData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.evaluation().then(setD).catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <ErrorState message={error} />;
  if (!d) return <Loading />;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-lg mb-1">How well does it work?</h1>
        <p className="text-muted">
          PrivacyLens is tested on documents that were labeled by hand against every requirement. A finding of
          "missing" or "partially met" counts as a flagged gap. <strong className="text-ink">Precision</strong> is the
          share of flagged gaps that are real. <strong className="text-ink">Recall</strong> is the share of real gaps
          that were flagged. F1 combines the two.
        </p>
      </div>

      {!d.available || !d.overall || !d.run ? (
        <div className="card p-5">No evaluation results yet. Run <code>python eval/run_eval.py</code> to produce them.</div>
      ) : (
        <>
          {d.run.synthetic && (
            <p className="rounded-md border border-partial bg-partial-soft p-3 text-sm" role="note">
              <span aria-hidden="true">! </span>These numbers come from the starter test set of constructed documents, not
              real-world policies. They show the harness works; they are not a claim about real-world accuracy.
            </p>
          )}
          <div className="grid grid-cols-3 gap-3">
            {[["Precision", d.overall.precision], ["Recall", d.overall.recall], ["F1", d.overall.f1]].map(([k, v]) => (
              <div key={k as string} className="card p-4 text-center">
                <div className="text-[2rem] font-bold">{pct(v as number)}</div>
                <div className="text-sm text-muted">{k}</div>
              </div>
            ))}
          </div>
          <p className="text-sm text-muted">
            {d.run.documents} documents × {d.run.requirements} requirements, {d.run.split} split · Model: {d.run.model} ·
            Prompt: {d.run.prompt_version} · Retrieval: {d.run.retrieval_mode} · Quotes verified: {pct(d.overall.quote_valid_rate)} ·
            {` ${d.overall.seconds_per_doc.toFixed(1)} s per document`} · Run on {d.run.date}
          </p>

          {d.by_principle && (
            <div className="card overflow-x-auto">
              <table className="w-full text-left text-sm">
                <caption className="sr-only">Precision, recall and F1 by principle</caption>
                <thead><tr className="border-b border-line"><th className="p-2">Principle</th><th className="p-2">Precision</th><th className="p-2">Recall</th><th className="p-2">F1</th><th className="p-2">Real gaps</th></tr></thead>
                <tbody>
                  {d.by_principle.map((r) => (
                    <tr key={r.principle} className="border-b border-line">
                      <td className="p-2">{r.principle.slice(1)}. {r.name}</td>
                      <td className="p-2">{pct(r.precision)}</td><td className="p-2">{pct(r.recall)}</td><td className="p-2">{pct(r.f1)}</td><td className="p-2">{r.support}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {d.charts?.map((c) => (
            <figure key={c} className="card p-3">
              <img src={api.chartUrl(c)} alt={`Evaluation chart: ${c.replace(/[_-]/g, " ").replace(".png", "")}`} className={c.startsWith("confusion") ? "mx-auto w-full max-w-sm" : "w-full"} />
            </figure>
          ))}
          {d.notes && <p className="text-sm text-muted">{d.notes}</p>}
        </>
      )}

      <section className="card p-5 space-y-2 text-sm">
        <h2 className="font-semibold text-base">How it was tested</h2>
        <ul className="list-disc ml-5 space-y-1">
          <li>Each document is labeled met, partially met or missing for every requirement, following written labeling rules.</li>
          <li>A third of the documents are held out and never looked at while tuning prompts. Final numbers are on that set.</li>
          <li>Every quote the model gives is checked against the document. Quotes that don't appear are removed and the finding is flagged.</li>
          <li>Prompt and retrieval changes are tested one at a time and logged with before-and-after F1.</li>
        </ul>
      </section>
    </div>
  );
}
