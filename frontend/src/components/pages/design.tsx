"use client";
import Link from "next/link";
import { useState } from "react";
import { Check, GitCompareArrows, Layers3, Plus, Sparkles, X } from "lucide-react";
import { useResource } from "@platform";
import { mutate, queryString } from "@/lib/api";
import type { CapabilitiesResponse, Job, Molecule, PageResult, StructureResponse } from "@/lib/types";
import { Button, EmptyState, Modal, Notice, PageHeading, Panel, QueryBoundary, RecordForm, SelectField, Status } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { CapabilityNotice, JobInspector, JobList, MolecularPreview, ProjectRequired } from "../scientific/evidence";
import { ResearchSelectors } from "../scientific/research-tools";
import { useResearch } from "../research-context";
import { MolecularViewer } from "../scientific/viewer";
export function DesignStudioPage() {
  const { projectId, selection, update } = useResearch();
  const moleculeId = selection.molecule_id, targetId = selection.target_id;
  const [mode, setMode] = useState("2d"), [scaffold, setScaffold] = useState(""), [count, setCount] = useState("8"), [constraints, setConstraints] = useState<Record<string, string>>({}), [modifying, setModifying] = useState(false), [inspected, setInspected] = useState<Job | null>(null);
  const molecule = useResource<Molecule>(`/molecules/${moleculeId}`, { enabled: Boolean(moleculeId) });
  const version = molecule.data?.versions?.find(item => item.version === selection.molecule_version);
  const reference = molecule.data && version ? { ...molecule.data, current_version: version.version, smiles: version.smiles,
    svg_key: version.svg_key, validation_status: version.validation_status } : molecule.data;
  const structure = useResource<StructureResponse>(`/molecules/${moleculeId}/structure${queryString({ version: selection.molecule_version })}`, { enabled: Boolean(moleculeId) && mode === "3d" });
  const jobs = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 3000 });
  const capabilities = useResource<CapabilitiesResponse>("/capabilities");
  const generation = capabilities.data?.items.find(item => item.service === "generation");
  const action = useAction();
  const objectiveFields = [{ key: "min_pIC50", label: "Activity · minimum pIC50" }, { key: "min_selectivity", label: "Selectivity · minimum fold" }, { key: "min_logS", label: "Solubility · minimum logS" }, { key: "max_herg", label: "hERG risk · maximum probability" }, { key: "min_synthesis", label: "Synthesis feasibility · minimum" }, { key: "min_diversity", label: "Portfolio diversity · minimum" }, { key: "min_novelty", label: "Novelty · minimum" }];
  const designJobs = jobs.data?.items.filter(job => job.kind === "generation") || [];
  return <div className="page">

    <PageHeading eyebrow="Human-guided molecular design" title="Design studio" description="Explore target-guided proposals and structural modifications within explicit scientific constraints." actions={<Link href="/candidates" className="button button-secondary">

      <GitCompareArrows size={16} />

      {"Open candidate portfolio"}

    </Link>} />

    <ProjectRequired>

      <div className="studio-grid">

        <aside className="workspace-controls" aria-label="Target and design constraints">

          <h2>

            {"Target & molecular input"}

          </h2>

          <ResearchSelectors />

          <label className="form-field">

            <span>

              {"Scaffold constraint · SMILES"}

            </span>

            <textarea rows={3} value={scaffold} onChange={event => setScaffold(event.target.value)} placeholder="Optional fixed scaffold" />

          </label>

          <SelectField label="Requested proposals" value={count} onChange={setCount} options={[4, 8, 12, 24].map(value => ({ value: String(value), label: `${value} molecules` }))} />

          <Button style={{ width: "100%", marginTop: 22 }} disabled={!targetId || action.busy} onClick={() => void action.run(() => mutate("/jobs", {
            kind: "generation", project_id: projectId, molecule_id: moleculeId || null, molecule_version: selection.molecule_version, target_id: targetId, parameters: {
              scaffold, count: Number(count), constraints: Object.fromEntries(Object.entries(constraints).filter(([, value]) => value !== "").map(([key, value]) => [key, Number(value)]))
            }
          }), "Target-guided generation request queued.")}>

            <Sparkles size={16} />

            {"Queue design request"}

          </Button>

          <div style={{ marginTop: 20 }}>

            <CapabilityNotice capability={generation} />

          </div>

        </aside>

        <section className="studio-center">

          <div className="studio-center-heading">

            <h2>

              {"Reference & design geometry"}

            </h2>

            <div className="flex-row">

              <Button variant={mode === "2d" ? "secondary" : "ghost"} onClick={() => setMode("2d")} aria-pressed={mode === "2d"}>

                {"2D"}

              </Button>

              <Button variant={mode === "3d" ? "secondary" : "ghost"} onClick={() => setMode("3d")} aria-pressed={mode === "3d"}>

                {"3D"}

              </Button>

            </div>

          </div>

          {moleculeId ? <QueryBoundary loading={molecule.loading} error={molecule.error} retry={() => void molecule.refetch()}>

            {reference && <>

              {mode === "3d" ? <MolecularViewer structure={structure.data} height={430} />
                : <div style={{ padding: 26 }}>

                  <MolecularPreview molecule={reference} />

                  <div style={{ marginTop: 22 }}>

                    <h2>

                      {reference.name}

                    </h2>

                    <p className="mono muted text-xs">

                      {reference?.smiles || "Reference structure awaiting source verification"}

                    </p>

                    <Status value={reference?.validation_status} />

                  </div>

                </div>}

              <div className="panel-body">

                <div className="flex-row">

                  <Button variant="secondary" onClick={() => setModifying(true)}>

                    {"Modify molecular structure"}

                  </Button>

                  <Button variant="ghost" disabled={action.busy} onClick={() => void action.run(() => mutate(`/molecules/${moleculeId}`, { status: "accepted" }, "PATCH"), "Researcher acceptance recorded.")}>

                    <Check size={15} />

                    {"Accept"}

                  </Button>

                  <Button variant="ghost" disabled={action.busy} onClick={() => void action.run(() => mutate(`/molecules/${moleculeId}`, { status: "rejected" }, "PATCH"), "Researcher rejection recorded.")}>

                    <X size={15} />

                    {"Reject"}

                  </Button>

                  <Button variant="secondary" disabled={action.busy} onClick={() => void action.run(() => mutate("/candidates", {
                    project_id: projectId, molecule_id: moleculeId, molecule_version: selection.molecule_version,
                    category: "review", scientific_reason: "Human-guided nomination from the Design Studio for evidence review."
                  }), "Molecular version promoted to portfolio review.")}>

                    <Plus size={15} />

                    {"Promote to review"}

                  </Button>

                </div>

              </div>

            </>}

          </QueryBoundary>
            : <EmptyState icon={<Layers3 size={32} />} title="Select a reference ligand" description="Inspect a real chemical structure before modifying a scaffold or requesting target-guided molecular proposals." />}

          <div className="panel-body">

            <Notice>

              {"AI-generated — experimentally unvalidated"}

            </Notice>

          </div>

        </section>

        <aside className="workspace-objectives" aria-label="Property objectives">

          <h2>

            {"Property objectives"}

          </h2>

          {objectiveFields.map(field => <label key={field.key} className="constraint-row form-field">

            <span>

              {field.label}

            </span>

            <input type="number" step="any" value={constraints[field.key] || ""} onChange={event => setConstraints(previous => ({ ...previous, [field.key]: event.target.value }))} placeholder="Unspecified" />

          </label>)}

          <Notice tone="lilac">

            {"These are requested design objectives. Predictions and feasibility claims require separate validated services."}

          </Notice>

        </aside>

      </div>

      <Panel className="studio-comparison-strip" title="Generation jobs & proposal evidence">

        <QueryBoundary loading={jobs.loading} error={jobs.error} retry={() => void jobs.refetch()}>

          <JobList jobs={designJobs} emptyTitle="No molecular generation requests" onInspect={setInspected} />

        </QueryBoundary>

      </Panel>

    </ProjectRequired>

    <Modal open={modifying} title="Human-guided structure modification" onClose={() => setModifying(false)}>

      <RecordForm fields={[{
        name: "smiles", label: "Modified isomeric SMILES", type: "textarea", required: true, defaultValue: reference?.smiles || ""
      }, {
        name: "reason", label: "Chemical rationale", type: "textarea", required: true
      }]} submitLabel="Create molecular version" busy={action.busy} onSubmit={values => void action.run(() => mutate<{ version: number }>(
        `/molecules/${moleculeId}/versions`, { ...values, base_version: selection.molecule_version }), "Modified structure stored as a molecular version.", result => {
          setModifying(false);
          void update({ molecule_version: result.version });
        })} />

    </Modal>

    <JobInspector job={jobs.data?.items.find(job => job.id === inspected?.id) || inspected} onClose={() => setInspected(null)} />

  </div>;
}
