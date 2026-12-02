"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, BrainCircuit, Filter, FlaskConical, Play, ShieldCheck } from "lucide-react";
import { ScientificChart, useResource } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { number } from "@/lib/format";
import type { Candidate, Experiment, Job, PageResult, ScientificPoint, Target } from "@/lib/types";
import { useResearch } from "../research-context";
import { Button, DataPair, EmptyState, Notice, PageHeading, Panel, QueryBoundary, SelectField, Status, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { ApprovalDialog, JobInspector, JobList, MolecularPreview, PredictionEvidence, ProjectRequired } from "../scientific/evidence";

type PortfolioObjective = { property: string; unit: string; direction: "minimize" | "maximize" };

export function CandidatesPage() {
  const { projectId, selection, update, busy } = useResearch();
  const targetId = selection.target_id || "";
  const [status, setStatus] = useState(""), [category, setCategory] = useState(""), [selectedId, setSelectedId] = useState(""), [view, setView] = useState("rankings"), [reviewing, setReviewing] = useState(false), [minActivity, setMinActivity] = useState(""), [maxRisk, setMaxRisk] = useState(""), [lowUncertainty, setLowUncertainty] = useState(false), [inspected, setInspected] = useState<Job | null>(null);
  const [activityUnitInput, setActivityUnit] = useState(""), [safetyUnitInput, setSafetyUnit] = useState("");
  const [usePreset, setUsePreset] = useState(true);
  const [additional, setAdditional] = useState<PortfolioObjective[]>([]);
  const targets = useResource<PageResult<Target>>(`/targets${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const query = useResource<PageResult<Candidate> & {
    evidence: ScientificPoint[];
  }>(`/candidates${queryString({
    project_id: projectId, status, category
  })}`, { enabled: Boolean(projectId), pollInterval: 5000 });
  const jobs = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId), pollInterval: 3000 });
  const discoveredEndpoints = Array.from(new Map((query.data?.items || []).flatMap(candidate =>
    candidate.predictions.filter(p => p.value !== null).map(p => [`${p.property}::${p.unit}`, { property: p.property, unit: p.unit }])
  )).values());
  const activityUnit = activityUnitInput || discoveredEndpoints.find(item => item.property === "pIC50")?.unit || "";
  const safetyUnit = safetyUnitInput || discoveredEndpoints.find(item => item.property.toLowerCase() === "herg")?.unit || "";
  const proposed: PortfolioObjective[] = [
    ...(usePreset ? [{ property: "pIC50", unit: activityUnit, direction: "maximize" } as const,
      { property: "herg", unit: safetyUnit, direction: "minimize" } as const] : []),
    ...additional.map(item => ({ ...item, property: item.property.trim(), unit: item.unit.trim() })),
  ];
  const ready = proposed.length >= 2 && proposed.every(item => item.property && item.unit) &&
    new Set(proposed.map(item => item.property)).size === proposed.length && (!usePreset || Boolean(targetId));
  const objectives = Object.fromEntries(proposed.map(item => [item.property, item.direction]));
  const units = Object.fromEntries(proposed.map(item => [item.property, item.unit]));
  const [vertical, horizontal] = proposed;
  const candidates = (query.data?.items || []).filter(candidate => !lowUncertainty || candidate.predictions.some(prediction => prediction.property === "pIC50"
    && prediction.unit === activityUnit && prediction.target_id === targetId && prediction.ood_status === "in_domain"
    && prediction.validation_status === "computational_prediction" && prediction.uncertainty !== null && prediction.uncertainty <= .5 && prediction.calibration_status === "validated"));
  const selected = candidates.find(candidate => candidate.id === selectedId) || candidates[0];
  const rankingJob = jobs.data?.items.find(job => job.kind === "ranking" && job.status === "completed" && job.input.target_id === (targetId || null) &&
    JSON.stringify(job.input.parameters?.objectives) === JSON.stringify(objectives) &&
    JSON.stringify(job.input.parameters?.objective_units) === JSON.stringify(units));
  const rankedPoints = rankingJob?.output?.data?.points;
  const paretoPoints = Array.isArray(rankedPoints) ? rankedPoints as ScientificPoint[] : [];
  const action = useAction();
  useEffect(() => {
    if (window.location.search.includes("low-uncertainty"))
      setLowUncertainty(true);
  }, []);
  function rank() {
    const hard_filters: Record<string, {
      min?: number;
      max?: number;
    }> = {};
    if (usePreset && minActivity)
      hard_filters.pIC50 = { min: Number(minActivity) };
    if (usePreset && maxRisk)
      hard_filters.herg = { max: Number(maxRisk) };
    void action.run(() => mutate("/jobs", {
      kind: "ranking", project_id: projectId, target_id: targetId || null, parameters: {
        objectives, objective_units: units, hard_filters
      }
    }), "Evidence-based portfolio ranking queued.");
  }
  return <div className="page">

    <PageHeading eyebrow="Multi-objective scientific decisions" title="Candidate portfolio" description="Compare activity, safety evidence, diversity and uncertainty before a documented human decision." actions={<>

      <Link href="/molecules" className="button button-secondary">

        {"Nominate molecules"}

        <ArrowRight size={15} />

      </Link>

      <Button disabled={busy || action.busy || !projectId || !ready} onClick={rank}>

        <Play size={16} />

        {"Evaluate portfolio"}

      </Button>

    </>} />

    <ProjectRequired>

      <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

        <div className="portfolio-grid">

          <Panel className="filter-panel">

            <h2>

              <Filter size={15} style={{ marginRight: 7 }} />

              {"Portfolio filters"}

            </h2>

            <SelectField label="Review status" value={status} onChange={setStatus} options={[{ value: "", label: "All candidates" }, ...["review", "approved", "rejected"].map(value => ({ value, label: value }))]} />

            <SelectField label="Candidate purpose" value={category} onChange={setCategory} options={[{ value: "", label: "All purposes" }, ...["high_potential", "diverse", "informative", "negative_control"].map(value => ({ value, label: value.replaceAll("_", " ") }))]} />

            <SelectField label="Activity target" value={targetId} onChange={id => void update({ target_id: id || null })} options={[{ value: "", label: "Target-independent" }, ...(targets.data?.items || []).map(target => ({ value: target.id, label: target.symbol }))]} />
            <label className="checkbox-label"><input type="checkbox" checked={usePreset} onChange={event => setUsePreset(event.target.checked)} /><span>Include activity and hERG objectives</span></label>
            {usePreset && <>
            <label className="form-field"><span>Exact pIC50 prediction unit</span><input value={activityUnit} onChange={event => setActivityUnit(event.target.value)} placeholder="Match the stored prediction unit" /></label>
            <label className="form-field"><span>Exact hERG endpoint unit</span><input value={safetyUnit} onChange={event => setSafetyUnit(event.target.value)} placeholder="Match the stored prediction unit" /></label>

            <label className="form-field">

              <span>

                {"Hard filter · minimum pIC50"}

              </span>

              <input type="number" step="any" value={minActivity} onChange={event => setMinActivity(event.target.value)} placeholder="Unspecified" />

            </label>

            <label className="form-field">

              <span>

                {"Hard filter · maximum hERG endpoint"}

              </span>

              <input type="number" step="any" value={maxRisk} onChange={event => setMaxRisk(event.target.value)} placeholder="Unspecified" />

            </label>
            </>}

            <div className="research-form">
              {additional.map((item, index) => <fieldset className="research-selectors" key={index}>
                <label>Property<input value={item.property} maxLength={100} placeholder="e.g. molecular_weight" onChange={event =>
                  setAdditional(previous => previous.map((value, i) => i === index ? { ...value, property: event.target.value } : value))} /></label>
                <label>Exact unit<input value={item.unit} maxLength={64} onChange={event =>
                  setAdditional(previous => previous.map((value, i) => i === index ? { ...value, unit: event.target.value } : value))} /></label>
                <label>Direction<select value={item.direction} onChange={event =>
                  setAdditional(previous => previous.map((value, i) => i === index ? { ...value, direction: event.target.value as PortfolioObjective["direction"] } : value))}>
                  <option value="minimize">Minimize</option><option value="maximize">Maximize</option></select></label>
                <Button variant="ghost" onClick={() => setAdditional(previous => previous.filter((_, i) => i !== index))}>Remove objective</Button>
              </fieldset>)}
              {additional.length < 8 && <Button variant="secondary" onClick={() => setAdditional(previous => [...previous, { property: "", unit: "", direction: "minimize" }])}>Add objective</Button>}
              {discoveredEndpoints.length > 0 && <SelectField label="Quick-add discovered endpoint" value="" onChange={value => {
                if (!value) return;
                const [property, unit] = value.split("::");
                if (!proposed.some(item => item.property === property) && additional.length < 8)
                  setAdditional(previous => [...previous, { property, unit, direction: property === "logS" || property.startsWith("p") ? "maximize" : "minimize" }]);
              }} options={[{ value: "", label: "Select an available endpoint..." }, ...discoveredEndpoints.map(item => ({ value: `${item.property}::${item.unit}`, label: `${item.property} (${item.unit})` }))]} />}
            </div>

            <label className="checkbox-label">

              <input type="checkbox" checked={lowUncertainty} onChange={event => setLowUncertainty(event.target.checked)} />

              <span>

                {"Calibrated pIC50 uncertainty ≤ 0.5 in the selected unit"}

              </span>

            </label>

            <p className="filter-summary">

              {"Missing evidence fails a specified hard filter. Candidate approval records the reviewer’s decision and scientific rationale."}

            </p>

          </Panel>

          <div className="stack">

            <Panel>

              <div className="panel-body">

                <Tabs active={view} onChange={setView} tabs={[{
                  id: "rankings", label: "Candidate rankings", count: candidates.length
                }, { id: "pareto", label: "Pareto evidence" }, { id: "space", label: "Chemical space" }]} />

              </div>

              {view === "rankings" ? candidates.length ? <div className="data-table-wrap">

                <table className="data-table">

                  <thead>

                    <tr>

                      <th>

                        {"Molecule"}

                      </th>

                      <th>

                        {"Pareto layer"}

                      </th>

                      <th>

                        {"Purpose"}

                      </th>

                      <th>

                        {"Review"}

                      </th>

                      <th>

                        {"Evidence"}

                      </th>

                    </tr>

                  </thead>

                  <tbody>

                    {candidates.map(candidate => <tr key={candidate.id} className={selected?.id === candidate.id ? "selected" : ""}>

                      <td>

                        <button className="text-button" onClick={() => setSelectedId(candidate.id)}>

                          {candidate.molecule.name}

                          <small className="mono muted" style={{ display: "block", fontSize: 10 }}>

                            {candidate.molecule.registry_id}

                            {" · v"}

                            {candidate.version.version}

                          </small>

                        </button>

                      </td>

                      <td className="mono">

                        {candidate.rank || "Unranked"}

                      </td>

                      <td className="text-xs">

                        {candidate.category.replaceAll("_", " ")}

                      </td>

                      <td>

                        <Status value={candidate.status} small />

                      </td>

                      <td>

                        <Button variant="ghost" aria-label={`Inspect ${candidate.molecule.name}`} onClick={() => setSelectedId(candidate.id)}>

                          <ArrowRight size={15} />

                        </Button>

                      </td>

                    </tr>)}

                  </tbody>

                </table>

              </div>
                : <EmptyState icon={<FlaskConical size={26} />} title="No candidates match this portfolio" description="Nominate a molecule version from the registry or Design Studio. Low-uncertainty filters require calibrated numerical evidence." action={<Link className="button button-secondary" href="/molecules">

                  {"Open molecular registry"}

                </Link>} />
                : <ScientificChart points={view === "pareto" ? paretoPoints : query.data?.evidence || []} xKey={view === "pareto" ? horizontal?.property || "" : "molecular_weight"} yKey={view === "pareto" ? vertical?.property || "" : "logp"} xLabel={view === "pareto" ? `${horizontal?.property || "Second objective"} (${horizontal?.unit || "unit required"})` : "Molecular weight (g/mol)"} yLabel={view === "pareto" ? `${vertical?.property || "First objective"} (${vertical?.unit || "unit required"})` : "Calculated logP"} onSelect={setSelectedId} />}

            </Panel>

            <Notice tone="lilac">

              {"Pareto ranking uses complete objective evidence. Cost, selectivity, synthesizability, novelty and information gain stay unavailable until their supporting records are supplied."}

            </Notice>

            <Panel title="Portfolio evaluations">

              <JobList jobs={jobs.data?.items.filter(job => job.kind === "ranking") || []} onInspect={setInspected} />

            </Panel>

          </div>

          <Panel className="candidate-evidence">

            {selected ? <>

              <p className="eyebrow">

                {"Selected molecular version"}

              </p>

              <MolecularPreview molecule={{ ...selected.molecule, smiles: selected.version.smiles, current_version: selected.version.version, svg_key: selected.version.svg_key }} />

              <h2>

                {selected.molecule.name}

              </h2>

              <p className="mono">

                {selected.molecule.registry_id}

                {" · v"}

                {selected.version.version}

              </p>

              <Status value={selected.status} />

              <dl>

                <DataPair label="Scientific reason" value={selected.scientific_reason} />

                <DataPair label="Objective evidence" value={proposed.length ? proposed.map(obj => {
                  const measured = (selected.assays || []).find(a => a.property === obj.property && a.value !== null);
                  if (measured) return `${obj.property}: measured (${number(measured.value)})`;
                  const match = selected.predictions.find(p => p.property === obj.property && p.unit === obj.unit && p.value !== null);
                  if (!match) return `${obj.property}: missing`;
                  return `${obj.property}: predicted (${match.ood_status === "out_of_domain" ? "OOD" : "in-domain"})`;
                }).join(" · ") : `${(selected.assays || []).length} measured · ${selected.predictions.filter(p => p.value !== null).length} predicted`} />

                <DataPair label="Measured observations" value={String((selected.assays || []).length)} />

                <DataPair label="Candidate purpose" value={selected.category.replaceAll("_", " ")} />

                <DataPair label="Ranking target" value={String(selected.scores.target_id || "No target-scoped ranking")} mono />

                <DataPair label="Out-of-domain flags" value={String(selected.predictions.filter(p => p.ood_status === "out_of_domain").length)} />

              </dl>

              {selected.predictions.map(prediction => <PredictionEvidence key={prediction.id} prediction={prediction} compact />)}

              {selected.status === "review" && <Button style={{ width: "100%", marginTop: 15 }} onClick={() => setReviewing(true)}>

                <ShieldCheck size={16} />

                {"Human candidate review"}

              </Button>}

              <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginTop: 14 }}>
                <Link href={`/experiments?molecule=${selected.molecule.id}`} className="button button-secondary" style={{ flex: 1 }}>
                  <FlaskConical size={15} />
                  {"Propose experiment"}
                </Link>
                <Button variant="ghost" onClick={() => {
                  const blob = new Blob([JSON.stringify({ candidate: selected, objectives: proposed }, null, 2)], { type: "application/json" });
                  const url = URL.createObjectURL(blob);
                  const anchor = document.createElement("a");
                  anchor.href = url;
                  anchor.download = `${selected.molecule.registry_id || selected.molecule.id}-evidence.json`;
                  anchor.click();
                  URL.revokeObjectURL(url);
                }}>
                  {"Export evidence"}
                </Button>
              </div>

              <Link href={`/molecules/${selected.molecule.id}`} className="text-link" style={{ marginTop: 17 }}>

                {"Inspect molecular provenance"}

                <ArrowRight size={15} />

              </Link>

            </>
              : <EmptyState compact title="Candidate evidence drawer" description="Select a portfolio record to inspect its pinned structure and evidence." />}

          </Panel>

        </div>

        <div className="portfolio-summary">

          <span>

            <b>

              {candidates.length}

            </b>

            {" candidates"}

          </span>

          <span>

            <b>

              {candidates.filter(candidate => candidate.status === "review").length}

            </b>

            {" awaiting review"}

          </span>

          <span>

            <b>

              {candidates.filter(candidate => candidate.status === "approved").length}

            </b>

            {" approved"}

          </span>

          <span>

            <b>

              {candidates.filter(candidate => candidate.category === "negative_control").length}

            </b>

            {" negative controls"}

          </span>

          <Link href="/experiments" className="button button-secondary" style={{ marginLeft: "auto" }}>

            {"Propose validation"}

            <ArrowRight size={15} />

          </Link>

        </div>

      </QueryBoundary>

    </ProjectRequired>

    {selected && <ApprovalDialog open={reviewing} onClose={() => setReviewing(false)} resourceType="candidates" resourceId={selected.id} name={selected.molecule.name} />}

    <JobInspector job={jobs.data?.items.find(job => job.id === inspected?.id) || inspected} onClose={() => setInspected(null)} />

  </div>;
}
const strategies = [
  { value: "information_gain", label: "Gaussian information gain", hint: "Requires calibrated standard deviation and assay noise." },
  { value: "uncertainty", label: "Uncertainty sampling", hint: "Ranks comparable predictive uncertainty for one endpoint." },
  { value: "committee", label: "Query by committee", hint: "Ranks spread across two or more eligible model versions." },
  { value: "diversity", label: "Structural diversity", hint: "Selects diverse Morgan fingerprints from eligible predicted structures." },
  { value: "expected_improvement", label: "Expected improvement", hint: "Uses Gaussian uncertainty and a comparable QC-accepted reference experiment." },
  { value: "pareto_uncertainty", label: "Pareto-front uncertainty", hint: "Prioritises uncertainty among current non-dominated candidates." },
];

export function ActiveLearningPage() {
  const { projectId, selection, update, busy } = useResearch();
  const targetId = selection.target_id || "";
  const [strategy, setStrategy] = useState("information_gain");
  const [jobId, setJobId] = useState("");
  const [inspected, setInspected] = useState<Job | null>(null);
  const targets = useResource<PageResult<Target>>(`/targets${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const experiments = useResource<PageResult<Experiment>>(`/experiments${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) && strategy === "expected_improvement" });
  const queue = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId, kind: "active_learning" })}`, { enabled: Boolean(projectId), pollInterval: 2500 });
  const action = useAction();
  const job = queue.data?.items.find(item => item.id === jobId) || queue.data?.items[0];
  const recommendations = (job?.output?.data?.recommendations || []) as { molecule_id: string; name: string; property: string; score: number | null; unit: string; model_version: string; evidence_prediction_ids: string[] }[];
  return <div className="page">
    <PageHeading title="Active learning" description="Prioritise the next observation from reproducible, versioned evidence."
      actions={<Link href="/experiments" className="button button-secondary">Open experiments <ArrowRight size={15} /></Link>} />
    <ProjectRequired>
      <div className="research-find">
        <Panel title="Acquisition strategy">
          <div className="panel-body">
            <form className="research-form" onSubmit={event => {
              event.preventDefault();
              const fields = new FormData(event.currentTarget);
              const parameters = { strategy, property: fields.get("property"), measurement_unit: fields.get("unit"),
                ...(strategy === "information_gain" ? { measurement_noise_variance: Number(fields.get("noise")) } : {}),
                ...(strategy === "expected_improvement" ? { reference_experiment_id: fields.get("experiment"), direction: fields.get("direction") } : {}),
                ...(["uncertainty", "pareto_uncertainty"].includes(strategy) ? { uncertainty_kind: fields.get("uncertainty_kind") } : {}),
              };
              void action.run(() => mutate<Job>("/jobs", { project_id: projectId, kind: "active_learning", target_id: targetId || null, parameters }),
                "Acquisition queued.", result => setJobId(result.id));
            }}>
              <SelectField label="Strategy" value={strategy} onChange={setStrategy} options={strategies} />
              <p className="muted text-xs">{strategies.find(item => item.value === strategy)?.hint}</p>
              <SelectField label="Target context" value={targetId} onChange={id => void update({ target_id: id || null })}
                options={[{ value: "", label: "Target-independent endpoint" }, ...(targets.data?.items || []).map(item => ({ value: item.id, label: item.symbol }))]} />
              <div className="research-form-grid"><label>Endpoint<input name="property" defaultValue="pIC50" required /></label><label>Exact unit<input name="unit" required /></label></div>
              {strategy === "information_gain" && <label>Measurement-noise variance in squared units<input name="noise" type="number" step="any" min="0.00000000000001" required /></label>}
              {["uncertainty", "pareto_uncertainty"].includes(strategy) && <label>Uncertainty method<select name="uncertainty_kind"><option value="gaussian">Gaussian standard deviation</option><option value="conformal">Conformal interval half-width</option></select></label>}
              {strategy === "expected_improvement" && <>
                <label>Reference experiment<select name="experiment" required defaultValue=""><option value="">Choose a reference</option>
                  {experiments.data?.items.filter(item => (item.target_id || "") === targetId && item.results?.some(result => result.quality_status === "accepted" && result.validation_status === "experimental"))
                    .map(item => <option key={item.id} value={item.id}>{item.name} · {item.property} ({item.unit})</option>)}</select></label>
                <label>Objective direction<select name="direction"><option value="maximize">Maximize</option><option value="minimize">Minimize</option></select></label>
              </>}
              <Button disabled={busy || action.busy}><Play size={16} />Calculate recommendations</Button>
            </form>
          </div>
        </Panel>
        <Panel title="Recommendation evidence">
          <div className="panel-body">
            {job ? <>
              <SelectField label="Acquisition run" value={job.id} onChange={setJobId} options={(queue.data?.items || []).map(item => ({ value: item.id, label: `${item.created_at.slice(0, 16).replace("T", " ")} · ${item.status}` }))} />
              <p className="mt-3"><Status value={job.output?.status || job.status} /> {job.output?.message || job.error}</p>
              {!!recommendations.length && <table className="matrix-table"><thead><tr><th>Molecular evidence</th><th>Acquisition</th></tr></thead>
                <tbody>{recommendations.map(item => <tr key={item.molecule_id}><td><Link className="text-link" href={`/molecules/${item.molecule_id}`}>{item.name}</Link>
                  <small>{item.property} · {item.evidence_prediction_ids?.length || 1} prediction records</small></td>
                  <td>{item.score == null ? "Seed" : `${number(item.score)} ${item.unit}`}</td></tr>)}</tbody></table>}
              {job.output?.limitations?.map(text => <p key={text} className="muted text-xs mt-3">{text}</p>)}
              <Button variant="secondary" onClick={() => setInspected(job)}>Inspect reproducible inputs</Button>
            </> : <EmptyState compact icon={<BrainCircuit size={26} />} title="No acquisition run" description="Choose a strategy and endpoint to check the project’s current evidence." />}
          </div>
        </Panel>
      </div>
    </ProjectRequired>
    <JobInspector job={inspected} onClose={() => setInspected(null)} />
  </div>;
}
