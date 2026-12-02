"use client";

import Link from "next/link";
import { ArrowRight, CirclePlay, FlaskConical, Plus, Target as TargetIcon } from "lucide-react";
import { useState, type FormEvent } from "react";
import { MotionPanel, ScientificChart, useResource } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { number } from "@/lib/format";
import { serviceLabels } from "@/lib/navigation";
import type { Descriptor, Job, Molecule, PageResult, Pocket, Protein, ScientificPoint, StructureResponse, Target } from "@/lib/types";
import { useResearch } from "../research-context";
import { useAction } from "../ui/feedback";
import { Button, EmptyState, Notice, Panel, QueryBoundary, SelectField, Status } from "../ui/primitives";
import { ContextSelectors } from "./evidence";
import { SmilesPreview } from "./viewer";

export function ResearchSelectors({ includeTarget = true }: { includeTarget?: boolean }) {
  const { selection, update, busy } = useResearch();
  return <fieldset disabled={busy} className="research-selectors">
    {includeTarget ? <ContextSelectors moleculeId={selection.molecule_id || ""} setMoleculeId={id => void update({ molecule_id: id || null })}
      targetId={selection.target_id || ""} setTargetId={id => void update({ target_id: id || null })} /> : <MoleculeSelector />}
    {selection.molecule_version && <p className="muted text-xs">Molecule version {selection.molecule_version} is pinned.</p>}
  </fieldset>;
}

function MoleculeSelector() {
  const { projectId, selection, update } = useResearch();
  const molecules = useResource<PageResult<Molecule>>(`/molecules${queryString({ project_id: projectId, limit: 100 })}`, { enabled: Boolean(projectId) });
  return <SelectField label="Molecule" value={selection.molecule_id || ""} onChange={id => void update({ molecule_id: id || null })}
    options={[{ value: "", label: "Select a molecule" }, ...(molecules.data?.items || []).map(item => ({ value: item.id, label: item.name }))]} />;
}

const evaluationSteps = [
  { id: "descriptors", label: "Structure & properties" }, { id: "activity", label: "Activity" },
  { id: "selectivity", label: "Selectivity" }, { id: "admet", label: "ADMET" },
  { id: "toxicity", label: "Toxicity" }, { id: "synthesis", label: "Synthesis" },
  { id: "docking", label: "Docking" },
] as const;

export function EvaluationPipeline({ jobs }: { jobs: Job[] }) {
  const { projectId, selection, busy } = useResearch();
  const [selected, setSelected] = useState<string[]>(["descriptors", "activity", "selectivity", "admet", "toxicity"]);
  const action = useAction();
  const molecule = useResource<Molecule>(`/molecules/${selection.molecule_id}`, { enabled: Boolean(selection.molecule_id) });
  const version = molecule.data?.versions?.find(item => item.version === selection.molecule_version);
  const projectJobs = jobs.filter(job => job.input.molecule_id === selection.molecule_id &&
    job.input.molecule_version_id === version?.id && (job.input.target_id || null) === (selection.target_id || null));
  const available = selected.filter(id => id !== "docking" || selection.pocket_id);
  return <MotionPanel className="evaluation-pipeline">
    <div className="flex-row justify-between"><div><h2>Evaluate a molecular version</h2><p className="muted">Select checks to run and review their evidence in the job queue.</p></div>
      <Button onClick={() => void action.run(() => mutate("/evaluations", { project_id: projectId, molecule_id: selection.molecule_id,
        molecule_version: selection.molecule_version, target_id: selection.target_id || null, pocket_id: selection.pocket_id || null,
        services: available, idempotency_key: crypto.randomUUID() }), "Evaluation queued for the pinned version.")}
        disabled={busy || action.busy || !version || !available.length}><CirclePlay size={16} />Run selected checks</Button></div>
    <ResearchSelectors />
    <div className="evaluation-steps">
      {evaluationSteps.map(step => {
        const job = projectJobs.find(item => item.kind === step.id);
        return <label key={step.id} className="evaluation-step">
          <input type="checkbox" checked={selected.includes(step.id)} disabled={step.id === "docking" && !selection.pocket_id}
            onChange={event => setSelected(event.target.checked ? [...selected, step.id] : selected.filter(value => value !== step.id))} />
          <span>{step.label}</span>
          <Status small value={job?.output?.status || job?.status || (step.id === "docking" && !selection.pocket_id ? "pocket required" : "ready to request")} />
        </label>;
      })}
    </div>
  </MotionPanel>;
}

type Template = { id: string; name: string; version: string };
type DerivedProduct = { smiles: string; profile: { descriptors: Record<string, Descriptor> }; atom_mapping: { product_atom: number; reactant_atom: number }[] };
type Transformation = { name: string; software: string; reactant: { smiles: string; descriptors: Record<string, Descriptor> }; products: DerivedProduct[] };

export function ChemistryWorkbench() {
  const { projectId, selection, update, busy } = useResearch();
  const templates = useResource<{ items: Template[]; available: boolean; detail: string }>("/virtual-chemistry/templates");
  const jobs = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId, kind: "structure_transform" })}`, { enabled: Boolean(projectId), pollInterval: 2500 });
  const [templateId, setTemplateId] = useState("ester_hydrolysis");
  const [selectedJob, setSelectedJob] = useState("");
  const [productIndex, setProductIndex] = useState(0);
  const [savedId, setSavedId] = useState("");
  const action = useAction();
  const job = jobs.data?.items.find(item => item.id === selectedJob) || jobs.data?.items[0];
  const result = job?.output?.status === "completed" ? job.output.data as unknown as Transformation : null;
  const product = result?.products[productIndex] || result?.products[0];
  const index = result?.products.indexOf(product!) ?? -1;
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!job || index < 0) return;
    const form = new FormData(event.currentTarget);
    void action.run(() => mutate<Molecule>(`/virtual-chemistry/${job.id}/products/${index}`, { confirmed: true, name: form.get("name") }), "Virtual product saved.", saved => {
      setSavedId(saved.id);
      void update({ molecule_id: saved.id, molecule_version: saved.current_version, stage: "evaluate" });
    });
  }
  return <section className="research-find mb-6" aria-label="Template experiments">
    <Panel title="Run a template experiment">
      <div className="panel-body research-form">
        <ResearchSelectors includeTarget={false} />
        <SelectField label="Transformation" value={templateId} onChange={setTemplateId} options={(templates.data?.items || []).map(item => ({ value: item.id, label: item.name }))} />
        {templates.error && <Notice tone="coral">The template registry could not be loaded.</Notice>}
        {templates.data && !templates.data.available && <Notice>{templates.data.detail}</Notice>}
        <Button disabled={busy || action.busy || !selection.molecule_id || !templates.data?.available} onClick={() => void action.run(() => mutate<Job>("/jobs", {
          project_id: projectId, kind: "structure_transform", molecule_id: selection.molecule_id, molecule_version: selection.molecule_version,
          target_id: selection.target_id || null, parameters: { template: templateId },
        }), "Template experiment queued.", result => { setSelectedJob(result.id); setProductIndex(0); setSavedId(""); })}><FlaskConical size={16} />Run transformation</Button>
      </div>
    </Panel>
    <Panel title="Virtual experiment results">
      <div className="panel-body">
        <QueryBoundary loading={jobs.loading} error={jobs.error} retry={() => void jobs.refetch()}>
          {job ? <>
            <SelectField label="Saved computation" value={job.id} onChange={id => { setSelectedJob(id); setProductIndex(0); setSavedId(""); }}
              options={(jobs.data?.items || []).map(item => ({ value: item.id, label: `${item.created_at.slice(0, 16).replace("T", " ")} · ${item.status}` }))} />
            <div className="flex-row mt-3"><Status value={job.output?.status || job.status} /><span>{job.output?.message || job.error}</span></div>
            {result && product && <>
              <p className="muted mt-3">{result.name} · {result.software} · simulation</p>
              <SelectField label="Product" value={String(index)} onChange={value => { setProductIndex(Number(value)); setSavedId(""); }}
                options={result.products.map((item, i) => ({ value: String(i), label: item.smiles }))} />
              <div className="reactant-product">
                <div><h3>Reactant</h3><SmilesPreview smiles={result.reactant.smiles} /></div><ArrowRight size={18} />
                <div><h3>Product</h3><SmilesPreview smiles={product.smiles} /></div>
              </div>
              <table className="matrix-table"><thead><tr><th>Calculated descriptor</th><th>Reactant</th><th>Product</th><th>Change</th></tr></thead>
                <tbody>{Object.entries(product.profile.descriptors).slice(0, 5).map(([name, descriptor]) => {
                  const before = result.reactant.descriptors[name]?.value;
                  return <tr key={name}><td>{name.replaceAll("_", " ")}</td><td>{number(before)}</td><td>{number(descriptor.value)}</td><td>{number(before == null || descriptor.value == null ? null : descriptor.value - before)}</td></tr>;
                })}</tbody>
              </table>
              <details className="mt-3"><summary>Atom provenance ({product.atom_mapping.length} mapped)</summary>
                <p className="muted">{product.atom_mapping.map(item => `${item.reactant_atom} → ${item.product_atom}`).join(", ")}</p></details>
              <Notice>{job.output?.limitations?.join(" ")}</Notice>
              <form className="research-form mt-3" onSubmit={save}>
                <label>Project molecule name<input name="name" required maxLength={200} /></label>
                <Button disabled={busy || action.busy}><Plus size={15} />Save and select product</Button>
              </form>
              {savedId && <Link className="text-link mt-3" href={`/molecules/${savedId}`}>Open saved product <ArrowRight size={15} /></Link>}
            </>}
          </> : <EmptyState compact title="No template results" description="Choose a molecular version and a supported transformation to begin." />}
        </QueryBoundary>
      </div>
    </Panel>
  </section>;
}

const responseFields = [
  ["dose_mg", "Simulated amount (mg)"], ["volume_l", "Distribution volume (L)"], ["clearance_l_h", "Clearance (L/h)"],
  ["ec50_mg_l", "EC50 (mg/L)"], ["max_effect_pct", "Maximum effect (%)"], ["duration_h", "Duration (h)"],
] as const;

export function ResponseWorkspace() {
  const { projectId, selection, busy } = useResearch();
  const action = useAction();
  const [jobId, setJobId] = useState("");
  const jobs = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId, kind: "response_simulation" })}`, { enabled: Boolean(projectId), pollInterval: 2500 });
  const job = jobs.data?.items.find(item => item.id === jobId) || jobs.data?.items[0];
  const result = job?.output?.data as { points?: { time_h: number; concentration_mg_l: number; effect_pct: number }[]; half_life_h?: number; method?: string } | undefined;
  const points: ScientificPoint[] = (result?.points || []).map((point, index) => ({ ...point, id: String(index), name: `${number(point.time_h)} h` }));
  return <div className="research-find mb-5">
    <Panel title="PK/PD response simulation">
      <div className="panel-body">
        <p className="muted">Single IV bolus, one compartment and direct Emax.</p>
        <ResearchSelectors includeTarget={false} />
        <form className="research-form mt-3" onSubmit={event => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          const parameters = Object.fromEntries(responseFields.map(([name]) => [name, Number(fields.get(name))]));
          void action.run(() => mutate<Job>("/jobs", { project_id: projectId, kind: "response_simulation", molecule_id: selection.molecule_id,
            molecule_version: selection.molecule_version, target_id: selection.target_id || null, parameters }),
          "Response simulation queued.", queued => setJobId(queued.id));
        }}>
          <div className="research-form-grid">{responseFields.map(([name, label]) => <label key={name}>{label}<input type="number" name={name} step="any" required /></label>)}</div>
          <Button disabled={busy || action.busy || !selection.molecule_id}><CirclePlay size={16} />Run simulation</Button>
        </form>
      </div>
    </Panel>
    <Panel title="Simulation evidence">
      <div className="panel-body">
        <QueryBoundary loading={jobs.loading} error={jobs.error} retry={() => void jobs.refetch()}>
          {job ? <>
            <SelectField label="Saved simulation" value={job.id} onChange={setJobId} options={(jobs.data?.items || []).map(item => ({ value: item.id, label: `${item.created_at.slice(0, 16).replace("T", " ")} · ${item.status}` }))} />
            <div className="flex-row mt-3"><Status value={job.output?.status || job.status} /><span>{job.output?.message || job.error}</span></div>
            {!!points.length && <>
              <h3 className="mt-4">Concentration over time</h3>
              <ScientificChart points={points} xKey="time_h" yKey="concentration_mg_l" xLabel="Time (h)" yLabel="Concentration (mg/L)" />
              <h3>Effect over time</h3>
              <ScientificChart points={points} xKey="time_h" yKey="effect_pct" xLabel="Time (h)" yLabel="Simulated effect (%)" />
              <p>Simulated half-life {number(result?.half_life_h)} h</p>
              <Notice tone="lilac">{job.output?.limitations?.join(" ")}</Notice>
            </>}
          </> : <EmptyState compact title="No response simulation" description="Choose a molecule and supply the model parameters." />}
        </QueryBoundary>
      </div>
    </Panel>
  </div>;
}

export function PocketWorkspace({ target, protein, structure }: { target: Target; protein?: Protein; structure?: StructureResponse }) {
  const { projectId, selection, busy, update } = useResearch();
  const [ligandIndex, setLigandIndex] = useState("0");
  const [radius, setRadius] = useState("5");
  const action = useAction();
  const ligands = structure?.summary?.ligands || [];
  const ligand = ligands[Number(ligandIndex)] || ligands[0];
  const active = target.pockets?.find(item => item.id === selection.pocket_id && item.protein_id === protein?.id);
  const residues = active?.residues as { chain: string; resi: number; residue: string; minimum_distance_angstrom?: number }[] | undefined;
  return <Panel title="Ligand contact pocket" className="mb-5">
    <div className="panel-body">
      {protein && !!ligands.length ? <>
        <div className="research-form research-form-grid">
          <SelectField label="Bound component" value={String(ligands.indexOf(ligand))} onChange={setLigandIndex}
            options={ligands.map((item, index) => ({ value: String(index), label: `${item.name} · ${item.chain}${item.residue_number}${item.insertion}` }))} />
          <label>Contact radius (Å)<input type="number" value={radius} onChange={event => setRadius(event.target.value)} min="3" max="8" step=".1" /></label>
        </div>
        <Button variant="secondary" className="mt-3" disabled={busy || action.busy || projectId !== target.project_id} onClick={() => void action.run(() =>
          mutate<Pocket>(`/proteins/${protein.id}/pockets`, { chain: ligand.chain, residue_number: ligand.residue_number, insertion: ligand.insertion,
            ligand_name: ligand.name, radius_angstrom: Number(radius) }), "Pocket geometry saved.", result => {
            void update({ target_id: target.id, pocket_id: result.id });
          })}><TargetIcon size={15} />Calculate and select pocket</Button>
      </> : <p className="muted">Import a structure with a resolved bound component to calculate its neighboring residues.</p>}
      {active && <div className="mt-4"><Status value={active.validation_status} small /> <strong>{active.name}</strong>
        <ul className="compact-status-list">{residues?.slice(0, 15).map((item, i) => <li key={i}><span>{item.chain} · {item.residue} {item.resi}</span><span>{number(item.minimum_distance_angstrom)} Å</span></li>)}</ul>
        <Link href="/analysis" className="text-link">Evaluate with this pocket <ArrowRight size={14} /></Link>
      </div>}
    </div>
  </Panel>;
}

export function labelServices(services: string[]) {
  return services.map(service => serviceLabels[service] || service.replaceAll("_", " "));
}
