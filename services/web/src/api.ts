export type Severity = "info" | "low" | "medium" | "high";
export type Verdict = "likely_authentic" | "inconclusive" | "likely_forged";

export interface Finding {
  code: string;
  title: string;
  detail: string;
  severity: Severity;
  confidence: number;
  regions: { page: number; x0: number; y0: number; x1: number; y1: number }[];
  evidence: Record<string, unknown>;
}

export interface ModuleResult {
  module: string;
  status: "ok" | "skipped" | "error" | "timeout";
  score: number | null;
  findings: Finding[];
  duration_ms: number;
  error: string | null;
  /** Gemini 1–2 sentence rationale; present on pdf_metadata when scoring succeeded. */
  summary?: string | null;
}

export interface DocumentResult {
  document_id: string;
  filename: string;
  kind: string;
  is_native_pdf: boolean;
  page_count: number;
  duration_ms: number;
  aggregate: {
    score: number | null;
    verdict: Verdict;
    contributions: Record<string, number>;
    scored_modules: string[];
    excluded_modules: Record<string, string>;
    /** Snapshot of the weighting that produced this verdict: { profile, <module>: w }. */
    weights_used: Record<string, string | number>;
  };
  modules: ModuleResult[];
}

export interface Analysis {
  analysis_id: string;
  status: "queued" | "running" | "complete" | "failed";
  results: DocumentResult[];
  error: string | null;
}

export async function submit(
  files: File[],
  weights?: Record<string, number>,
): Promise<{ analysis_id: string }> {
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  if (weights && Object.keys(weights).length) {
    body.append("weights", JSON.stringify(weights));
  }

  const response = await fetch("/api/v1/analyses", { method: "POST", body });
  if (!response.ok) {
    throw new Error((await response.json()).detail ?? "Upload failed");
  }
  return response.json();
}

export async function fetchAnalysis(id: string): Promise<Analysis> {
  const response = await fetch(`/api/v1/analyses/${id}`);
  if (!response.ok) throw new Error("Could not load analysis");
  return response.json();
}

// --- weight profiles ---------------------------------------------------------

export interface WeightProfile {
  name: string;
  /** Normalised server-side; sums to 1.0. */
  weights: Record<string, number>;
  bands: { likely_authentic: number; likely_forged: number };
  updated_at: string | null;
  is_default: boolean;
}

async function unwrap<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(detail?.detail ?? fallback);
  }
  return response.json();
}

export async function fetchModuleNames(): Promise<string[]> {
  const response = await fetch("/api/v1/weight-profiles-schema");
  const body = await unwrap<{ modules: string[] }>(response, "Could not load modules");
  return body.modules;
}

export async function fetchProfiles(): Promise<WeightProfile[]> {
  return unwrap(await fetch("/api/v1/weight-profiles"), "Could not load weight profiles");
}

export async function saveProfile(
  name: string,
  weights: Record<string, number>,
  bands?: { likely_authentic: number; likely_forged: number },
): Promise<WeightProfile> {
  const response = await fetch(`/api/v1/weight-profiles/${encodeURIComponent(name)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ weights, bands }),
  });
  return unwrap(response, "Could not save weight profile");
}

/** Re-score a finished analysis under new weights. No analyser is re-run. */
export async function rescore(
  id: string,
  payload: { weights?: Record<string, number>; weight_profile?: string },
): Promise<Analysis> {
  const response = await fetch(`/api/v1/analyses/${id}/rescore`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return unwrap(response, "Could not re-score");
}
