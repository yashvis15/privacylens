export type Status = "met" | "partially_met" | "missing";
export type ReviewStatus = "pending" | "approved" | "rejected";
export type Severity = "high" | "medium" | "low";

export interface Principle { id: string; number: number; name: string; clause: string }

export interface Meta {
  principles: Principle[];
  requirement_counts: Record<string, number>;
  document_types: string[];
  model: string;
  prompt_version: string;
  retrieval_mode: string;
  retention_hours: number;
  max_upload_mb: number;
  disclaimer: string;
}

export interface Hit {
  id: string; text: string; score: number; vector_score: number; keyword_score: number;
  citation: string; heading: string; page: number | null;
}

export interface Finding {
  id: string;
  analysis_id: string;
  requirement_id: string;
  principle: string;
  principle_name: string;
  requirement_text: string;
  severity: Severity;
  status: Status;
  original_status: Status;
  evidence_quote: string;
  quote_verified: boolean;
  quote_section_id: string | null;
  law_citation: string;
  explanation: string;
  suggested_fix: string;
  confidence: number;
  needs_review: boolean;
  flags: string[];
  retrieved_law: Hit[];
  retrieved_sections: Hit[];
  review_status: ReviewStatus;
  reviewer_note: string | null;
  reject_reason: string | null;
  edited: boolean;
  prompt_version: string;
  model: string;
}

export interface Score {
  score: number | null;
  counts: { met: number; partially_met: number; missing: number; needs_review: number };
  total: number;
}

export interface Analysis {
  id: string;
  document_id: string;
  status: "queued" | "running" | "done" | "failed";
  step: string;
  progress: { done: number; total: number };
  principles: string[];
  done_principles: string[];
  prompt_version: string;
  model: string;
  retrieval_mode: string;
  error: string | null;
  findings: Finding[];
  score: Score | null;
  reviewed: number;
}

export interface Section { id: string; heading: string; text: string; page: number | null; order: number }
export interface DocumentInfo {
  id: string; filename: string; document_type: string; parser: string; sections: Section[]; expires_at: string;
}

export interface ReportFinding {
  requirement_id: string; requirement_text: string; severity: Severity; status: Status; evidence_quote: string;
  law_citation: string; explanation: string; suggested_fix: string; confidence: number;
  reviewer_note: string | null; edited: boolean;
}
export interface Report {
  analysis_id: string;
  document: { filename: string; document_type: string };
  generated_at: string;
  score: number | null;
  counts: Score["counts"];
  summary: string;
  reviewed: number;
  total_findings: number;
  rejected: number;
  groups: { principle: string; name: string; findings: ReportFinding[] }[];
  footer: { model: string; prompt_version: string; retrieval_mode: string; date: string; disclaimer: string };
}
