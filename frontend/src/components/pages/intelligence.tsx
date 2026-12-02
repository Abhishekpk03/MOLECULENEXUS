"use client";
import Link from "next/link";
import { useState } from "react";
import { Activity, ArrowRight, Database, FlaskConical, GitBranch, Play, RefreshCw, ShieldQuestion } from "lucide-react";
import { FlowCanvas, useResource } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { date, humanize, money, number } from "@/lib/format";
import { serviceLabels } from "@/lib/navigation";
import type { CapabilitiesResponse, Dataset, Job, ModelVersion, PageResult, Prediction, RoutingDecision, ScientificModel, Session } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, PageHeading, Panel, QueryBoundary, RecordForm, SearchField, SelectField, Status, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { ApprovalDialog, CapabilityNotice, JobInspector, JobList, PredictionEvidence, ProjectRequired } from "../scientific/evidence";
import { useResearch } from "../research-context";
import { EvaluationPipeline, ResearchSelectors, ResponseWorkspace } from "../scientific/research-tools";
import { ModelManager } from "../scientific/model-manager";
export function ModelObservatoryPage() {
  const query = useResource<PageResult<ScientificModel> & {
    datasets: Dataset[];
  }>("/models");
  const catalogue = useResource<{ items: { id: string; name: string; category: string; tasks: string[]; representation: string; status: string; hardware: string; license: string; notes: string }[] }>("/models/catalogue");
  const [search, setSearch] = useState(""), [status, setStatus] = useState(""), [selectedModel, setModel] = useState<ScientificModel | null>(null), [tab, setTab] = useState("models");
  const [manageOpen, setManageOpen] = useState(false), [review, setReview] = useState<{ version: ModelVersion; name: string } | null>(null);
  const session = useResource<Session>("/auth/me");
  const action = useAction();
  const model = query.data?.items.find(item => item.id === selectedModel?.id) || selectedModel;
  const models = (query.data?.items || []).filter(item => `${item.name} ${item.family} ${item.supported_properties.join(" ")}`.toLowerCase().includes(search.toLowerCase()) && (!status || item.capability?.status === status));
  function validationValue(version: ModelVersion | undefined, key: string) { const value = version?.validation[key]; return value === undefined || value === null ? "Unavailable" : typeof value === "object" ? JSON.stringify(value) : String(value); }
  return <div className="page">

    <PageHeading eyebrow="Models & evidence" title="Model observatory" description="Inspect the applicability, calibration and validation evidence behind each scientific service." actions={<>
      <Button variant="secondary" disabled={!session.data?.permissions.includes("models")} onClick={() => setManageOpen(true)}>Register model or dataset</Button>
      <Link href="/model-router" className="button button-primary">

      <GitBranch size={16} />

      {"Open adaptive router"}

    </Link></>} />

    <Tabs active={tab} onChange={setTab} tabs={[{
      id: "models", label: "Scientific model registry", count: query.data?.total
    }, {
      id: "catalogue", label: "Architecture catalogue", count: catalogue.data?.items.length
    }, {
      id: "datasets", label: "Versioned datasets", count: query.data?.datasets.length
    }]} />

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {tab === "models" ? <>

        <div className="toolbar">

          <SearchField value={search} onChange={setSearch} placeholder="Search models, families or endpoints…" />

          <SelectField label="Integration status" value={status} onChange={setStatus} options={[{ value: "", label: "All capabilities" }, ...["CONNECTED", "BLOCKED", "AWAITING CREDENTIALS", "AWAITING SCIENTIFIC VALIDATION"].map(value => ({ value, label: value }))]} />

        </div>

        <div className="model-catalogue">

          {models.map(item => {
            const version = item.versions[0];
            return <article className="model-row" key={item.id}>

              <div>

                <p className="eyebrow">

                  {item.family}

                </p>

                <h2>

                  {item.name}

                </h2>

                <div className="model-meta">

                  <code>

                    {version?.version || "Unconfigured"}

                  </code>

                  <Status value={item.capability?.status || item.status} small />

                </div>

                <div className="model-properties">

                  {item.supported_properties.map(property => <span key={property} className="mono">

                    {property}

                  </span>)}

                </div>

              </div>

              <div>

                <p>

                  {item.description}

                </p>

                <dl className="validation-grid">

                  <DataPair label="Scaffold split" value={validationValue(version, "scaffold_split")} />

                  <DataPair label="Temporal split" value={validationValue(version, "temporal_split")} />

                  <DataPair label="External validation" value={validationValue(version, "external_validation")} />

                  <DataPair label="Calibration" value={typeof version?.calibration.status === "string" ? version.calibration.status : "Unassessed"} />

                  <DataPair label="OOD performance" value={validationValue(version, "ood_performance")} />

                  <DataPair label="Deployment" value={version?.deployment_status || "Unavailable"} />

                </dl>

              </div>

              <Button variant="secondary" className="model-evidence-button" onClick={() => setModel(item)}>

                {"Inspect evidence"}

                <ArrowRight size={15} />

              </Button>

            </article>;
          })}

          {!models.length && <EmptyState icon={<Activity size={28} />} title="No matching models" description="Adjust the property or integration filters to inspect registered model interfaces." />}

        </div>

      </> : tab === "catalogue" ? <div className="model-catalogue">
        {(catalogue.data?.items || []).map(entry => (
          <article className="model-row" key={entry.id}>
            <div>
              <p className="eyebrow">{entry.category}</p>
              <h2>{entry.name}</h2>
              <div className="model-meta">
                <code>{entry.hardware}</code>
                <Status value={entry.status === "local_cpu_ready" ? "connected" : "awaiting_credentials"} small />
              </div>
              <div className="model-properties">
                {entry.tasks.map(t => <span key={t} className="mono">{t}</span>)}
              </div>
            </div>
            <div>
              <p>{entry.notes}</p>
              <dl className="validation-grid">
                <DataPair label="Representation" value={entry.representation} />
                <DataPair label="License" value={entry.license} />
              </dl>
            </div>
          </article>
        ))}
      </div> : <div className="stack">

          {query.data?.datasets.map(dataset => <Panel key={dataset.id}>

            <div className="panel-body">

              <div className="flex-row">

                <Database size={24} className="text-lilac" />

                <h2 style={{ flex: 1, margin: 0 }}>

                  {dataset.name}

                </h2>

                <Status value={dataset.status} />

              </div>

              <dl className="three-column">

                <DataPair label="Dataset version" value={dataset.version} mono />

                <DataPair label="Source records" value={dataset.record_count == null ? "Unavailable" : String(dataset.record_count)} />

                <DataPair label="Source" value={<a href={dataset.source_url} target="_blank" rel="noreferrer">

                  {dataset.source_url}

                </a>} />

                <DataPair label="Licensing" value={dataset.license} />

                <DataPair label="Content hash" value={dataset.content_hash || "Awaiting import"} mono />

                <DataPair label="Validation" value={<Status value={dataset.validation_status} small />} />

              </dl>

            </div>

          </Panel>)}

        </div>}

    </QueryBoundary>

    <Modal open={Boolean(model)} title={model ? `${model.name} · validation evidence` : "Model evidence"} onClose={() => setModel(null)} wide>

      {model && <div className="stack">

        <CapabilityNotice capability={model.capability || undefined} />

        {model.versions.map(version => <Panel key={version.id}>

          <div className="panel-body">

            <h3>

              {"Model version "}

              <code>

                {version.version}

              </code>

            </h3>

            <dl className="three-column">

              <DataPair label="Dataset reference" value={version.dataset_id || "No training dataset registered"} mono />

              <DataPair label="Runtime estimate" value={version.runtime_seconds == null ? "Unavailable" : `${number(version.runtime_seconds)} seconds`} />

              <DataPair label="Cost estimate" value={money(version.cost_usd)} />

            </dl>

            <h3>

              {"Validation and calibration records"}

            </h3>

            <pre className="json-evidence">

              {JSON.stringify({
                validation: version.validation, calibration: version.calibration, applicability: version.applicability, drift: version.drift
              }, null, 2)}

            </pre>

            <Notice>

              {"Absent validation metrics are unavailable. A registered service interface requires independent scientific validation before predictive deployment."}

            </Notice>

            <div className="flex-row" style={{ marginTop: 14 }}>
              <Button variant="secondary" disabled={!session.data?.permissions.includes("approve") || version.validation_status === "computational_calculation"} onClick={() => { setReview({ version, name: `${model.name} · ${version.version}` }); setModel(null); }}>Review model release</Button>
              <Button variant="secondary" disabled={!session.data?.permissions.includes("models") || version.validation_status !== "scientifically_validated" || version.deployment_status === "connected" || action.busy}
                onClick={() => void action.run(() => mutate(`/model-versions/${version.id}/connect`), "Pinned model engine connection verified.")}>Verify engine connection</Button>
            </div>

          </div>

        </Panel>)}

      </div>}

    </Modal>

    <ModelManager open={manageOpen} onClose={() => setManageOpen(false)} models={query.data?.items || []} datasets={query.data?.datasets || []} />
    <ApprovalDialog open={Boolean(review)} onClose={() => setReview(null)} resourceType="model-versions" resourceId={review?.version.id || ""} name={review?.name || "Model release"} />

  </div>;
}
export function ModelRouterPage() {
  const { projectId, selection, busy } = useResearch();
  const moleculeId = selection.molecule_id, targetId = selection.target_id;
  const [property, setProperty] = useState("pIC50"), [selectedId, setSelectedId] = useState(""), [overrideOpen, setOverrideOpen] = useState(false);
  const history = useResource<PageResult<RoutingDecision>>(`/router/decisions${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const selected = history.data?.items.find(item => item.id === selectedId) || history.data?.items[0];
  const action = useAction();
  return <div className="page">

    <PageHeading eyebrow="Adaptive scientific inference" title="Model router" description="Select compatible models using molecular context, validated applicability and uncertainty evidence." actions={<Link href="/model-observatory" className="button button-secondary">

      {"Inspect model registry"}

      <ArrowRight size={15} />

    </Link>} />

    <ProjectRequired>

      <Panel>

        <div className="router-inputs">

          <ResearchSelectors />

          <SelectField label="Property to evaluate" value={property} onChange={setProperty} options={["pIC50", "binding_affinity", "logS", "herg", "caco2", "molecular_weight", "logp", "tpsa", "synthesis_feasibility"].map(value => ({ value, label: humanize(value) }))} />

          <Button disabled={!moleculeId || action.busy || busy} onClick={() => void action.run(() => mutate<RoutingDecision>("/router/decisions", {
            project_id: projectId, molecule_id: moleculeId, molecule_version: selection.molecule_version, target_id: targetId || null, property
          }), "Routing decision and evidence persisted.", result => setSelectedId(result.id))}>

            <GitBranch size={16} />

            {"Evaluate routing"}

          </Button>

        </div>

        <FlowCanvas decision={selected} />
        {!!selected?.evidence.candidates.length && <div className="panel-body overflow-x-auto" role="region" aria-label="Model comparison" tabIndex={0}>
          <h2>Model comparison</h2>
          <table className="matrix-table"><thead><tr><th>Model and version</th><th>Origin</th><th>Validation RMSE</th><th>Holdout MAE</th><th>Holdout R²</th><th>Eligibility</th></tr></thead>
            <tbody>{selected.evidence.candidates.map(model => {
              const metrics = model.validation.metrics as { validation?: { rmse?: number }; test?: { mae?: number; r2?: number } } | undefined;
              return <tr key={model.model_version_id}><td>{model.name}<br /><code>{model.version}</code></td>
                <td>{model.origin?.replaceAll("_", " ") || "Unspecified"}</td><td>{number(metrics?.validation?.rmse)}</td>
                <td>{number(metrics?.test?.mae)}</td><td>{number(metrics?.test?.r2)}</td>
                <td>{model.compatible ? "Eligible" : model.reasons.join(" · ")}</td></tr>;
            })}</tbody>
          </table>
          <p className="muted text-xs">The router compares errors only for matching holdout cohorts and units.</p>
        </div>}

        <div className="router-explanation">

          <div className="flex-row">

            <h2 style={{ flex: 1, margin: 0 }}>

              {"Recorded decision explanation"}

            </h2>

            {selected && <Status value={selected.selected_model_version_id ? "Model selected" : "No eligible model"} small />}

            <Button variant="secondary" disabled={!selected?.evidence.candidates.some(model => model.compatible)} onClick={() => setOverrideOpen(true)}>

              {"Document human override"}

            </Button>

          </div>

          <p style={{ marginTop: 14 }}>

            {selected?.explanation || "Select molecular and target inputs, then evaluate the versioned model registry. Every decision records the reasons for model eligibility and exclusion."}

          </p>

          {selected && <dl className="three-column">

            <DataPair label="Selected model" value={selected.evidence.selected?.name || "Unavailable"} />

            <DataPair label="Runtime / cost" value={selected.evidence.selected ? `${number(selected.evidence.selected.runtime_seconds)} seconds · ${money(selected.evidence.selected.cost_usd)}` : "Unavailable"} />

            <DataPair label="Uncertainty / disagreement" value={`${number(selected.evidence.uncertainty)} / ${number(selected.evidence.model_disagreement)}`} />

            <DataPair label="Decision timestamp" value={date(selected.created_at)} />

            <DataPair label="Input property" value={selected.property} mono />

            <DataPair label="Selection policy" value={selected.evidence.selection_policy} />

          </dl>}

        </div>

      </Panel>

      <Panel title="Routing history" className="mt-5">

        <QueryBoundary loading={history.loading} error={history.error} retry={() => void history.refetch()}>

          {history.data?.items.length ? <div className="data-table-wrap">

            <table className="data-table">

              <thead>

                <tr>

                  <th>

                    {"Timestamp"}

                  </th>

                  <th>

                    {"Property"}

                  </th>

                  <th>

                    {"Selected model"}

                  </th>

                  <th>

                    {"Decision"}

                  </th>

                  <th>

                    {"Evidence"}

                  </th>

                </tr>

              </thead>

              <tbody>

                {history.data.items.map(decision => <tr key={decision.id} className={selected?.id === decision.id ? "selected" : ""}>

                  <td>

                    {date(decision.created_at)}

                  </td>

                  <td className="mono">

                    {decision.property}

                  </td>

                  <td>

                    {decision.evidence.selected?.name || "No eligible model"}

                  </td>

                  <td>

                    {decision.override_reason ? "Human override" : "Evidence-based routing"}

                  </td>

                  <td>

                    <Button variant="ghost" onClick={() => setSelectedId(decision.id)}>

                      {"Inspect"}

                      <ArrowRight size={14} />

                    </Button>

                  </td>

                </tr>)}

              </tbody>

            </table>

          </div>
            : <EmptyState compact icon={<GitBranch size={24} />} title="No routing decisions yet" description="An evaluation stores the molecular profile, candidate models and reasons behind the decision." />}

        </QueryBoundary>

      </Panel>

    </ProjectRequired>

    <Modal open={overrideOpen} title="Document a model-routing override" onClose={() => setOverrideOpen(false)}>

      <Notice>

        {"A human override must select an available, property-compatible model and record its scientific rationale."}

      </Notice>

      <div style={{ marginTop: 18 }}>

        <RecordForm fields={[{
          name: "model_version_id", label: "Compatible model version", type: "select", required: true, options: (selected?.evidence.candidates || []).filter(model => model.compatible).map(model => ({ value: model.model_version_id, label: `${model.name} · ${model.version}` }))
        }, {
          name: "reason", label: "Scientific rationale", type: "textarea", required: true
        }]} submitLabel="Record override" busy={action.busy} onSubmit={values => void action.run(() => mutate<RoutingDecision>(`/router/decisions/${selected?.id}/override`, values), "Human routing override recorded.", result => { setSelectedId(result.id); setOverrideOpen(false); })} />

      </div>

    </Modal>

  </div>;
}
export function AnalysisPage() {
  const { projectId, selection, busy } = useResearch();
  const moleculeId = selection.molecule_id, targetId = selection.target_id;
  const capabilities = useResource<CapabilitiesResponse>("/capabilities");
  const jobs = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 2500 });
  const predictions = useResource<PageResult<Prediction>>(`/predictions${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 5000 });
  const [service, setService] = useState("descriptors"), [tab, setTab] = useState("jobs"), [inspected, setInspected] = useState<Job | null>(null);
  const [analysisView, setAnalysisView] = useState("evaluation");
  const [requestedProperty, setRequestedProperty] = useState("");
  const action = useAction();
  const activeCapability = capabilities.data?.items.find(capability => capability.service === service);
  const endpoint = activeCapability?.properties.includes(requestedProperty) ? requestedProperty : activeCapability?.properties[0];
  return <div className="page">

    <PageHeading eyebrow="Scientific computation" title="Analysis workspace" description="Submit versioned molecular inputs, track asynchronous jobs and inspect complete prediction provenance." actions={<Button variant="secondary" onClick={() => { void jobs.refetch(); void predictions.refetch(); }}>

      <RefreshCw size={16} />

      {"Refresh evidence"}

    </Button>} />

    <ProjectRequired>
      <div className="flex-row mb-4" aria-label="Analysis workspace view">
        <Button variant={analysisView === "evaluation" ? "primary" : "secondary"} aria-pressed={analysisView === "evaluation"} onClick={() => setAnalysisView("evaluation")}>Molecular evaluation</Button>
        <Button variant={analysisView === "response" ? "primary" : "secondary"} aria-pressed={analysisView === "response"} onClick={() => setAnalysisView("response")}>PK/PD simulation</Button>
      </div>
      {analysisView === "response" ? <ResponseWorkspace /> : <>
      <EvaluationPipeline jobs={jobs.data?.items || []} />

      <div className="analysis-grid">

        <Panel className="service-menu">

          <h2>

            {"Scientific services"}

          </h2>

          {capabilities.data?.items.filter(capability => !["arvr", "robotics", "public_sources", "generation", "reaction", "retrosynthesis", "ranking", "active_learning"].includes(capability.service)).map(capability => <button className={service === capability.service ? "active" : ""} key={capability.service} onClick={() => setService(capability.service)}>

            <FlaskConical size={15} />

            {capability.name}

            <span className={`status-dot ${capability.status === "CONNECTED" ? "mint" : "amber"}`} />

          </button>)}

        </Panel>

        <Panel>

          <div className="service-detail">

            <p className="eyebrow">

              {"Versioned service interface"}

            </p>

            <h2>

              {activeCapability?.name || serviceLabels[service]}

            </h2>

            <CapabilityNotice capability={activeCapability} />

            <ResearchSelectors />
            {(activeCapability?.properties.length || 0) > 1 && <SelectField label="Endpoint" value={endpoint || ""} onChange={setRequestedProperty}
              options={(activeCapability?.properties || []).map(property => ({ value: property, label: property }))} />}

            <Notice tone="lilac">

              {"Every job pins the current molecule version and project workflow. Unavailable models return a recorded unavailable result."}

            </Notice>

            <Button disabled={!moleculeId || action.busy || busy} onClick={() => void action.run(() => mutate<Job>("/jobs", {
              project_id: projectId, molecule_id: moleculeId, molecule_version: selection.molecule_version, target_id: targetId || null,
              pocket_id: service === "docking" ? selection.pocket_id || null : null, kind: service, parameters: endpoint ? { property: endpoint } : {}
            }), "Analysis job queued.")}>

              <Play size={16} />

              {"Queue "}

              {serviceLabels[service] || service}

            </Button>

          </div>

        </Panel>

      </div>

      <div style={{ marginTop: 25 }}>

        <Tabs active={tab} onChange={setTab} tabs={[{
          id: "jobs", label: "Asynchronous jobs", count: jobs.data?.total
        }, {
          id: "predictions", label: "Prediction evidence", count: predictions.data?.items.length
        }]} />

        {tab === "jobs" ? <Panel>

          <QueryBoundary loading={jobs.loading} error={jobs.error} retry={() => void jobs.refetch()}>

            <JobList jobs={jobs.data?.items || []} onInspect={setInspected} />

          </QueryBoundary>

        </Panel>
          : <QueryBoundary loading={predictions.loading} error={predictions.error} retry={() => void predictions.refetch()}>

            {predictions.data?.items.length ? <div className="prediction-grid">

              {predictions.data.items.map(prediction => <PredictionEvidence key={prediction.id} prediction={prediction} />)}

            </div>
              : <Panel>

                <EmptyState icon={<ShieldQuestion size={28} />} title="No computational predictions available" description="A connected engine, compatible molecular input and validated model are required for numeric scientific evidence." />

              </Panel>}

          </QueryBoundary>}

      </div>

    </>}
    </ProjectRequired>

    <JobInspector job={jobs.data?.items.find(job => job.id === inspected?.id) || inspected} onClose={() => setInspected(null)} />

  </div>;
}
