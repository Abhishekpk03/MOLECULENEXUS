"use client";

import { Database, Download, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useResource } from "@platform";
import { fileUrl, mutate, queryString } from "@/lib/api";
import type { Job, PageResult, Session, Target } from "@/lib/types";
import { JobList } from "../scientific/evidence";
import { useResearch } from "../research-context";
import { ProjectRequired } from "../scientific/evidence";
import { useAction } from "../ui/feedback";
import { Button, EmptyState, Notice, Panel, QueryBoundary, Status } from "../ui/primitives";

type DatasetRelease = {
  id: string;
  name: string;
  version: string;
  source_url: string;
  license: string;
  record_count: number | null;
  artifact: {
    raw_key: string;
    records_key: string;
    quality: { read_rows: number; retained_rows: number; duplicate_rows: number; incomplete_rows: number; structural_validation: string;
      endpoints: { property: string; unit: string; count: number }[]; evidence_counts: Record<string, number> };
    split: { method: string; counts: Record<string, number>; training_ready: boolean };
    processing: { target_id: string | null; parent_release_ids?: string[]; qc_observation_ids?: string[] };
  } | null;
};

export function DatasetsPage() {
  const { projectId, selection } = useResearch();
  const releases = useResource<PageResult<DatasetRelease>>(`/datasets${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const targets = useResource<PageResult<Target>>(`/targets${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const [selected, setSelected] = useState("");
  const session = useResource<Session>("/auth/me");
  const canManage = session.data?.permissions.includes("models");
  const training = useResource<PageResult<Job>>(`/jobs${queryString({ project_id: projectId, kind: "train_baselines" })}`, { enabled: Boolean(projectId), pollInterval: 3500 });
  const action = useAction();
  const release = releases.data?.items.find(item => item.id === selected) || releases.data?.items[0];
  const artifact = release?.artifact;
  const observations = useResource<{ items: { id: string; experiment: string; property: string; unit: string; replicate: number }[] }>(
    `/datasets/${release?.id}/eligible-observations`, { enabled: Boolean(artifact && canManage) });
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    values.set("project_id", projectId);
    await action.run(() => mutate<DatasetRelease>("/datasets/import", values), "Dataset release imported.", result => {
      setSelected(result.id);
      form.reset();
    });
  }
  return <div className="page">
    <div className="research-heading"><div><h1>Datasets</h1><p className="page-description">Inspect observation quality and holdout splits before training.</p></div></div>
    <ProjectRequired><div className="research-dataset-grid">
      <Panel title="Project releases">
        <div className="panel-body">
          <QueryBoundary loading={releases.loading} error={releases.error} retry={() => void releases.refetch()}>
            {release ? <>
              <label className="research-form"><span>Dataset release</span><select value={release.id} onChange={event => setSelected(event.target.value)}>
                {releases.data?.items.map(item => <option key={item.id} value={item.id}>{item.name} · {item.version}</option>)}
              </select></label>
              <div className="flex-row mt-4"><Status value={artifact ? "registered" : "manifest only"} /> <span>{release.record_count ?? "—"} records</span></div>
              <p className="muted mt-3">{release.license}</p>
              {artifact ? <>
                <div className="flex-row">
                  <a className="button button-secondary" href={fileUrl(artifact.raw_key, true)}><Download size={15} />Source CSV</a>
                  <a className="button button-secondary" href={fileUrl(artifact.records_key, true)}><Download size={15} />Standardized records</a>
                </div>
                <h3 className="mt-5">Quality checks</h3>
                <p>{artifact.quality.retained_rows} retained · {artifact.quality.duplicate_rows} duplicates · {artifact.quality.incomplete_rows} incomplete</p>
                <p className="muted">{artifact.quality.structural_validation}</p>
                <h3>{artifact.split.method === "scaffold" ? "Scaffold" : artifact.split.method === "temporal" ? "Temporal" : "Identity-disjoint"} partition</h3>
                <ul className="release-bars">
                  {Object.entries(artifact.split.counts).map(([label, count]) => <li key={label}><span>{label}</span>
                    <progress aria-label={`${label} split count`} value={count} max={artifact.quality.retained_rows}>{count}</progress>
                    <span>{count}</span></li>)}
                </ul>
                <Notice tone={artifact.split.training_ready ? "mint" : "amber"}>{artifact.split.training_ready ? "Partitions are ready for endpoint eligibility checks." : "This release has incomplete training prerequisites. Check the split and structural validation."}</Notice>
                <ul className="compact-status-list">{artifact.quality.endpoints.map(item => <li key={`${item.property}:${item.unit}`}><span>{item.property} · {item.unit}</span><span>{item.count}</span></li>)}</ul>
                {canManage && <div className="stack">
                  <details><summary>Derive a new release</summary>
                    <form className="research-form mt-3" key={release.id} onSubmit={event => {
                      event.preventDefault();
                      const fields = new FormData(event.currentTarget);
                      const observation = fields.get("observation"), observed = fields.get("observed_on"), merge = fields.get("merge");
                      if (observation && !observed) {
                        void action.run(() => Promise.reject(new Error("Enter the observation date for the selected result.")), "");
                        return;
                      }
                      void action.run(() => mutate<DatasetRelease>(`/datasets/${release.id}/releases`, {
                        version: fields.get("version"), license: fields.get("license"), merge_dataset_ids: merge ? [merge] : [],
                        observations: observation ? [{ result_id: observation, observed_on: observed }] : [],
                      }), "Derived release saved with parent references.", result => setSelected(result.id));
                    }}>
                      <div className="research-form-grid"><label>New version<input name="version" required maxLength={64} /></label>
                        <label>Reuse terms<input name="license" required defaultValue={release.license} /></label></div>
                      <label>Merge another release<select name="merge"><option value="">No additional release</option>
                        {releases.data?.items.filter(item => item.id !== release.id && item.artifact?.processing.target_id === artifact.processing.target_id).map(item =>
                          <option key={item.id} value={item.id}>{item.name} · {item.version}</option>)}</select></label>
                      <label>Append a QC-accepted observation<select name="observation"><option value="">No observation selected</option>
                        {observations.data?.items.map(item => <option key={item.id} value={item.id}>{item.experiment} · {item.property} ({item.unit}) · replicate {item.replicate}</option>)}</select></label>
                      <label>Observation date<input name="observed_on" type="date" /></label>
                      <Button disabled={action.busy} variant="secondary">Derive release</Button>
                    </form>
                  </details>
                  <details><summary>Train two local baselines</summary>
                    <form className="research-form mt-3" key={release.id} onSubmit={event => {
                      event.preventDefault();
                      const fields = new FormData(event.currentTarget);
                      const endpoint = artifact.quality.endpoints[Number(fields.get("endpoint"))];
                      if (!endpoint) return;
                      void action.run(() => mutate("/jobs", { project_id: projectId, kind: "train_baselines", target_id: artifact.processing.target_id,
                        parameters: { dataset_id: release.id, service: fields.get("service"), property: endpoint.property, unit: endpoint.unit } }), "Training queued.");
                    }}>
                      <p className="muted">Fit descriptor ridge regression and Morgan-neighbor regression. Training uses eligible measured observations with disjoint validation, calibration and test partitions.</p>
                      <label>Service<select name="service">{["activity", "binding", "selectivity", "admet", "toxicity", "solubility", "permeability", "stability"].map(value => <option key={value}>{value}</option>)}</select></label>
                      <label>Endpoint and unit<select name="endpoint">{artifact.quality.endpoints.map((item, index) => <option key={index} value={index}>{item.property} · {item.unit}</option>)}</select></label>
                      <Button disabled={action.busy || !artifact.split.training_ready}>Train baselines</Button>
                    </form>
                  </details>
                </div>}
              </> : <Notice tone="lilac">This release records a source reference. Import a CSV to inspect its underlying observations.</Notice>}
            </> : <EmptyState compact icon={<Database size={26} />} title="No dataset releases" description="Import an observation CSV to start a versioned release." />}
          </QueryBoundary>
        </div>
      </Panel>
      {canManage && <Panel title="Import an observation CSV">
        <div className="panel-body">
          <form className="research-form" onSubmit={upload}>
            <div className="research-form-grid"><label>Name<input name="name" required minLength={2} maxLength={200} /></label><label>Version<input name="version" required maxLength={64} /></label></div>
            <label>Source URL or record reference<input name="source_url" required minLength={5} /></label>
            <label>License or reuse terms<input name="license" required minLength={3} /></label>
            <label>Target context<select name="target_id" key={selection.target_id || ""} defaultValue={selection.target_id || ""}><option value="">Target-independent</option>
              {targets.data?.items.map(item => <option key={item.id} value={item.id}>{item.symbol}</option>)}</select></label>
            <label>Holdout strategy<select name="split_method"><option value="temporal">Temporal · observation dates</option><option value="scaffold">Scaffold · native RDKit</option><option value="identity">Identity-disjoint · internal baseline</option></select></label>
            <label>Observation file<input name="file" required type="file" accept=".csv,text/csv" /></label>
            <details><summary>CSV columns</summary><code>smiles,property,value,unit,source_identifier,observed_on,evidence_kind</code>
              <p className="muted">Use ISO observation dates for temporal splits. Declare the evidence type for every row.</p></details>
            <Button disabled={action.busy}><Upload size={16} />{action.busy ? "Validating observations…" : "Import dataset"}</Button>
          </form>
        </div>
      </Panel>}
    </div>
    {canManage && <Panel title="Training runs" className="mt-5"><JobList jobs={training.data?.items || []} emptyTitle="No baseline training runs" /></Panel>}
    </ProjectRequired>
  </div>;
}
