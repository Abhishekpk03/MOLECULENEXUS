"use client";
import { useState } from "react";
import { ArrowRight, ClipboardCheck, FileUp, Microscope, Plus, RefreshCw } from "lucide-react";
import { ScientificChart, useResource, useWorkspace } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { date, humanize, money, number } from "@/lib/format";
import type { Candidate, Experiment, ExperimentResult, Feedback, Molecule, PageResult, Prediction, Session, Target } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, PageHeading, Panel, QueryBoundary, RecordForm, SelectField, Status, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { useResearch } from "../research-context";
import { ApprovalDialog, PredictionEvidence, ProjectRequired } from "../scientific/evidence";
export function ExperimentsPage() {
  const { projectId, selection } = useResearch();
  const [status, setStatus] = useState(""), [creating, setCreating] = useState(false), [selectedId, setSelectedId] = useState(""), [reviewing, setReviewing] = useState(false), [resultOpen, setResultOpen] = useState(false), [starting, setStarting] = useState(false);
  const query = useResource<PageResult<Experiment>>(`/experiments${queryString({ project_id: projectId, status })}`, { enabled: Boolean(projectId), pollInterval: 5000 });
  const all = useResource<PageResult<Experiment>>(`/experiments${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 5000 });
  const molecules = useResource<PageResult<Molecule>>(`/molecules${queryString({ project_id: projectId, limit: 100 })}`, { enabled: Boolean(projectId) });
  const candidates = useResource<PageResult<Candidate>>(`/candidates${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const targets = useResource<PageResult<Target>>(`/targets${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const predictions = useResource<PageResult<Prediction>>(`/predictions${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) && creating });
  const [proposalPredictionId, setProposalPredictionId] = useState("");
  const proposalPrediction = predictions.data?.items.find(item => item.id === proposalPredictionId);
  const session = useResource<Session>("/auth/me");
  const canApprove = session.data?.permissions.includes("approve"), canResults = session.data?.permissions.includes("results"), canQC = session.data?.permissions.includes("qc");
  const action = useAction();
  const [qcResult, setQCResult] = useState<ExperimentResult | null>(null);
  const [qcDecision, setQCDecision] = useState("accepted");
  const [csvOpen, setCSVOpen] = useState(false);
  const selected = all.data?.items.find(experiment => experiment.id === selectedId);
  const statusValues = ["proposed", "approved", "running", "completed", "rejected"];
  const counts = Object.fromEntries(statusValues.map(value => [value, all.data?.items.filter(experiment => experiment.status === value).length || 0]));
  return <div className="page">

    <PageHeading eyebrow="Validation & human approval" title="Experiment queue" description="Record the scientific reason, protocol and review decision before collecting validation evidence." actions={<Button disabled={!projectId || !session.data?.permissions.includes("propose")} onClick={() => setCreating(true)}>

      <Plus size={16} />

      {"Propose experiment"}

    </Button>} />

    <ProjectRequired>

      <div className="experiment-summary">

        {statusValues.map(value => <button key={value} onClick={() => setStatus(previous => previous === value ? "" : value)} aria-pressed={status === value} style={status === value ? { borderColor: "var(--ultraviolet)" } : undefined}>

          <strong>

            {counts[value]}

          </strong>

          <span>

            {value}

          </span>

        </button>)}

      </div>

      <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

        <Panel title={status ? `${humanize(status)} experiments` : "All experimental records"} action={status ? <Button variant="ghost" onClick={() => setStatus("")}>

          {"Clear filter"}

        </Button>
          : undefined}>

          {query.data?.items.length ? <div className="data-table-wrap">

            <table className="data-table">

              <thead>

                <tr>

                  <th>

                    {"Experiment / hypothesis"}

                  </th>

                  <th>

                    {"Molecular input"}

                  </th>

                  <th>

                    {"Property"}

                  </th>

                  <th>

                    {"Cost / duration"}

                  </th>

                  <th>

                    {"State"}

                  </th>

                  <th>

                    {"Results"}

                  </th>

                  <th>

                    {"Review"}

                  </th>

                </tr>

              </thead>

              <tbody>

                {query.data.items.map(experiment => <tr key={experiment.id}>

                  <td>

                    <button className="text-button" onClick={() => setSelectedId(experiment.id)}>

                      {experiment.name}

                      <small className="mono muted" style={{ display: "block", marginTop: 5 }}>

                        {experiment.experiment_id}

                      </small>

                    </button>

                  </td>

                  <td>

                    {experiment.molecule.name}

                    <small className="muted mono" style={{ display: "block", fontSize: 10 }}>

                      {experiment.molecule.registry_id}

                    </small>

                  </td>

                  <td className="mono">

                    {experiment.property}

                  </td>

                  <td className="text-xs">

                    {money(experiment.cost_usd)}

                    <small className="muted" style={{ display: "block" }}>

                      {experiment.duration_hours == null ? "Duration unestimated" : `${number(experiment.duration_hours)} h`}

                    </small>

                  </td>

                  <td>

                    <Status value={experiment.status} small />

                  </td>

                  <td className="mono">

                    {experiment.results.length}

                  </td>

                  <td>

                    <Button variant="ghost" aria-label={`Inspect ${experiment.name}`} onClick={() => setSelectedId(experiment.id)}>

                      <ArrowRight size={16} />

                    </Button>

                  </td>

                </tr>)}

              </tbody>

            </table>

          </div>
            : <EmptyState icon={<Microscope size={31} />} title="No experiments in this queue" description="Propose a source-linked validation protocol for a molecular version. Human approval is required before recording execution and results." action={<Button disabled={!session.data?.permissions.includes("propose")} onClick={() => setCreating(true)}>

              {"Propose validation"}

            </Button>} />}

        </Panel>

      </QueryBoundary>

      <div style={{ marginTop: 22 }}>

        <Notice tone="lilac">

          {"This application tracks researcher-approved validation. Laboratory execution and instrument integrations are recorded according to their actual connection status."}

        </Notice>

      </div>

    </ProjectRequired>

    <Modal open={creating} title="Propose a validation experiment" onClose={() => setCreating(false)} wide>

      <SelectField label="Pinned prediction (optional)" value={proposalPredictionId} onChange={setProposalPredictionId} options={[{ value: "", label: "Independent experiment without a prediction" },
        ...(predictions.data?.items || []).filter(item => item.status === "completed" && item.value !== null).map(item => ({ value: item.id,
          label: `${molecules.data?.items.find(molecule => molecule.id === item.molecule_id)?.name || item.molecule_id.slice(0, 8)} · ${item.property} (${item.unit}) · version ${item.molecule_version_id.slice(0, 8)}` }))]} />
      {proposalPrediction && <PredictionEvidence prediction={proposalPrediction} compact />}
      <Notice tone="lilac">A selected prediction pins its molecular version. Target, property and units must match; they are prefilled for review.</Notice>

      <RecordForm key={proposalPredictionId || "independent"} initial={proposalPrediction ? { molecule_id: proposalPrediction.molecule_id, target_id: proposalPrediction.target_id || "", property: proposalPrediction.property, unit: proposalPrediction.unit } : { molecule_id: selection.molecule_id || "", target_id: selection.target_id || "" }} fields={[{
        name: "name", label: "Experiment name", required: true
      }, {
        name: "molecule_id", label: "Molecular input", type: "select", required: true, options: [{ value: "", label: "Select a molecule" }, ...(molecules.data?.items || []).map(molecule => ({ value: molecule.id, label: `${molecule.registry_id} · ${molecule.name}` }))]
      }, {
        name: "candidate_id", label: "Portfolio record (optional)", type: "select", options: [{ value: "", label: "Independent proposal" }, ...(candidates.data?.items || []).map(candidate => ({ value: candidate.id, label: `${candidate.molecule.name} · v${candidate.version.version} · ${candidate.status}` }))]
      }, {
        name: "target_id", label: "Biological target (optional)", type: "select", options: [{ value: "", label: "Target-independent endpoint" }, ...(targets.data?.items || []).map(target => ({ value: target.id, label: target.symbol }))]
      }, {
        name: "property", label: "Measured property / assay endpoint", required: true, placeholder: "pIC50, logS or a named experimental endpoint"
      }, {
        name: "unit", label: "Observation unit", required: true, placeholder: "Use the exact assay unit"
      }, {
        name: "scientific_reason", label: "Scientific reason and hypothesis", type: "textarea", required: true
      }, {
        name: "protocol", label: "Protocol and quality-control requirements", type: "textarea", required: true
      }, {
        name: "risk", label: "Experimental risk and review considerations", type: "textarea", required: true
      }, {
        name: "cost_usd", label: "Expected cost (USD, optional)", type: "number", min: 0
      }, {
        name: "duration_hours", label: "Expected duration (hours, optional)", type: "number", min: 0
      }]} submitLabel="Submit for human review" busy={action.busy} onSubmit={values => void action.run(() => mutate<Experiment>("/experiments", {
        ...values, project_id: projectId, target_id: values.target_id || null, prediction_id: proposalPrediction?.id || null,
        molecule_version: !proposalPrediction && !values.candidate_id && values.molecule_id === selection.molecule_id ? selection.molecule_version : null,
        candidate_id: values.candidate_id || null, cost_usd: values.cost_usd ? Number(values.cost_usd) : null, duration_hours: values.duration_hours ? Number(values.duration_hours) : null
      }), "Experiment proposed with a version-pinned protocol.", experiment => { setCreating(false); setSelectedId(experiment.id); })} />

    </Modal>

    <Modal open={Boolean(selected) && !reviewing && !resultOpen && !starting && !qcResult && !csvOpen} title={selected ? `${selected.experiment_id} · validation evidence` : "Experiment evidence"} onClose={() => setSelectedId("")} wide>

      {selected && <div className="experiment-detail">

        <div className="flex-row">

          <h2 style={{ margin: 0, flex: 1 }}>

            {selected.name}

          </h2>

          <Status value={selected.status} />

        </div>

        <dl className="three-column">

          <DataPair label="Molecular input" value={`${selected.molecule.name} · ${selected.molecule.registry_id}`} />

          <DataPair label="Measured property" value={`${selected.property} (${selected.unit})`} mono />

          <DataPair label="Expected information gain" value={number(selected.expected_information_gain)} mono />

          <DataPair label="Expected cost" value={money(selected.cost_usd)} />

          <DataPair label="Duration" value={selected.duration_hours == null ? "Unestimated" : `${number(selected.duration_hours)} h`} />

          <DataPair label="Scientific reason" value={selected.scientific_reason} />

        </dl>

        <h3>

          {"Protocol"}

        </h3>

        <p className="protocol-text">

          {selected.protocol}

        </p>

        <Notice>

          {selected.risk}

        </Notice>

        {selected.prediction && <div style={{ marginTop: 20 }}>

          <PredictionEvidence prediction={selected.prediction} />

        </div>}

        <div className="flex-row" style={{ margin: "22px 0" }}>

          {selected.status === "proposed" && <Button disabled={!canApprove} onClick={() => setReviewing(true)} title={!canApprove ? "Reviewer permission required" : undefined}>

            <ClipboardCheck size={16} />

            {"Review protocol"}

          </Button>}

          {selected.status === "approved" && <Button variant="secondary" disabled={!canResults} onClick={() => setStarting(true)}>

            {"Record experiment start"}

          </Button>}

          {["approved", "running", "completed"].includes(selected.status) && <Button variant="secondary" disabled={!canResults} onClick={() => setResultOpen(true)}>

            <FileUp size={16} />

            {"Upload observation"}

          </Button>}

          {["approved", "running", "completed"].includes(selected.status) && <Button variant="secondary" disabled={!canResults} onClick={() => setCSVOpen(true)}>

            <FileUp size={16} />

            {"Import result CSV"}

          </Button>}

        </div>

        <h3>

          {"Result quality control"}

        </h3>

        {selected.results.length ? <div className="data-table-wrap">

          <table className="data-table">

            <thead>

              <tr>

                <th>

                  {"Replicate"}

                </th>

                <th>

                  {"Observation"}

                </th>

                <th>

                  {"Evidence kind"}

                </th>

                <th>

                  {"Quality control"}

                </th>

                <th>

                  {"Review"}

                </th>

              </tr>

            </thead>

            <tbody>

              {selected.results.map(result => <tr key={result.id}>

                <td>

                  {result.replicate}

                </td>

                <td className="mono">

                  {number(result.value)}

                  {"  "}

                  {result.unit}

                </td>

                <td>

                  {result.validation_status}

                </td>

                <td>

                  <Status value={result.quality_status} small />

                </td>

                <td>

                  {result.quality_status === "pending_review" && <div className="table-actions">

                    <Button variant="secondary" disabled={!canQC || action.busy} onClick={() => { setQCResult(result); setQCDecision("accepted"); }}>

                      {"Accept QC"}

                    </Button>

                    <Button variant="danger" disabled={!canQC || action.busy} onClick={() => { setQCResult(result); setQCDecision("rejected"); }}>

                      {"Reject"}

                    </Button>

                  </div>}

                </td>

              </tr>)}

            </tbody>

          </table>

        </div>
          : <EmptyState compact title="No observations uploaded" description="Approved results remain pending quality control before feedback comparison." />}

        <h3 style={{ marginTop: 23 }}>

          {"Approval history"}

        </h3>

        {selected.approvals.map(approval => <div key={approval.id} className="notice notice-lilac" style={{ marginTop: 10 }}>

          <div>

            <strong>

              {approval.decision}

            </strong>

            <p style={{ margin: "5px 0" }}>

              {approval.reason}

            </p>

            <small className="mono">

              {date(approval.created_at)}

              {" · "}

              {approval.signature.slice(0, 16)}

            </small>

          </div>

        </div>)}

      </div>}

    </Modal>

    {selected && <>

      <ApprovalDialog open={reviewing} onClose={() => setReviewing(false)} resourceType="experiments" resourceId={selected.id} name={selected.name} />

      <Modal open={resultOpen} title="Upload an observed result" onClose={() => setResultOpen(false)}>

        <Notice>

          {"Provide an observed value and source record. The result awaits independent quality control before entering feedback."}

        </Notice>

        <div style={{ marginTop: 18 }}>

          <RecordForm fields={[{
            name: "value", label: `${selected.property} observed value`, type: "number", required: true
          }, {
            name: "unit", label: "Protocol unit", required: true, defaultValue: selected.unit
          }, {
            name: "replicate", label: "Replicate number", type: "number", required: true, min: 1, defaultValue: "1"
          }, {
            name: "source_identifier", label: "Assay / instrument record identifier", required: true
          }, {
            name: "evidence_kind", label: "Observation origin", type: "select", options: [{ value: "experimental", label: "Experimental observation" }, { value: "computational_validation", label: "Computational validation" }, { value: "development_fixture", label: "Development fixture · excluded from learning" }]
          }, {
            name: "notes", label: "Conditions and quality-control notes", type: "textarea"
          }]} submitLabel="Upload for quality control" busy={action.busy} onSubmit={values => void action.run(() => mutate(`/experiments/${selected.id}/results`, {
            ...values, value: Number(values.value), replicate: Number(values.replicate)
          }), "Observation uploaded for quality control.", () => setResultOpen(false))} />

        </div>

      </Modal>

      <Modal open={starting} title="Record approved experiment execution" onClose={() => setStarting(false)}>

        <RecordForm fields={[{
          name: "reason", label: "Execution note and responsible operator", required: true, type: "textarea"
        }]} submitLabel="Confirm experiment started" busy={action.busy} onSubmit={values => void action.run(() => mutate(`/experiments/${selected.id}/status`, {
          status: "running", reason: values.reason, confirmed: true
        }, "PATCH"), "Experiment execution state recorded.", () => setStarting(false))} />

      </Modal>

      <Modal open={Boolean(qcResult)} title="Review result quality control" onClose={() => setQCResult(null)}>

        <Notice>

          {"Review the source, replicate, units and measurement quality before accepting this observation into feedback."}

        </Notice>

        <div style={{ marginTop: 18 }}>

          <RecordForm fields={[{
            name: "reason", label: "Quality-control rationale", type: "textarea", required: true
          }]} submitLabel={qcDecision === "accepted" ? "Confirm QC acceptance" : "Confirm QC rejection"} busy={action.busy} onSubmit={values => void action.run(() => mutate(`/results/${qcResult?.id}/qc`, { quality_status: qcDecision, reason: values.reason }), "Result quality-control decision recorded.", () => setQCResult(null))} />

        </div>

      </Modal>

      <Modal open={csvOpen} title="Import instrument or assay results" onClose={() => setCSVOpen(false)}>

        <form className="record-form" onSubmit={event => { event.preventDefault(); const data = new FormData(event.currentTarget); void action.run(() => mutate(`/experiments/${selected.id}/results/upload`, data), "Result file imported for quality control.", () => setCSVOpen(false)); }}>

          <Notice>

            {"CSV columns must include value, unit and replicate. Notes are optional. Units must match the approved protocol."}

          </Notice>

          <label className="form-field">

            <span>

              {"Result CSV"}

            </span>

            <input type="file" name="file" accept=".csv" required />

          </label>

          <label className="form-field">

            <span>

              {"Source or instrument identifier"}

            </span>

            <input name="source_identifier" required />

          </label>

          <label className="form-field">

            <span>

              {"Observation origin"}

            </span>

            <select name="evidence_kind">

              <option value="experimental">

                {"Experimental observation"}

              </option>

              <option value="computational_validation">

                {"Computational validation"}

              </option>

              <option value="development_fixture">

                {"Development fixture · excluded from learning"}

              </option>

            </select>

          </label>

          <Button disabled={action.busy}>

            {"Import result file"}

            <FileUp size={16} />

          </Button>

        </form>

      </Modal>

    </>}

  </div>;
}
export function FeedbackPage() {
  const { projectId } = useWorkspace();
  const query = useResource<PageResult<Feedback> & {
    workflow: string[];
  }>(`/feedback${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 5000 });
  const [tab, setTab] = useState("observations"), [review, setReview] = useState<Feedback | null>(null);
  const [comparisonGroup, setComparisonGroup] = useState("");
  const action = useAction();
  const comparable = (query.data?.items || []).filter(event => event.error !== null && event.validation_status !== "development_fixture"
    && event.result.quality_status === "accepted" && event.prediction?.value != null
    && event.prediction.property === event.experiment.property && event.prediction.unit === event.unit
    && event.prediction.target_id === event.experiment.target_id && event.prediction.molecule_version_id === event.experiment.molecule_version_id);
  const groupKey = (event: Feedback) => JSON.stringify([event.experiment.property, event.unit, event.experiment.target_id]);
  const groups = [...new Map(comparable.map(event => [groupKey(event), event])).entries()];
  const selectedGroup = groups.find(([key]) => key === comparisonGroup) || groups[0];
  const points = comparable.filter(event => groupKey(event) === selectedGroup?.[0]).map(event => ({
    id: event.id, name: event.experiment.name, predicted: event.prediction?.value, observed: event.result.value
  }));
  return <div className="page">

    <PageHeading eyebrow="Evidence-driven improvement" title="Feedback loop" description="Compare quality-controlled observations with their pinned predictions and review the next model or assay action." actions={<Button variant="secondary" onClick={() => void query.refetch()}>

      <RefreshCw size={16} />

      {"Refresh observations"}

    </Button>} />

    <ProjectRequired>

      <Panel className="feedback-flow" tabIndex={0} aria-label="Scientific learning workflow">

        {(query.data?.workflow || ["Prediction", "Experiment", "Result", "Error", "Recalibration review", "Router update review", "Next experiment"]).map((step, index, list) => <span key={step} className="flex-row">

          <div className="route-step">

            <strong>

              {step}

            </strong>

          </div>

          {index < list.length - 1 && <ArrowRight size={17} />}

        </span>)}

      </Panel>

      <Tabs active={tab} onChange={setTab} tabs={[{
        id: "observations", label: "Observed feedback", count: query.data?.total
      }, { id: "comparison", label: "Prediction vs observation" }]} />

      <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

        {tab === "comparison" ? <Panel title="Compatible, QC-accepted comparisons">

          {selectedGroup ? <>
            <div className="panel-body">
              <SelectField label="Compatible endpoint / target group" value={selectedGroup[0]} onChange={setComparisonGroup} options={groups.map(([value, event]) => ({
                value, label: `${event.experiment.property} (${event.unit}) · ${event.experiment.target_id ? `target ${event.experiment.target_id.slice(0, 8)}` : "target independent"} · ${comparable.filter(item => groupKey(item) === value).length} observations`
              }))} />
            </div>
            <ScientificChart points={points} xKey="predicted" yKey="observed" xLabel={`Predicted ${selectedGroup[1].experiment.property} (${selectedGroup[1].unit})`} yLabel={`Observed ${selectedGroup[1].experiment.property} (${selectedGroup[1].unit})`} />
          </> : <EmptyState title="No compatible scientific comparisons" description="A QC-accepted observation and matching version, endpoint, target and prediction unit are required." />}

          <div className="panel-body">

            <Notice tone="lilac">

              {"Comparison requires the same molecular version, target, assay property and units. Development fixtures are excluded."}

            </Notice>

          </div>

        </Panel>
          : <Panel title="Scientific feedback records">

            {query.data?.items.length ? <div className="data-table-wrap">

              <table className="data-table">

                <thead>

                  <tr>

                    <th>

                      {"Experiment"}

                    </th>

                    <th>

                      {"Predicted"}

                    </th>

                    <th>

                      {"Observed"}

                    </th>

                    <th>

                      {"Error · observed − predicted"}

                    </th>

                    <th>

                      {"Review state"}

                    </th>

                    <th>

                      {"Action"}

                    </th>

                  </tr>

                </thead>

                <tbody>

                  {query.data.items.map(event => <tr key={event.id}>

                    <td>

                      <div className="table-primary">

                        <strong>

                          {event.experiment.name}

                        </strong>

                        <small className="mono">

                          {event.experiment.experiment_id}

                        </small>

                        <small>{event.experiment.property} · {event.unit} · {event.experiment.target_id ? `target ${event.experiment.target_id.slice(0, 8)}` : "target independent"}</small>

                      </div>

                    </td>

                    <td className="mono">

                      {number(event.prediction?.value)}
                      {event.prediction ? ` ${event.prediction.unit}` : ""}

                    </td>

                    <td className="mono">

                      {number(event.result.value)}

                      {"  "}

                      {event.unit}

                    </td>

                    <td className="mono">

                      {number(event.error)}

                    </td>

                    <td>

                      <Status value={event.status} small />

                    </td>

                    <td>

                      <Button variant="secondary" onClick={() => setReview(event)}>

                        {"Review feedback"}

                      </Button>

                    </td>

                  </tr>)}

                </tbody>

              </table>

            </div>
              : <EmptyState icon={<RefreshCw size={28} />} title="The feedback loop awaits an observation" description="Upload a result to an approved experiment and accept its quality control. Compatible predictions are then compared without changing deployed models automatically." />}

          </Panel>}

      </QueryBoundary>

      <div style={{ marginTop: 23 }}>

        <Notice>

          {"Recalibration and router changes are reviewable, versioned operations. A new deployment requires supporting holdout evidence and scientific validation."}

        </Notice>

      </div>

    </ProjectRequired>

    <Modal open={Boolean(review)} title="Review scientific feedback" onClose={() => setReview(null)}>

      {review && <>

        <dl className="evidence-grid">

          <DataPair label="Comparison state" value={review.status} />

          <DataPair label="Current recommendation" value={review.action} />

          <DataPair label="Observation origin" value={review.validation_status} />

          <DataPair label="Error" value={`${number(review.error)} ${review.unit}`} mono />

        </dl>

        <RecordForm fields={[{
          name: "action", label: "Next scientific action", type: "select", options: [{ value: "accept_observation", label: "Accept observation into the reviewed evidence set" }, { value: "investigate_assay", label: "Investigate assay or source quality" }, { value: "request_recalibration", label: "Request a model recalibration review" }]
        }, {
          name: "reason", label: "Scientific rationale", type: "textarea", required: true
        }]} submitLabel="Record feedback decision" busy={action.busy} onSubmit={values => void action.run(() => mutate(`/feedback/${review.id}/review`, values), "Feedback review recorded with provenance.", () => setReview(null))} />

      </>}

    </Modal>

  </div>;
}
