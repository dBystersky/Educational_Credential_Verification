import { useEffect, useState } from "react";

import { fetchModuleNames, fetchProfiles, saveProfile, type WeightProfile } from "./api";

/** Slider positions on a 0-1 scale, in STEP increments. The server normalises,
 *  so these are relative: they need not sum to 1. */
export type Weights = Record<string, number>;

export const STEP = 0.05;

/** Snap to the grid and kill float drift (0.35000000000000003 -> 0.35). */
export function snap(value: number): number {
  return Number((Math.round(value / STEP) * STEP).toFixed(2));
}

/** Tick positions: 0, 0.05, ... 1. */
const TICKS = Array.from({ length: Math.round(1 / STEP) + 1 }, (_, i) => snap(i * STEP));

export function normalisedPercent(weights: Weights, module: string): number {
  const total = Object.values(weights).reduce((sum, w) => sum + w, 0);
  if (total <= 0) return 0;
  return Math.round(((weights[module] ?? 0) / total) * 100);
}

const MODULE_LABEL: Record<string, string> = {
  // pdf_metadata covers document structure too - one module, one slider.
  pdf_metadata: "PDF metadata",
  image_forensics: "Image forensics (ELA)",
  ocr_nlp: "OCR & text checks",
};

const label = (name: string) => MODULE_LABEL[name] ?? name;

export function WeightsPanel({
  weights,
  onChange,
  onApply,
  applyLabel,
  applyDisabled,
}: {
  weights: Weights;
  onChange: (next: Weights) => void;
  onApply?: () => void;
  applyLabel?: string;
  applyDisabled?: boolean;
}) {
  const [profiles, setProfiles] = useState<WeightProfile[]>([]);
  const [selected, setSelected] = useState<string>("default");
  const [saveName, setSaveName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Seed the sliders from the modules the backend actually has registered, so a
  // new module appears here without a frontend change.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [names, saved] = await Promise.all([fetchModuleNames(), fetchProfiles()]);
        if (cancelled) return;
        setProfiles(saved);
        const fallback = Object.fromEntries(names.map((n) => [n, snap(1 / names.length)]));
        const preset = saved.find((p) => p.name === "default");
        onChange(preset ? toSliders(names, preset) : fallback);
      } catch (e) {
        if (!cancelled) setError(String(e));
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const modules = Object.keys(weights);
  const total = Object.values(weights).reduce((sum, w) => sum + w, 0);

  const loadProfile = (name: string) => {
    setSelected(name);
    setNotice(null);
    const profile = profiles.find((p) => p.name === name);
    if (profile) onChange(toSliders(modules, profile));
  };

  const onSave = async () => {
    setError(null);
    setNotice(null);
    try {
      const saved = await saveProfile(saveName.trim(), weights);
      setProfiles((current) => [
        ...current.filter((p) => p.name !== saved.name),
        saved,
      ].sort((a, b) => a.name.localeCompare(b.name)));
      setSelected(saved.name);
      setSaveName("");
      setNotice(`Saved profile “${saved.name}”.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <section className="weights">
      <div className="weights-head">
        <h2>Module weights</h2>
        <p className="muted">
          How much each module counts toward the verdict. Values are relative - the
          server normalises them to 100%. Set a module to 0 to switch it off.
        </p>
      </div>

      <label className="row">
        <span>Profile</span>
        <select value={selected} onChange={(e) => loadProfile(e.target.value)}>
          {profiles.map((p) => (
            <option key={p.name} value={p.name}>
              {p.name}
              {p.is_default ? " (default)" : ""}
            </option>
          ))}
        </select>
      </label>

      {modules.map((module) => {
        const value = weights[module] ?? 0;
        const share = normalisedPercent(weights, module);
        return (
          <div key={module} className="weight-row">
            <label htmlFor={`w-${module}`}>{label(module)}</label>
            <input
              id={`w-${module}`}
              type="range"
              list="weight-ticks"
              min={0}
              max={1}
              step={STEP}
              value={value}
              onChange={(e) =>
                onChange({ ...weights, [module]: snap(Number(e.target.value)) })
              }
            />
            <output className={value === 0 ? "pct off" : "pct"}>
              {value === 0 ? "off" : value.toFixed(2)}
            </output>
            {/* The weight that actually applies once normalised. Identical to the
                raw value only when the sliders happen to sum to 1. */}
            <span className="share">{value === 0 ? "" : `${share}%`}</span>
          </div>
        );
      })}

      <datalist id="weight-ticks">
        {TICKS.map((t) => (
          <option key={t} value={t} />
        ))}
      </datalist>

      <p className="weights-total muted">
        Total {total.toFixed(2)}
        {Math.abs(total - 1) > 0.001 && total > 0 && " · normalised to 100% when applied"}
      </p>

      {total <= 0 && (
        <p className="error">
          At least one module needs a weight above zero - otherwise there is nothing
          to score with.
        </p>
      )}

      <div className="weights-actions">
        <input
          type="text"
          placeholder="Save as profile…"
          value={saveName}
          onChange={(e) => setSaveName(e.target.value)}
        />
        <button type="button" onClick={onSave} disabled={!saveName.trim() || total <= 0}>
          Save
        </button>
        {onApply && (
          <button type="button" onClick={onApply} disabled={applyDisabled || total <= 0}>
            {applyLabel ?? "Apply"}
          </button>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {notice && <p className="notice">{notice}</p>}
    </section>
  );
}

/** Turn a stored profile into slider positions on the 0-1 grid.
 *  A saved weight that is not a multiple of STEP is snapped to the nearest one,
 *  so what the sliders show is always what a save would store. */
function toSliders(modules: string[], profile: WeightProfile): Weights {
  const names = modules.length ? modules : Object.keys(profile.weights);
  return Object.fromEntries(names.map((n) => [n, snap(profile.weights[n] ?? 0)]));
}
