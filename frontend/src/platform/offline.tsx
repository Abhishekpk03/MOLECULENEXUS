"use client";
import { createContext, ReactNode, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { api, ApiError } from "@/lib/api";
import type { RoutingDecision, ScientificPoint } from "@/lib/types";
import { Check, LoaderCircle, X } from "lucide-react";
import type { FormField } from "@/lib/forms";
type QueryState = {
  data: unknown;
  error: Error | null;
  loading: boolean;
  updated: number;
};
const emptyState: QueryState = {
  data: undefined, error: null, loading: true, updated: 0
};
const cache = new Map<string, QueryState>();
const listeners = new Map<string, Set<() => void>>();
const inflight = new Map<string, Promise<void>>();
const queryVersions = new Map<string, number>();
let cacheGeneration = 0;
function emit(key: string, state: QueryState) {
  cache.set(key, state);
  listeners.get(key)?.forEach(listener => listener());
}
async function fetchResource(key: string, force = false) {
  if (inflight.has(key) && !force)
    return inflight.get(key);
  const generation = cacheGeneration;
  const version = (queryVersions.get(key) || 0) + 1;
  queryVersions.set(key, version);
  const work = (async () => {
    const previous = cache.get(key) || emptyState;
    emit(key, {
      ...previous, loading: previous.data === undefined, error: null
    });
    try {
      const data = await api(key);
      if (generation === cacheGeneration && queryVersions.get(key) === version)
        emit(key, {
          data, error: null, loading: false, updated: Date.now()
        });
    }
    catch (error) {
      if (generation === cacheGeneration && queryVersions.get(key) === version)
        emit(key, {
          ...previous, error: error instanceof Error ? error : new Error("The request failed."), loading: false
        });
    }
    finally {
      if (generation === cacheGeneration && queryVersions.get(key) === version)
        inflight.delete(key);
    }
  })();
  inflight.set(key, work);
  return work;
}
export function useResource<T>(key: string, options: {
  enabled?: boolean;
  pollInterval?: number;
} = {}) {
  const enabled = options.enabled !== false;
  const subscription = useMemo(() => ({
    subscribe(callback: () => void) {
      if (!listeners.has(key))
        listeners.set(key, new Set());
      listeners.get(key)!.add(callback);
      return () => { listeners.get(key)?.delete(callback); };
    },
    snapshot: () => cache.get(key) || emptyState,
  }), [key]);
  const state = useSyncExternalStore(subscription.subscribe, subscription.snapshot, () => emptyState);
  useEffect(() => {
    if (!enabled)
      return;
    if (!cache.get(key) || Date.now() - (cache.get(key)?.updated || 0) > 15000)
      void fetchResource(key);
    if (!options.pollInterval)
      return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible")
        void fetchResource(key);
    }, options.pollInterval);
    return () => window.clearInterval(timer);
  }, [key, enabled, options.pollInterval]);
  return {
    data: state.data as T | undefined, error: enabled ? state.error : null, loading: enabled && state.loading, lastUpdated: state.updated, refetch: () => fetchResource(key, true)
  };
}
export function invalidate(prefix = "") {
  for (const key of cache.keys())
    if (key.startsWith(prefix)) {
      const old = cache.get(key)!;
      cache.set(key, { ...old, updated: 0 });
      if (listeners.get(key)?.size)
        void fetchResource(key, true);
    }
}
type WorkspaceState = {
  projectId: string;
  setProjectId: (id: string) => void;
  comparison: string[];
  toggleComparison: (id: string) => void;
  clearComparison: () => void;
};
const WorkspaceContext = createContext<WorkspaceState | null>(null);
export function PlatformProvider({ children }: {
  children: ReactNode;
}) {
  const [projectId, setProject] = useState("");
  const [comparison, setComparison] = useState<string[]>([]);
  useEffect(() => {
    setProject(localStorage.getItem("nexus-project") || "");
    try {
      setComparison(JSON.parse(localStorage.getItem("nexus-comparison") || "[]"));
    }
    catch {
      setComparison([]);
    }
  }, []);
  const setProjectId = useCallback((id: string) => { setProject(id); localStorage.setItem("nexus-project", id); }, []);
  const toggleComparison = useCallback((id: string) => { setComparison(previous => { const next = previous.includes(id) ? previous.filter(value => value !== id) : [...previous, id].slice(-3); localStorage.setItem("nexus-comparison", JSON.stringify(next)); return next; }); }, []);
  const clearComparison = useCallback(() => { setComparison([]); localStorage.removeItem("nexus-comparison"); }, []);
  return <WorkspaceContext.Provider value={{
    projectId, setProjectId, comparison, toggleComparison, clearComparison
  }}>

    {children}

  </WorkspaceContext.Provider>;
}
export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context)
    throw new Error("Workspace provider is missing.");
  return context;
}
export function MotionPanel({ children, className = "" }: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={className}>

    {children}

  </div>;
}
export function FlowCanvas({ decision }: {
  decision: RoutingDecision | undefined;
}) {
  const models = decision?.evidence.candidates || [];
  return <div className="router-flow" tabIndex={0} role="region" aria-label="Recorded model routing graph">

    <div className="flow-column">

      <div className="flow-node input">

        <span>

          {"Molecule input"}

        </span>

        <strong>

          {decision ? "Versioned structure" : "Select a molecule"}

        </strong>

      </div>

      <div className="flow-node input">

        <span>

          {"Target input"}

        </span>

        <strong>

          {decision?.evidence.target?.symbol || "Target context"}

        </strong>

      </div>

    </div>

    <div className="flow-connector" aria-hidden="true">

      {"→"}

    </div>

    <div className="flow-node">

      <span>

        {"Molecular profiling"}

      </span>

      <strong>

        {"Structure & domain"}

      </strong>

      <small>

        {decision ? "Profile inspected" : "Awaiting inputs"}

      </small>

    </div>

    <div className="flow-connector" aria-hidden="true">

      {"→"}

    </div>

    <div className="flow-column model-branch">

      {models.length ? models.map(model => <div key={model.model_version_id} className={`flow-node ${model.compatible ? "eligible" : "unavailable"}`}>

        <span>

          {model.service}

        </span>

        <strong>

          {model.name}

        </strong>

        <small>

          {model.compatible ? "Eligible" : model.reasons[0]}

        </small>

      </div>) : <div className="flow-node">

        <span>

          {"Compatible models"}

        </span>

        <strong>

          {"Property matching"}

        </strong>

        <small>

          {"Connect and validate models"}

        </small>

      </div>}

    </div>

    <div className="flow-connector" aria-hidden="true">

      {"→"}

    </div>

    <div className="flow-column">

      <div className="flow-node">

        <span>

          {"Reliability evidence"}

        </span>

        <strong>

          {"OOD · calibration"}

        </strong>

        <small>

          {decision?.evidence.uncertainty == null ? "Uncertainty unassessed" : String(decision.evidence.uncertainty)}

        </small>

      </div>

      <div className="flow-node selected">

        <span>

          {"Routing decision"}

        </span>

        <strong>

          {decision?.evidence.selected?.name || "No eligible model"}

        </strong>

        <small>

          {decision ? "Decision persisted" : "Run routing evaluation"}

        </small>

      </div>

    </div>

    <p className="flow-runtime-note">

      {"XYFlow runtime unavailable in this offline build. This diagram displays the persisted routing decision."}

    </p>

  </div>;
}
export function ScientificChart({ points, xKey, yKey, xLabel, yLabel, onSelect }: {
  points: ScientificPoint[];
  xKey: string;
  yKey: string;
  xLabel: string;
  yLabel: string;
  onSelect?: (id: string) => void;
}) {
  const valid = points.filter(point => typeof point[xKey] === "number" && typeof point[yKey] === "number");
  if (!valid.length)
    return <div className="chart-empty">

      <p>

        {"Comparable numeric evidence is required for this plot."}

      </p>

      <span>

        {xLabel}

        {" and "}

        {yLabel}

        {" are currently unavailable."}

      </span>

    </div>;
  const xs = valid.map(point => Number(point[xKey])), ys = valid.map(point => Number(point[yKey]));
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const position = (value: number, min: number, max: number) => (value - min) / (max - min || 1);
  return <div className="scientific-chart">

    <svg viewBox="0 0 600 300" role="img" aria-label={`${xLabel} against ${yLabel} for ${valid.length} records`}>

      {[0, 1, 2, 3, 4].map(line => <line key={line} x1="60" x2="570" y1={30 + line * 52} y2={30 + line * 52} stroke="rgba(142,154,172,.18)" />)}

      <line x1="60" y1="30" x2="60" y2="238" stroke="#8E9AAC" />

      <line x1="60" y1="238" x2="570" y2="238" stroke="#8E9AAC" />

      {valid.map(point => <g key={point.id} role={onSelect ? "button" : undefined} tabIndex={onSelect ? 0 : undefined} aria-label={`${point.name}, ${xLabel} ${point[xKey]}, ${yLabel} ${point[yKey]}`} onClick={() => onSelect?.(point.id)} onKeyDown={event => {
        if (event.key === "Enter")
          onSelect?.(point.id);
      }}>

        <circle cx={60 + position(Number(point[xKey]), minX, maxX) * 510} cy={238 - position(Number(point[yKey]), minY, maxY) * 208} r="7" fill="#B89CFF" stroke="#10131A" strokeWidth="2" />

        <title>

          {point.name}

          {" · "}

          {point[xKey]}

          {" / "}

          {point[yKey]}

        </title>

      </g>)}

      <text x="315" y="283" textAnchor="middle" fill="#8E9AAC">

        {xLabel}

      </text>

      <text x="15" y="137" textAnchor="middle" transform="rotate(-90 15 137)" fill="#8E9AAC">

        {yLabel}

      </text>

      <text x="60" y="260" fill="#8E9AAC" fontSize="11">

        {minX.toFixed(1)}

      </text>

      <text x="540" y="260" fill="#8E9AAC" fontSize="11">

        {maxX.toFixed(1)}

      </text>

      <text x="25" y="40" fill="#8E9AAC" fontSize="11">

        {maxY.toFixed(1)}

      </text>

      <text x="25" y="239" fill="#8E9AAC" fontSize="11">

        {minY.toFixed(1)}

      </text>

    </svg>

    <p className="muted text-xs">

      {"Measured or calculated values from the current records. ECharts is available in the connected build."}

    </p>

  </div>;
}
export function clearCache() {
  cacheGeneration++;
  cache.clear();
  inflight.clear();
  queryVersions.clear();
  for (const set of listeners.values())
    set.forEach(listener => listener());
}
export { ApiError };
export function PlatformDialog({ open, title, children, onClose, wide = false }: {
  open: boolean;
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const titleId = useId();
  const container = useRef<HTMLDivElement>(null);
  const lastFocus = useRef<HTMLElement | null>(null);
  const closeRef = useRef(onClose);
  useEffect(() => { closeRef.current = onClose; }, [onClose]);
  useEffect(() => {
    if (!open)
      return;
    lastFocus.current = document.activeElement as HTMLElement;
    const oldOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const timer = setTimeout(() => container.current?.querySelector<HTMLElement>("input,button,textarea,select")?.focus(), 10);
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape")
        closeRef.current();
      if (event.key !== "Tab")
        return;
      const elements = container.current?.querySelectorAll<HTMLElement>('button:not([disabled]),input:not([disabled]),textarea,select,[tabindex="0"]');
      if (!elements?.length)
        return;
      const first = elements[0], last = elements[elements.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      }
      if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", handleKey);
    return () => { clearTimeout(timer); document.removeEventListener("keydown", handleKey); document.body.style.overflow = oldOverflow; lastFocus.current?.focus(); };
  }, [open]);
  if (!open)
    return null;
  return <div className="modal-backdrop" onMouseDown={event => {
    if (event.target === event.currentTarget)
      onClose();
  }}>

    <div ref={container} className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={titleId}>

      <div className="modal-heading">

        <h2 id={titleId}>

          {title}

        </h2>

        <button className="button button-ghost" aria-label="Close dialog" onClick={onClose}>

          <X size={20} />

        </button>

      </div>

      {children}

    </div>

  </div>;
}
export function FormController({ fields, onSubmit, submitLabel, busy = false, initial = {} }: {
  fields: FormField[];
  onSubmit: (values: Record<string, string>) => void;
  submitLabel: string;
  busy?: boolean;
  initial?: Record<string, string>;
}) {
  return <form className="record-form" onSubmit={event => { event.preventDefault(); const formData = new FormData(event.currentTarget); onSubmit(Object.fromEntries(fields.map(field => [field.name, String(formData.get(field.name) || "")]))); }}>

    {fields.map(field => <label className="form-field" key={field.name}>

      <span>

        {field.label}

        {field.required && <span aria-hidden="true" className="required-mark">

          {" *"}

        </span>}

      </span>

      {field.type === "textarea" ? <textarea name={field.name} required={field.required} placeholder={field.placeholder} defaultValue={initial[field.name] ?? field.defaultValue} rows={4} />
        : field.type === "select" ? <select name={field.name} defaultValue={initial[field.name] ?? field.defaultValue} required={field.required}>

          {field.options?.map(option => <option key={option.value} value={option.value}>

            {option.label}

          </option>)}

        </select>
          : <input name={field.name} type={field.type || "text"} required={field.required} placeholder={field.placeholder} min={field.min} step={field.step || "any"} defaultValue={initial[field.name] ?? field.defaultValue} autoComplete={field.type === "password" ? "new-password" : undefined} />}

      {field.help && <small>

        {field.help}

      </small>}

    </label>)}

    <button className="button button-primary" type="submit" disabled={busy}>

      {busy ? <LoaderCircle size={16} className="spin" />
        : <Check size={16} />}

      {busy ? "Saving…" : submitLabel}

    </button>

  </form>;
}
