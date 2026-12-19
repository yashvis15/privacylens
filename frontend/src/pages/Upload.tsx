import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { ErrorState, Loading } from "../components/States";
import { useMeta } from "../components/useAnalysis";

const ACCEPT = [".pdf", ".docx", ".txt", ".md", ".html"];
const TYPE_LABELS: Record<string, string> = {
  privacy_policy: "Privacy policy",
  consent_form: "Consent form",
  sign_up_form: "Sign-up form",
  other: "Other",
};

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function Upload() {
  const { meta, error: metaError } = useMeta();
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"file" | "text">("file");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [docType, setDocType] = useState("privacy_policy");
  const [selected, setSelected] = useState<string[] | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (metaError) return <ErrorState title="Can't reach the server" message={metaError} />;
  if (!meta) return <Loading />;

  const principles = selected ?? meta.principles.map((p) => p.id);
  const maxBytes = meta.max_upload_mb * 1024 * 1024;

  function choose(f: File | undefined) {
    setError(null);
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPT.includes(ext)) {
      setFile(null);
      setError(`"${f.name}" is not a supported file type. Upload a PDF, Word (.docx) or text file.`);
      return;
    }
    if (f.size > maxBytes) {
      setFile(null);
      setError(`"${f.name}" is ${formatSize(f.size)}. The limit is ${meta!.max_upload_mb} MB.`);
      return;
    }
    setFile(f);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    choose(e.dataTransfer.files?.[0]);
  }

  function toggle(id: string) {
    setSelected(principles.includes(id) ? principles.filter((p) => p !== id) : [...principles, id]);
  }

  async function start(docId: string) {
    const { analysis_id } = await api.analyze(docId, principles);
    navigate(`/analyses/${analysis_id}/progress`);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("document_type", docType);
      if (mode === "file" && file) form.append("file", file);
      else form.append("text", text);
      const doc = await api.upload(form);
      await start(doc.id);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  async function trySample() {
    setBusy(true);
    setError(null);
    try {
      const doc = await api.sample();
      await start(doc.id);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const ready = (mode === "file" ? !!file : text.trim().length > 0) && principles.length > 0 && !busy;
  const reqCount = principles.reduce((n, p) => n + (meta.requirement_counts[p] ?? 0), 0);

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-lg sm:text-[1.75rem] leading-tight mb-2">Check your privacy policy against PIPEDA in minutes</h1>
      <p className="text-muted mb-6">
        Upload a privacy policy or form. PrivacyLens checks it against the 10 principles of Canada's private-sector
        privacy law, shows the law section behind every finding, and lets you approve each one before the report.
      </p>

      <form onSubmit={onSubmit} className="card p-5 sm:p-6 space-y-6" aria-describedby="privacy-note">
        <fieldset>
          <legend className="label">Document</legend>
          <div className="flex gap-2 mb-3" role="tablist" aria-label="Input method">
            {(["file", "text"] as const).map((m) => (
              <button
                key={m} type="button" role="tab" aria-selected={mode === m}
                className={`btn ${mode === m ? "btn-primary" : "btn-secondary"}`}
                onClick={() => { setMode(m); setError(null); }}
              >
                {m === "file" ? "Upload document" : "Paste text"}
              </button>
            ))}
          </div>

          {mode === "file" ? (
            <div
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={`rounded-md border-2 border-dashed p-6 text-center ${dragging ? "border-accent bg-accent-soft" : "border-line-strong"}`}
            >
              <p className="mb-2">Drag a file here, or</p>
              <button type="button" className="btn btn-secondary" onClick={() => inputRef.current?.click()}>
                Choose file
              </button>
              <input
                ref={inputRef} type="file" accept={ACCEPT.join(",")} className="sr-only"
                aria-label="Choose a file to upload" data-testid="file-input"
                onChange={(e) => choose(e.target.files?.[0])}
              />
              <p className="text-sm text-muted mt-2">PDF, Word (.docx) or text, up to {meta.max_upload_mb} MB</p>
              {file && (
                <p className="mt-3 text-sm" data-testid="file-info">
                  <strong>{file.name}</strong> · {formatSize(file.size)} · {file.type || "unknown type"}
                </p>
              )}
            </div>
          ) : (
            <div>
              <label htmlFor="paste" className="sr-only">Paste document text</label>
              <textarea
                id="paste" className="field min-h-48" value={text} onChange={(e) => setText(e.target.value)}
                placeholder="Paste the full text of your privacy policy or form here."
              />
            </div>
          )}
        </fieldset>

        <div>
          <label htmlFor="doctype" className="label">Document type</label>
          <select id="doctype" className="field" value={docType} onChange={(e) => setDocType(e.target.value)}>
            {meta.document_types.map((t) => <option key={t} value={t}>{TYPE_LABELS[t] ?? t}</option>)}
          </select>
        </div>

        <fieldset>
          <legend className="label">Principles to check</legend>
          <div className="flex gap-3 mb-2 text-sm">
            <button type="button" className="text-accent underline cursor-pointer" onClick={() => setSelected(null)}>Select all</button>
            <button type="button" className="text-accent underline cursor-pointer" onClick={() => setSelected([])}>Clear</button>
          </div>
          <div className="grid sm:grid-cols-2 gap-x-4 gap-y-1">
            {meta.principles.map((p) => (
              <label key={p.id} className="flex items-center gap-2 py-1">
                <input type="checkbox" className="size-4 accent-accent" checked={principles.includes(p.id)} onChange={() => toggle(p.id)} />
                <span>{p.number}. {p.name}</span>
              </label>
            ))}
          </div>
          <p className="text-sm text-muted mt-2">{reqCount} requirements will be checked.</p>
        </fieldset>

        {error && <p role="alert" className="rounded-md border border-missing bg-missing-soft text-missing p-3 text-sm"><span aria-hidden="true">✕ </span>{error}</p>}

        <div className="flex flex-col sm:flex-row gap-3">
          <button type="submit" className="btn btn-primary" disabled={!ready}>{busy ? "Starting…" : "Analyze"}</button>
          <button type="button" className="btn btn-secondary" onClick={trySample} disabled={busy}>Try a sample document</button>
        </div>
      </form>

      <p id="privacy-note" className="text-sm text-muted mt-4">
        <strong className="text-ink">Your privacy:</strong> uploaded files are never saved to disk. The extracted text
        and results are deleted after {meta.retention_hours} hours.
      </p>
    </div>
  );
}
