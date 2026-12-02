"use client";
import { useState } from "react";
import { ArrowRight, FlaskConical, GitBranch, Plus } from "lucide-react";
import { useResource, useWorkspace } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { number } from "@/lib/format";
import type { CapabilitiesResponse, Job, PageResult, Prediction, Reaction } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, PageHeading, Panel, QueryBoundary, RecordForm, SelectField, Status } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { ApprovalDialog, CapabilityNotice, JobInspector, JobList, PredictionEvidence, ProjectRequired } from "../scientific/evidence";
import { SmilesPreview } from "../scientific/viewer";
import { ChemistryWorkbench } from "../scientific/research-tools";
export function VirtualChemistryPage() {
  const { projectId } = useWorkspace();
  const query = useResource<PageResult<Reaction>>(`/reactions${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const capabilities = useResource<CapabilitiesResponse>("/capabilities");
  const jobs = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 3000 });
  const [selectedId, setSelectedId] = useState(""), [creating, setCreating] = useState(false), [reviewing, setReviewing] = useState(false), [inspected, setInspected] = useState<Job | null>(null);
  const reaction = query.data?.items.find(item => item.id === selectedId) || query.data?.items[0];
  const rawPredictions = reaction?.evidence.predictions;
  const predictionEvidence = Array.isArray(rawPredictions) ? (rawPredictions as (Prediction & { timestamp: string })[]).map((prediction, index) => ({
    ...prediction, id: `${reaction?.id}-${index}`, created_at: prediction.timestamp
  })) : [];
  const engineData = reaction?.evidence.data as { products?: string[] } | undefined;
  const action = useAction();
  return <div className="page">

    <PageHeading eyebrow="Virtual chemistry & synthesis evidence" title="Reaction workspace" description="Record reactants, conditions and route hypotheses, then inspect engine evidence and human review." actions={<Button onClick={() => setCreating(true)} disabled={!projectId}>

      <Plus size={16} />

      {"Record reaction"}

    </Button>} />

    <ProjectRequired>
      <ChemistryWorkbench />

      <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

        <div className="chemistry-grid">

          <aside className="workspace-controls" aria-label="Reaction tools">

            <h2>

              {"Reaction records"}

            </h2>

            <SelectField label="Current reaction" value={reaction?.id || ""} onChange={setSelectedId} options={query.data?.items.length ? query.data.items.map(item => ({ value: item.id, label: item.name })) : [{ value: "", label: "No reactions recorded" }]} />

            <div style={{ marginTop: 22 }}>

              <Button variant="secondary" style={{ width: "100%", marginBottom: 10 }} disabled={!reaction || action.busy} onClick={() => void action.run(() => mutate("/jobs", {
                project_id: projectId, reaction_id: reaction?.id, kind: "reaction", parameters: {}
              }), "Reaction prediction job queued.")}>

                <FlaskConical size={15} />

                {"Evaluate reaction"}

              </Button>

              <Button variant="secondary" style={{ width: "100%" }} disabled={!reaction || action.busy} onClick={() => void action.run(() => mutate("/jobs", {
                project_id: projectId, reaction_id: reaction?.id, kind: "retrosynthesis", parameters: {}
              }), "Retrosynthesis request queued.")}>

                <GitBranch size={15} />

                {"Explore route alternatives"}

              </Button>

            </div>

            <div style={{ marginTop: 23 }}>

              <CapabilityNotice capability={capabilities.data?.items.find(item => item.service === "reaction")} />

            </div>

          </aside>

          <section className="studio-center">

            <div className="studio-center-heading">

              <h2>

                {reaction?.name || "Reaction canvas"}

              </h2>

              {reaction && <Status value={reaction.status} small />}

            </div>

            {reaction ? <div className="reaction-canvas">

              <div className="reaction-equation">

                {reaction.reactants.map((smiles, index) => <div className="reaction-compound" key={`${smiles}-${index}`}>

                  <SmilesPreview smiles={smiles} />

                  <code>

                    {smiles}

                  </code>

                  <span className="muted text-xs">

                    {"Reactant "}

                    {index + 1}

                  </span>

                </div>)}

                <div className="reaction-arrow">

                  <small>

                    {reaction.catalysts.join(", ") || "Catalyst unspecified"}

                  </small>

                  <ArrowRight size={40} strokeWidth={1.2} />

                  <small>

                    {reaction.solvent || "Solvent unspecified"}

                  </small>

                </div>

                {reaction.products.length ? reaction.products.map((smiles, index) => <div className="reaction-compound" key={`${smiles}-${index}`}>

                  <SmilesPreview smiles={smiles} />

                  <code>

                    {smiles}

                  </code>

                  <span className="muted text-xs">

                    {"User-entered product"}

                  </span>

                </div>) : <div className="reaction-compound">

                  <p className="muted text-xs">

                    {"Product evidence unavailable"}

                  </p>

                  <span className="status-dot amber" />

                </div>}

              </div>

              <dl className="reaction-conditions">

                <DataPair label="Temperature" value={reaction.temperature_c == null ? "Unspecified" : `${number(reaction.temperature_c)} °C`} mono />

                <DataPair label="Pressure" value={reaction.pressure_bar == null ? "Unspecified" : `${number(reaction.pressure_bar)} bar`} mono />

                <DataPair label="Duration" value={reaction.duration_hours == null ? "Unspecified" : `${number(reaction.duration_hours)} h`} mono />

              </dl>

              <Notice>

                {"Reactants, products and conditions are human-entered records. A product drawing does not establish that the reaction will occur."}

              </Notice>

              {engineData?.products?.length ? <section>
                <h3>Engine-proposed products</h3>
                <p className="scientific-notice">Computational prediction. Experimental validation required.</p>
                <div className="reaction-equation">{engineData.products.map((smiles, index) => <div className="reaction-compound" key={`${smiles}-${index}`}>
                  <SmilesPreview smiles={smiles} /><code>{smiles}</code><span className="muted text-xs">Engine proposal</span>
                </div>)}</div>
              </section> : null}

            </div>
              : <EmptyState icon={<FlaskConical size={34} />} title="Record a chemical hypothesis" description="Define real reactants, expected products and reaction conditions with source attribution." action={<Button onClick={() => setCreating(true)}>

                {"Record reaction"}

              </Button>} />}

          </section>

          <aside className="workspace-objectives" aria-label="Route evidence">

            <h2>

              {"Route evidence"}

            </h2>

            <dl>
              <DataPair label="Predicted yield range" value={predictionEvidence.some(item => item.property.includes("yield")) ? "Inspect engine evidence below" : "Unavailable"} />

              <DataPair label="Side-product risk" value={predictionEvidence.some(item => item.property.includes("side_product")) ? "Inspect engine evidence below" : "Unassessed"} />

              <DataPair label="Synthesis confidence" value={predictionEvidence.some(item => item.property.includes("synthesis")) ? "Inspect engine evidence below" : "Unassessed"} />

              <DataPair label="Starting-material availability" value={reaction?.routes.some(route => route.starting_materials.length) ? "Inspect source records in route alternatives" : "Source verification required"} />

              <DataPair label="Route alternatives" value={reaction?.routes.length ? `${reaction.routes.length} service records` : "Engine required"} />

            </dl>
            {predictionEvidence.map(prediction => <PredictionEvidence key={prediction.id} prediction={prediction} compact />)}
            <CapabilityNotice capability={capabilities.data?.items.find(item => item.service === "retrosynthesis")} />

            <Button variant="secondary" disabled={!reaction} onClick={() => setReviewing(true)}>

              {"Human chemistry review"}

            </Button>

          </aside>

        </div>

        <Panel title="Route timeline" className="mt-5">

          {reaction?.routes.filter(route => route.steps.length).map(route => <details className="panel-body" key={route.id}>
            <summary>Route {route.id.slice(0, 8)} · {route.status} · {route.steps.length} steps</summary>
            <p className="scientific-notice">Computational prediction. Experimental validation required.</p>
            <dl><DataPair label="Starting materials" value={route.starting_materials.length ? JSON.stringify(route.starting_materials) : "Availability unverified"} />
              <DataPair label="Source provenance" value={reaction.provenance_id || "Unavailable"} mono /></dl>
          </details>)}

          {reaction?.routes.some(route => route.steps.length) ? <div className="route-timeline">

            {reaction.routes.flatMap(route => route.steps.map((step, index) => <div key={`${route.id}-${index}`} className="route-step">

              <strong>

                {String(step.name || `Step ${index + 1}`)}

              </strong>

              <span>

                {String(step.status || route.status)}

              </span>

            </div>))}

          </div>
            : <EmptyState compact title="No validated route steps available" description="The retrosynthesis interface stores its availability state. Human-entered reactions are retained independently of engine connectivity." />}

        </Panel>

        <Panel title="Chemical analysis jobs" className="mt-5">

          <JobList jobs={jobs.data?.items.filter(job => ["reaction", "retrosynthesis", "synthesis"].includes(job.kind)) || []} onInspect={setInspected} />

        </Panel>

      </QueryBoundary>

    </ProjectRequired>

    <Modal open={creating} title="Record a source-linked reaction" onClose={() => setCreating(false)} wide>

      <RecordForm fields={[{
        name: "name", label: "Reaction name", required: true
      }, {
        name: "reactants", label: "Reactants · one SMILES per line", type: "textarea", required: true
      }, {
        name: "products", label: "Expected products · one SMILES per line", type: "textarea", help: "Optional human-entered hypothesis. No engine prediction is inferred."
      }, {
        name: "catalysts", label: "Catalysts · one per line", type: "textarea"
      }, { name: "solvent", label: "Solvent" }, {
        name: "temperature_c", label: "Temperature (°C)", type: "number", min: -273.15
      }, {
        name: "pressure_bar", label: "Pressure (bar)", type: "number", min: 0
      }, {
        name: "duration_hours", label: "Duration (hours)", type: "number", min: 0
      }, {
        name: "source_url", label: "Literature or source attribution", required: true
      }]} submitLabel="Save reaction record" busy={action.busy} onSubmit={values => {
        const list = (value: string) => value.split("\n").map(line => line.trim()).filter(Boolean); void action.run(() => mutate<Reaction>("/reactions", {
          project_id: projectId, name: values.name, reactants: list(values.reactants), products: list(values.products), catalysts: list(values.catalysts), solvent: values.solvent || null, temperature_c: values.temperature_c ? Number(values.temperature_c) : null, pressure_bar: values.pressure_bar ? Number(values.pressure_bar) : null, duration_hours: values.duration_hours ? Number(values.duration_hours) : null, source_url: values.source_url
        }), "Reaction saved with source and conditions.", result => { setSelectedId(result.id); setCreating(false); });
      }} />

    </Modal>

    {reaction && <ApprovalDialog open={reviewing} onClose={() => setReviewing(false)} resourceType="reactions" resourceId={reaction.id} name={reaction.name} />}

    <JobInspector job={jobs.data?.items.find(job => job.id === inspected?.id) || inspected} onClose={() => setInspected(null)} />

  </div>;
}
