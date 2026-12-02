"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowDownToLine, ArrowRight, Dna, FileUp, Layers3, Plus, Target as TargetIcon } from "lucide-react";
import { useResource, useWorkspace } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { number } from "@/lib/format";
import type { PageResult, StructureResponse, Target } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, PageHeading, Panel, QueryBoundary, RecordForm, SearchField, SelectField, Status, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { ProvenancePanel } from "../scientific/evidence";
import { MolecularViewer } from "../scientific/viewer";
import { useResearch } from "../research-context";
import { PocketWorkspace } from "../scientific/research-tools";
export function TargetsPage() {
  const { projectId } = useWorkspace();
  const [search, setSearch] = useState(""), [open, setOpen] = useState(false);
  const query = useResource<PageResult<Target>>(`/targets${queryString({ q: search, project_id: projectId })}`);
  const action = useAction();
  return <div className="page">

    <PageHeading eyebrow="Biological context" title="Target registry" description="Connect protein structures, biological evidence and target-specific model applicability." actions={<>

      <Button variant="secondary" disabled={!projectId || action.busy} onClick={() => void action.run(() => mutate("/jobs", {
        kind: "public_import", project_id: projectId, parameters: {}
      }), "Public-source import queued. Retrieval status will be recorded.")}>

        <ArrowDownToLine size={16} />

        {"Import benchmark"}

      </Button>

      <Button disabled={!projectId} onClick={() => setOpen(true)}>

        <Plus size={16} />

        {"Register target"}

      </Button>

    </>} />

    <div className="toolbar">

      <SearchField value={search} onChange={setSearch} placeholder="Search target, gene symbol or protein family…" />

      <span className="muted">

        {query.data?.total || 0}

        {" biological targets"}

      </span>

    </div>

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {query.data?.items.length ? <div className="stack">

        {query.data.items.map(target => <Panel className="target-registry-card" key={target.id}>

          <div className="panel-body">

            <div className="flex-row">

              <div className="project-icon">

                <TargetIcon size={25} />

              </div>

              <div style={{ flex: 1 }}>

                <p className="eyebrow">

                  {target.family}

                </p>

                <h2 style={{ margin: 0, fontSize: 24 }}>

                  {target.symbol}

                  <span className="muted" style={{
                    fontSize: 13, fontWeight: 400, marginLeft: 16
                  }}>

                    {target.name}

                  </span>

                </h2>

              </div>

              <Status value={target.validation_status} />

              <Link className="button button-secondary" href={`/targets/${target.id}`}>

                {"Inspect target"}

                <ArrowRight size={16} />

              </Link>

            </div>

            <p className="muted" style={{ marginTop: 18, fontSize: 12 }}>

              {target.description}

            </p>

            <dl className="three-column">

              <DataPair label="Organism" value={target.organism} />

              <DataPair label="UniProt accession" value={target.uniprot_id || "Unavailable"} mono />

              <DataPair label="Structure records" value={`${target.proteins.length} · ${target.proteins.filter(protein => protein.object_key).length} coordinate files available`} />

              <DataPair label="Target version" value={target.version} mono />

              <DataPair label="Confidence evidence" value={target.confidence} />

              <DataPair label="Mutations" value={target.mutations.length ? target.mutations.join(", ") : "No mutations registered"} />

            </dl>

          </div>

        </Panel>)}

      </div>
        : <EmptyState icon={<Dna size={30} />} title="Define a biological target" description="Register a target, its biological evidence and an experimental structure for molecular design." action={<Button disabled={!projectId} onClick={() => setOpen(true)}>

          {"Register target"}

        </Button>} />}

    </QueryBoundary>

    <Modal open={open} title="Register a biological target" onClose={() => setOpen(false)}>

      <RecordForm fields={[{
        name: "name", label: "Target name", required: true
      }, {
        name: "symbol", label: "Gene symbol", required: true
      }, { name: "family", label: "Target family" }, { name: "uniprot_id", label: "UniProt accession" }, {
        name: "description", label: "Biological evidence and rationale", type: "textarea"
      }, {
        name: "source_url", label: "Public source or reference", required: true, defaultValue: "user-entered"
      }]} busy={action.busy} submitLabel="Register target" onSubmit={values => void action.run(() => mutate("/targets", {
        ...values, project_id: projectId, uniprot_id: values.uniprot_id || null
      }), "Target registered with source provenance.", () => setOpen(false))} />

    </Modal>

  </div>;
}
export function TargetDetailPage({ targetId }: {
  targetId: string;
}) {
  const { projectId, selection, update, busy } = useResearch();
  const query = useResource<Target>(`/targets/${targetId}`);
  const [pocketView, setPocketView] = useState(false);
  useEffect(() => { setPocketView(new URLSearchParams(window.location.search).get("view") === "pocket"); }, []);
  const [proteinId, setProteinId] = useState(""), [tab, setTab] = useState("evidence"), [uploadOpen, setUploadOpen] = useState(false);
  const protein = query.data?.proteins.find(item => item.id === proteinId) || query.data?.proteins[0];
  const structure = useResource<StructureResponse>(`/proteins/${protein?.id}/structure`, { enabled: Boolean(protein) });
  const action = useAction();
  async function upload(event: React.FormEvent<HTMLFormElement>) { event.preventDefault(); const body = new FormData(event.currentTarget); await action.run(() => mutate(`/targets/${targetId}/structures`, body), "Protein coordinates imported with provenance.", () => setUploadOpen(false)); }
  const target = query.data;
  return <div className="page">

    <PageHeading eyebrow="Protein & target evidence" title={target ? `${target.symbol} · target workspace` : "Target evidence"} description={target?.name || "Inspect structures and binding-pocket evidence."} actions={<>
      <Button variant="secondary" disabled={busy || !target || target.project_id !== projectId} aria-pressed={selection.target_id === target?.id}
        onClick={() => void update({ target_id: targetId, stage: "molecule" })}>{selection.target_id === target?.id && target ? "Active target" : "Use target in project"}</Button>
      <Button disabled={!target} onClick={() => setUploadOpen(true)}>

      <FileUp size={16} />

      {"Upload structure"}

    </Button></>} />

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {target && <>
        <PocketWorkspace target={target} protein={protein} structure={structure.data} />

        <div className="two-column" style={{ gridTemplateColumns: "minmax(0,1.65fr) minmax(270px,1fr)", marginBottom: 22 }}>

          <Panel title="Experimental structure" action={<Status value={protein?.status} small />}>

            <div className="panel-body">

              <SelectField label="Protein structure" value={protein?.id || ""} onChange={setProteinId} options={target.proteins.map(item => ({ value: item.id, label: `${item.name} · ${item.pdb_id || "Uploaded"}` }))} />

            </div>

            <div className="panel-body">
              <Button variant="secondary" onClick={() => setPocketView(value => !value)} aria-pressed={pocketView}>
                {pocketView ? "Whole protein" : "Co-crystal pocket"}
              </Button>
            </div>
            <MolecularViewer protein={structure.data} mode={pocketView ? "pocket" : "protein"} height={420} />

          </Panel>

          <Panel title="Biological context">

            <div className="panel-body">

              <h2 style={{ fontSize: 25 }}>

                {target.symbol}

              </h2>

              <p className="muted text-xs">

                {target.description}

              </p>

              <dl>

                <DataPair label="Target family" value={target.family || "Unspecified"} />

                <DataPair label="Organism" value={target.organism} />

                <DataPair label="UniProt" value={target.uniprot_id || "Unavailable"} mono />

                <DataPair label="Target version" value={target.version} mono />

                <DataPair label="Structure resolution" value={protein?.resolution == null ? "Unavailable" : `${number(protein.resolution)} Å`} mono />

                <DataPair label="Confidence" value={target.confidence} />

                <DataPair label="Registered mutations" value={target.mutations.length ? target.mutations.join(", ") : "No mutations registered"} />

              </dl>

            </div>

          </Panel>

        </div>

        <Tabs active={tab} onChange={setTab} tabs={[{ id: "evidence", label: "Source provenance" }, {
          id: "pockets", label: "Binding pockets", count: target.pockets?.length || 0
        }, {
          id: "ligands", label: "Known ligand assays", count: target.assays?.length || 0
        }]} />

        {tab === "evidence" && <Panel>

          <ProvenancePanel record={target.provenance} />

        </Panel>}

        {tab === "pockets" && <Panel>

          {target.pockets?.length ? target.pockets.map(pocket => <div className="panel-body" key={pocket.id}>

            <h3>

              {pocket.name}

            </h3>

            <DataPair label="Assignment method" value={pocket.method} />

            <DataPair label="Residues" value={pocket.residues.map(residue => `${residue.chain}:${residue.resi}`).join(", ")} mono />

            <Status value={pocket.validation_status} />

          </div>) : <EmptyState icon={<Layers3 size={26} />} title="No verified binding pocket assigned" description="Import a ligand-bound structure and register a source-supported residue selection. Pocket confidence is unavailable until reviewed." />}

        </Panel>}

        {tab === "ligands" && <Panel>

          {target.assays?.length ? <div className="data-table-wrap">

            <table className="data-table">

              <thead>

                <tr>

                  <th>

                    {"Assay"}

                  </th>

                  <th>

                    {"Property"}

                  </th>

                  <th>

                    {"Observed value"}

                  </th>

                  <th>

                    {"Unit"}

                  </th>

                  <th>

                    {"Validation"}

                  </th>

                </tr>

              </thead>

              <tbody>

                {target.assays.map(assay => <tr key={assay.id}>

                  <td>

                    {assay.assay_type}

                  </td>

                  <td>

                    {assay.property}

                  </td>

                  <td className="mono">

                    {assay.relation}

                    {"  "}

                    {number(assay.value)}

                  </td>

                  <td>

                    {assay.unit}

                  </td>

                  <td>

                    <Status value={assay.validation_status} small />

                  </td>

                </tr>)}

              </tbody>

            </table>

          </div>
            : <EmptyState icon={<TargetIcon size={26} />} title="Experimental activity records unavailable" description="Source-linked ligand assays are required before activity or selectivity comparisons can be made." action={<Link href="/molecules" className="button button-secondary">

              {"Inspect the ligand registry"}

            </Link>} />}

        </Panel>}

      </>}

    </QueryBoundary>

    <Modal open={uploadOpen} title="Import real protein coordinates" onClose={() => setUploadOpen(false)}>

      <form className="record-form" onSubmit={upload}>

        <Notice>

          {"Upload a public or authorised PDB file. Structural parsing checks the coordinate records. Biological confidence remains a separate review."}

        </Notice>

        <label className="form-field">

          <span>

            {"PDB coordinate file"}

          </span>

          <input name="file" type="file" accept=".pdb,.cif,.mmcif" required />

        </label>

        <label className="form-field">

          <span>

            {"Source URL or accession reference"}

          </span>

          <input name="source_url" required placeholder="https://www.rcsb.org/structure/1M17" />

        </label>

        <Button disabled={action.busy} type="submit">

          {"Import structure"}

          <FileUp size={16} />

        </Button>

      </form>

    </Modal>

  </div>;
}
