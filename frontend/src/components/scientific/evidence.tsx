"use client";
import Link from "next/link";
import Image from "next/image";
import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, Fingerprint, FlaskConical, Layers3, LoaderCircle } from "lucide-react";
import { useResource, useWorkspace } from "@platform";
import { fileUrl, mutate } from "@/lib/api";
import { date, humanize, number, shortHash } from "@/lib/format";
import type { Capability, Job, Molecule, PageResult, Prediction, Provenance, Target } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, SelectField, Status } from "../ui/primitives";
import { useAction } from "../ui/feedback";
export function MolecularPreview({ molecule, size = "normal" }: {
  molecule: Molecule;
  size?: "normal" | "small";
}) {
  const key = molecule.svg_key || molecule.versions?.find(version => version.version === molecule.current_version)?.svg_key;
  const version = molecule.versions?.find(item => item.version === molecule.current_version);
  const coordinateFile = version?.mol_key || version?.sdf_key;
  if (key)
    return <div className={`molecular-preview ${size}`}>

      <Image src={fileUrl(key)} unoptimized width={420} height={280} alt={`2D chemical structure of ${molecule.name}`} />

    </div>;
  return <div className={`molecular-preview molecular-preview-empty ${size}`}>

    <span>

      {molecule.smiles ? "2D renderer unavailable" : coordinateFile ? "Coordinates imported · 2D renderer unavailable" : "Structure awaiting import"}

    </span>

    {size !== "small" && molecule.smiles && <code>

      {molecule.smiles}

    </code>}

  </div>;
}
export function PredictionEvidence({ prediction, compact = false }: {
  prediction: Prediction;
  compact?: boolean;
}) {
  return <article className={`prediction-evidence ${compact ? "compact" : ""}`}>

    <div className="prediction-title">

      <strong>

        {humanize(prediction.property)}

      </strong>

      <Status value={prediction.validation_status} small />

    </div>

    <div className="prediction-value mono">

      {number(prediction.value)}

      {prediction.uncertainty !== null && <span>

        {" ± "}

        {number(prediction.uncertainty)}

      </span>}

      <small>

        {prediction.unit}

      </small>

    </div>

    <dl className="evidence-grid">

      <DataPair label="Confidence" value={prediction.confidence == null ? "Unassessed" : `${number(prediction.confidence * 100, 1)}%`} />

      <DataPair label="Uncertainty" value={prediction.uncertainty == null ? "Unassessed" : `± ${number(prediction.uncertainty)} ${prediction.unit}`} mono />

      <DataPair label="Model" value={prediction.model_name} />

      <DataPair label="Model version" value={prediction.model_version} mono />

      <DataPair label="Dataset source" value={prediction.dataset_source} />

      <DataPair label="Dataset version" value={prediction.dataset_version} mono />

      <DataPair label="Applicability / OOD" value={prediction.ood_status} />

      <DataPair label="Calibration" value={prediction.calibration_status} />

      <DataPair label="Model disagreement" value={number(prediction.model_disagreement)} mono />

      <DataPair label="Timestamp" value={date(prediction.created_at)} />

    </dl>

    <p className="prediction-explanation">

      {prediction.explanation}

    </p>

    <div className="next-action">

      <ArrowRight size={14} />

      <span>

        {prediction.recommended_action}

      </span>

    </div>

    <p className="scientific-notice">

      {"Computational prediction. Experimental validation required."}

    </p>

  </article>;
}
export function ProvenancePanel({ record }: {
  record: Provenance | null | undefined;
}) {
  if (!record)
    return <EmptyState compact icon={<Fingerprint size={20} />} title="Provenance unavailable" description="Source metadata will be recorded when a scientific input is registered." />;
  return <div className="provenance-panel">

    <div className="section-label">

      <Fingerprint size={16} />

      <h3>

        {"Scientific provenance"}

      </h3>

    </div>

    <dl>

      <DataPair label="Source" value={record.source.startsWith("https://") ? <a href={record.source} target="_blank" rel="noreferrer">

        {record.source}

        <ArrowRight size={12} />

      </a>
        : record.source} />

      <DataPair label="Source identifier" value={record.source_identifier || "Unspecified"} mono />

      <DataPair label="Recorded" value={date(record.created_at)} />

      <DataPair label="Molecule version" value={record.molecule_version || "Not applicable"} mono />

      <DataPair label="Target version" value={record.target_version || "Not applicable"} mono />

      <DataPair label="Model version" value={record.model_version || "Not applicable"} mono />

      <DataPair label="Dataset version" value={record.dataset_version || "Not applicable"} mono />

      <DataPair label="Workflow version" value={record.workflow_version} mono />

      <DataPair label="Validation" value={<Status value={record.validation_status} small />} />

      <DataPair label="Content SHA-256" value={shortHash(record.content_hash)} mono />

      <DataPair label="Licensing" value={record.license} />

    </dl>

  </div>;
}
export function ContextSelectors({ moleculeId, setMoleculeId, targetId, setTargetId, showMolecule = true }: {
  moleculeId?: string;
  setMoleculeId?: (id: string) => void;
  targetId?: string;
  setTargetId?: (id: string) => void;
  showMolecule?: boolean;
}) {
  const { projectId } = useWorkspace();
  const molecules = useResource<PageResult<Molecule>>(`/molecules?project_id=${projectId}&limit=100`, { enabled: Boolean(projectId) });
  const targets = useResource<PageResult<Target>>(`/targets?project_id=${projectId}`, { enabled: Boolean(projectId) });
  return <div className="context-selectors">

    {showMolecule && setMoleculeId && <SelectField label="Molecular input" value={moleculeId || ""} onChange={setMoleculeId} options={[{ value: "", label: "Select a molecule" }, ...(molecules.data?.items || []).map(molecule => ({ value: molecule.id, label: `${molecule.registry_id} · ${molecule.name}` }))]} />}

    {setTargetId && <SelectField label="Target context" value={targetId || ""} onChange={setTargetId} options={[{ value: "", label: "Target-independent" }, ...(targets.data?.items || []).map(target => ({ value: target.id, label: `${target.symbol} · v${target.version}` }))]} />}

  </div>;
}
export function CapabilityNotice({ capability }: {
  capability: Capability | undefined;
}) {
  if (!capability)
    return null;
  return <div className="capability-notice">

    <Status value={capability.status} />

    <p>

      {capability.description}

    </p>

    <small>

      {capability.setup}

    </small>

  </div>;
}
export function ApprovalDialog({ open, onClose, resourceType, resourceId, name, onSaved }: {
  open: boolean;
  onClose: () => void;
  resourceType: "candidates" | "experiments" | "reactions" | "model-versions";
  resourceId: string;
  name: string;
  onSaved?: () => void;
}) {
  const [confirmed, setConfirmed] = useState(false), [decision, setDecision] = useState("approved"), [reason, setReason] = useState("");
  useEffect(() => { setConfirmed(false); setDecision("approved"); setReason(""); }, [open, resourceId]);
  const action = useAction();
  async function submit(event: React.FormEvent) {
    event.preventDefault(); await action.run(() => mutate(`/${resourceType}/${resourceId}/${resourceType === "reactions" || resourceType === "model-versions" ? "review" : "approval"}`, {
      decision, reason, confirmed
    }), "Documented human decision recorded.", () => { onSaved?.(); onClose(); setConfirmed(false); setReason(""); });
  }
  return <Modal open={open} title={`Human review · ${name}`} onClose={onClose}>

    <form className="record-form" onSubmit={submit}>

      <Notice>

        {resourceType === "model-versions"
          ? "The decision applies to this model and dataset release. Inspect scaffold, temporal, external, applicability and calibration evidence before approving."
          : resourceType === "reactions" ? "The decision applies to the recorded reaction hypothesis and conditions. Review source evidence and chemistry limitations."
            : "The decision applies to the recorded molecular version and protocol. Review scientific evidence, source provenance and unresolved risks."}

      </Notice>

      <SelectField label="Decision" value={decision} onChange={setDecision} options={[{ value: "approved", label: "Approve for the documented workflow" }, { value: "rejected", label: "Reject with a reason" }]} />

      <label className="form-field">

        <span>

          {"Scientific review and reason"}

        </span>

        <textarea required minLength={5} rows={4} value={reason} onChange={event => setReason(event.target.value)} placeholder="Describe the evidence and conditions supporting your decision." />

      </label>

      <label className="checkbox-label">

        <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} required />

        <span>

          {"I explicitly confirm this human review decision."}

        </span>

      </label>

      <Button disabled={!confirmed || action.busy} type="submit">

        {"Record "}

        {decision === "approved" ? "approval" : "rejection"}

        <BookOpen size={16} />

      </Button>

    </form>

  </Modal>;
}
export function JobInspector({ job, onClose }: {
  job: Job | null;
  onClose: () => void;
}) {
  return <Modal open={Boolean(job)} title={job ? `${humanize(job.kind)} · job evidence` : "Job evidence"} onClose={onClose} wide>

    {job && <div className="job-inspector">

      <div className="flex-row">

        <Status value={job.status} />

        <code>

          {job.id.slice(0, 12)}

        </code>

      </div>

      <dl className="evidence-grid">

        <DataPair label="Submitted" value={date(job.created_at)} />

        <DataPair label="Attempts" value={`${job.attempts} / ${job.max_attempts}`} />

        <DataPair label="Scientific outcome" value={job.output?.status || "Awaiting execution"} />

        <DataPair label="Completed" value={date(job.completed_at)} />

      </dl>

      {job.output?.message && <Notice tone={job.output.status === "completed" ? "mint" : "amber"}>

        {job.output.message}

      </Notice>}

      {job.error && <Notice tone="coral">

        {job.error}

      </Notice>}

      {job.output?.limitations?.map(limitation => <p className="muted" key={limitation}>

        {limitation}

      </p>)}

      <h3>

        {"Version-pinned inputs"}

      </h3>

      <pre className="json-evidence">

        {JSON.stringify(job.input, null, 2)}

      </pre>

      {job.output?.data && <>

        <h3>

          {"Recorded output"}

        </h3>

        <pre className="json-evidence">

          {JSON.stringify(job.output.data, null, 2)}

        </pre>

      </>}

    </div>}

  </Modal>;
}
export function JobList({ jobs, emptyTitle = "No analysis jobs yet", onInspect }: {
  jobs: Job[];
  emptyTitle?: string;
  onInspect?: (job: Job) => void;
}) {
  const action = useAction();
  if (!jobs.length)
    return <EmptyState compact icon={<FlaskConical size={25} />} title={emptyTitle} description="Submit a versioned scientific input to create a durable, tracked job." />;
  return <div className="job-list">

    {jobs.map(job => <div className="job-row" key={job.id}>

      <div className="job-kind">

        <span className={`job-icon ${job.status}`}>

          {job.status === "running" ? <LoaderCircle size={18} className="spin" />
            : <Layers3 size={18} />}

        </span>

        <div>

          <button className="text-button" onClick={() => onInspect?.(job)}>

            {humanize(job.kind)}

          </button>

          <small className="mono">

            {job.id.slice(0, 8)}

            {" · "}

            {date(job.created_at)}

          </small>

        </div>

      </div>

      <div className="job-result">

        <Status value={job.status} small />

        {job.output?.status === "unavailable" && <span className="text-amber text-xs">

          {"Scientific service unavailable"}

        </span>}

      </div>

      <div className="job-progress">

        <div>

          <i style={{ width: `${job.progress}%` }} />

        </div>

        <span className="mono">

          {job.progress}

          {"%"}

        </span>

      </div>

      <div className="job-actions">

        {["queued", "running", "retrying"].includes(job.status) && <Button variant="ghost" disabled={action.busy} onClick={() => void action.run(() => mutate(`/jobs/${job.id}/cancel`), "Cancellation requested.")}>

          {"Cancel"}

        </Button>}

        {["failed", "cancelled"].includes(job.status) && <Button variant="secondary" disabled={action.busy} onClick={() => void action.run(() => mutate(`/jobs/${job.id}/retry`), "Job queued for retry.")}>

          {"Retry"}

        </Button>}

        <Button variant="ghost" onClick={() => onInspect?.(job)} aria-label={`Inspect ${humanize(job.kind)} job`}>

          <ArrowRight size={16} />

        </Button>

      </div>

    </div>)}

  </div>;
}
export function ProjectRequired({ children }: {
  children: React.ReactNode;
}) {
  const { projectId } = useWorkspace();
  return projectId ? <>

    {children}

  </>
    : <EmptyState icon={<Layers3 size={28} />} title="Choose a research project" description="Scientific inputs, jobs and evidence are scoped to an active project." action={<Link href="/projects" className="button button-primary">

      {"Open projects"}

      <ArrowRight size={16} />

    </Link>} />;
}
