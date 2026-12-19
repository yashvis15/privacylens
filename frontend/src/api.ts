import type { Analysis, DocumentInfo, Finding, Meta, Report } from "./types";

const BASE = import.meta.env.VITE_API_URL ?? "/api";

export class ApiError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError("network", "Could not reach the PrivacyLens server. Check that it is running.");
  }
  if (!res.ok) {
    let code = "error";
    let message = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      const d = body.detail;
      if (d && typeof d === "object" && "message" in d) {
        code = d.code;
        message = d.message;
      } else if (Array.isArray(d)) {
        message = d.map((x: { msg: string }) => x.msg).join("; ");
      }
    } catch {
      /* not JSON */
    }
    throw new ApiError(code, message);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  meta: () => request<Meta>("/meta"),
  upload: (form: FormData) =>
    request<{ id: string; filename: string; sections: number }>("/documents", { method: "POST", body: form }),
  sample: () => request<{ id: string }>("/documents/sample", { method: "POST" }),
  document: (id: string) => request<DocumentInfo>(`/documents/${id}`),
  analyze: (docId: string, principles: string[]) =>
    request<{ analysis_id: string }>(`/documents/${docId}/analyze`, json("POST", { principles })),
  analysis: (id: string) => request<Analysis>(`/analyses/${id}`),
  review: (findingId: string, body: Record<string, unknown>) =>
    request<Finding>(`/findings/${findingId}`, json("PATCH", body)),
  bulkApprove: (id: string, minConfidence = 0.8) =>
    request<{ approved: number }>(`/analyses/${id}/bulk-approve`, json("POST", { min_confidence: minConfidence, statuses: ["met"] })),
  report: (id: string) => request<Report>(`/analyses/${id}/report`),
  reportUrl: (id: string, format: "markdown" | "pdf") => `${BASE}/analyses/${id}/report?format=${format}`,
  evaluation: () => request<EvaluationData>("/evaluation"),
  chartUrl: (name: string) => `${BASE}/evaluation/charts/${name}`,
};

export interface EvalRow { principle: string; name: string; precision: number; recall: number; f1: number; support: number }
export interface EvaluationData {
  available: boolean;
  run?: { prompt_version: string; model: string; retrieval_mode: string; date: string; split: string; documents: number; requirements: number; synthetic: boolean };
  overall?: { precision: number; recall: number; f1: number; quote_valid_rate: number; seconds_per_doc: number };
  by_principle?: EvalRow[];
  charts?: string[];
  notes?: string;
}
