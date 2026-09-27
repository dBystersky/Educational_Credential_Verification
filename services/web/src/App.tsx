import { useEffect, useState } from "react";

import {
  fetchAnalysis,
  rescore,
  submit,
  type Analysis,
  type DocumentResult,
  type Verdict,
} from "./api";
import { WeightsPanel, type Weights } from "./WeightsPanel";

const POLL_MS = 1500;

export default function App() {
  const [files, setFiles] = useState<File[]>([]);
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [weights, setWeights] = useState<Weights>({});
  const [rescoring, setRescoring] = useState(false);

  useEffect(() => {
    if (!analysisId) return;
    let cancelled = false;

    const poll = async () => {
      try {
        const next = await fetchAnalysis(analysisId);
        if (cancelled) return;
        setAnalysis(next);
        if (next.status === "queued" || next.status === "running") {
          setTimeout(poll, POLL_MS);
        } else {
          setBusy(false);
        }
      } catch (e) {
        if (!cancelled) {
          setError(String(e));
          setBusy(false);
        }
      }
    };

    poll();
    return () => {
      cancelled = true;
    };
  }, [analysisId]);

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!files.length) return;
    setError(null);
    setAnalysis(null);
    setBusy(true);
    try {
      const { analysis_id } = await submit(files, weights);
      setAnalysisId(analysis_id);
    } catch (e) {
      setError(String(e));
      setBusy(false);
    }
  };

  const onRescore = async () => {
    if (!analysisId) return;
    setError(null);
    setRescoring(true);
    try {
      setAnalysis(await rescore(analysisId, { weights }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRescoring(false);
    }
  };

  const complete = analysis?.status === "complete";

  return (
    <main>
      <header>
        <h1>Educational Credential Verification</h1>
        <p className="caveat">
          Results are probabilistic and advisory. They support human review and are
          not a determination of authenticity.
        </p>
      </header>

      <form onSubmit={onSubmit}>
        <input
          type="file"
          multiple
          accept=".pdf,image/png,image/jpeg,image/tiff"
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        />
        <button type="submit" disabled={busy || !files.length}>
          {busy ? "Analysing…" : "Analyse"}
        </button>
      </form>

      <WeightsPanel
        weights={weights}
        onChange={setWeights}
        onApply={complete ? onRescore : undefined}
        applyLabel={rescoring ? "Re-scoring…" : "Re-score this analysis"}
        applyDisabled={rescoring}
      />

      {error && <p className="error">{error}</p>}

      {analysis?.status === "failed" && (
        <p className="error">Analysis failed: {analysis.error}</p>
      )}

      {analysis?.results.map((result) => (
        <DocumentCard key={result.document_id} result={result} />
      ))}
    </main>
  );
}

const VERDICT_LABEL: Record<Verdict, string> = {
  likely_authentic: "Likely authentic",
  inconclusive: "Inconclusive",
  likely_forged: "Likely forged",
};

function DocumentCard({ result }: { result: DocumentResult }) {
  const { aggregate } = result;
  const percent = aggregate.score === null ? null : Math.round(aggregate.score * 100);

  return (
    <section className="card">
      <div className="card-head">
        <h2>{result.filename}</h2>
        <span className={`band band-${aggregate.verdict}`}>
          {VERDICT_LABEL[aggregate.verdict]}
          {percent !== null && ` · ${percent}% authentic`}
        </span>
      </div>

      <p className="meta">
        {result.page_count} page(s) · {result.is_native_pdf ? "native PDF" : "scanned/image"} ·{" "}
        {result.duration_ms} ms
      </p>

      <WeightsUsed used={aggregate.weights_used} />

      {result.modules.map((module) => (
        <div key={module.module} className="module">
          <h3>
            {module.module}
            <span className={`status status-${module.status}`}>{module.status}</span>
            {module.score !== null && <span className="score">{module.score.toFixed(2)}</span>}
          </h3>

          {module.summary && <p className="module-summary">{module.summary}</p>}

          {module.error && <p className="muted">{module.error}</p>}

          {module.findings.map((finding) => (
            <div key={finding.code} className={`finding sev-${finding.severity}`}>
              <strong>{finding.title}</strong>
              <p>{finding.detail}</p>
              {/* TODO (front-end lane): finding.regions carries page bounding boxes -
                  overlay them on a rendered page preview for the visual indicator. */}
            </div>
          ))}
        </div>
      ))}
    </section>
  );
}

/** The weighting a verdict was computed under. Shown so a reader can tell why
 *  two runs over the same document disagree. */
function WeightsUsed({ used }: { used: Record<string, string | number> }) {
  const { profile, ...weights } = used;
  const applied = Object.entries(weights).filter(([, w]) => Number(w) > 0);
  if (!applied.length) return null;

  return (
    <p className="weights-used">
      <span className="muted">Weighted as</span>{" "}
      <strong>{String(profile ?? "default")}</strong>{" "}
      <span className="muted">
        ({applied
          .sort(([, a], [, b]) => Number(b) - Number(a))
          .map(([name, w]) => `${name} ${Math.round(Number(w) * 100)}%`)
          .join(" · ")})
      </span>
    </p>
  );
}
