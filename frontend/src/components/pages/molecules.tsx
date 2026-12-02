"use client";
import Link from "next/link";
import { type CSSProperties, useEffect, useState } from "react";
import { ArrowDownToLine, ArrowRight, Atom as AtomIcon, Check, Copy, FileUp, GitCompareArrows, History, Layers3, Plus, Ruler, ShieldQuestion, X } from "lucide-react";
import { useResource, useWorkspace } from "@platform";
import { fileUrl, moleculeSchema, mutate, queryString } from "@/lib/api";
import { date, number } from "@/lib/format";
import type { Atom, GraphicsEvidence, Molecule, PageResult, Provenance, StructureResponse } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, PageHeading, Pagination, Panel, QueryBoundary, RecordForm, SearchField, SelectField, Status, Tabs } from "../ui/primitives";
import { useAction, useNotify } from "../ui/feedback";
import { MolecularPreview, PredictionEvidence, ProvenancePanel } from "../scientific/evidence";
import { MolecularViewer } from "../scientific/viewer";
import { ResizableEvidence } from "../scientific/resizable";
import { useResearch } from "../research-context";
export function MoleculesPage() {
  const { projectId, comparison, toggleComparison, clearComparison } = useWorkspace();
  const [search, setSearch] = useState(""), [status, setStatus] = useState(""), [sort, setSort] = useState("name"), [page, setPage] = useState(1), [registerOpen, setRegisterOpen] = useState(false), [uploadOpen, setUploadOpen] = useState(false), [compareOpen, setCompareOpen] = useState(false), [structureSearch, setStructureSearch] = useState(false), [similarity, setSimilarity] = useState(""), [substructure, setSubstructure] = useState("");
  const query = useResource<PageResult<Molecule>>(`/molecules${queryString({
    q: search, status, sort, project_id: projectId, page, limit: 15, similarity_smiles: similarity, substructure_smarts: substructure
  })}`);
  const action = useAction();
  useEffect(() => {
    if (window.location.search.includes("compare=true"))
      setCompareOpen(true);
  }, []);
  async function upload(event: React.FormEvent<HTMLFormElement>) { event.preventDefault(); const body = new FormData(event.currentTarget); body.set("project_id", projectId); await action.run(() => mutate("/molecules/upload", body), "Molecular records imported with provenance.", () => setUploadOpen(false)); }
  return <div className="page">

    <PageHeading eyebrow="Chemical structures & evidence" title="Molecular registry" description="Versioned structures, source-linked observations and transparent computational evidence." actions={<>

      <Button variant="secondary" onClick={() => setUploadOpen(true)} disabled={!projectId}>

        <FileUp size={16} />

        {"Import files"}

      </Button>

      <Button disabled={!projectId} onClick={() => setRegisterOpen(true)}>

        <Plus size={16} />

        {"Register molecule"}

      </Button>

    </>} />

    <div className="toolbar">

      <SearchField value={search} onChange={value => { setSearch(value); setPage(1); }} placeholder="Search molecule, registry ID or SMILES…" />

      <SelectField label="Record status" value={status} onChange={value => { setStatus(value); setPage(1); }} options={[{ value: "", label: "All records" }, { value: "awaiting_source", label: "Awaiting source" }, { value: "registered", label: "Registered" }, { value: "review", label: "In review" }, { value: "shortlisted", label: "Shortlisted" }]} />

      <SelectField label="Sort by" value={sort} onChange={setSort} options={[{ value: "name", label: "Molecule name" }, { value: "weight", label: "Molecular weight" }, { value: "recent", label: "Recently registered" }]} />

      <Button variant="secondary" onClick={() => setStructureSearch(true)}>

        {"Structure search"}

      </Button>

    </div>

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {query.data?.items.length ? <Panel>

        <div className="data-table-wrap">

          <table className="data-table">

            <thead>

              <tr>

                <th>

                  <span className="sr-only">

                    {"Comparison selection"}

                  </span>

                </th>

                <th>

                  {"Structure"}

                </th>

                <th>

                  {"Molecule / registry ID"}

                </th>

                <th>

                  {"Formula"}

                </th>

                <th>

                  {"MW (g/mol)"}

                </th>

                <th>

                  {"Source validation"}

                </th>

                <th>

                  {"Version"}

                </th>

                <th>

                  {"Actions"}

                </th>

              </tr>

            </thead>

            <tbody>

              {query.data.items.map(molecule => <tr key={molecule.id} className={comparison.includes(molecule.id) ? "selected" : ""}>

                <td>

                  <input type="checkbox" aria-label={`Compare ${molecule.name}`} checked={comparison.includes(molecule.id)} onChange={() => toggleComparison(molecule.id)} />

                </td>

                <td>

                  <MolecularPreview molecule={molecule} size="small" />

                </td>

                <td>

                  <div className="table-primary">

                    <Link href={`/molecules/${molecule.id}`}>

                      {molecule.name}

                    </Link>

                    <small className="mono">

                      {molecule.registry_id}

                    </small>

                    <small>

                      {molecule.tags.join(" · ")}

                    </small>

                  </div>

                </td>

                <td className="mono">

                  {molecule.formula || "Unavailable"}

                </td>

                <td className="mono">

                  {number(molecule.molecular_weight)}

                </td>

                <td>

                  <Status value={molecule.validation_status} small />

                </td>

                <td className="mono">

                  {"v"}

                  {molecule.current_version}

                </td>

                <td>

                  <Link className="button button-ghost" aria-label={`Open ${molecule.name}`} href={`/molecules/${molecule.id}`}>

                    <ArrowRight size={17} />

                  </Link>

                </td>

              </tr>)}

            </tbody>

          </table>

        </div>

        <Pagination page={page} total={query.data.total || 0} limit={15} onChange={setPage} />

      </Panel>
        : <EmptyState icon={<AtomIcon size={30} />} title={search || status ? "No molecules match these filters" : "Register your first molecule"} description="Import SMILES, MOL or SDF files with source attribution. Measured values and model evidence stay separate." action={<Button onClick={() => setRegisterOpen(true)} disabled={!projectId}>

          {"Register molecule"}

        </Button>} />}

    </QueryBoundary>

    {comparison.length > 0 && <div className="comparison-bar">

      <GitCompareArrows size={19} />

      <span>

        {comparison.length}

        {" of 3 molecules selected for evidence comparison"}

      </span>

      <Button variant="secondary" disabled={comparison.length < 2} onClick={() => setCompareOpen(true)}>

        {"Compare structures & properties"}

      </Button>

      <Button variant="ghost" onClick={clearComparison} aria-label="Clear comparison">

        <X size={16} />

      </Button>

    </div>}

    <div style={{ marginTop: 20 }}>

      <Notice tone="lilac">

        {"The EGFR benchmark contains public source entries. Unretrieved structures and experimental measurements are shown as unavailable."}

        <Button variant="ghost" disabled={!projectId || action.busy} onClick={() => void action.run(() => mutate("/jobs", {
          kind: "public_import", project_id: projectId, parameters: {}
        }), "Source import queued. Inspect retrieval results in Analysis.")}>

          <ArrowDownToLine size={14} />

          {"Retrieve public records"}

        </Button>

      </Notice>

    </div>

    <Modal open={registerOpen} title="Register a versioned chemical structure" onClose={() => setRegisterOpen(false)}>

      <RecordForm fields={[{
        name: "name", label: "Molecule name", required: true
      }, {
        name: "smiles", label: "Isomeric SMILES", type: "textarea", required: true
      }, {
        name: "source_url", label: "Source URL or attribution", required: true, defaultValue: "user-entered"
      }]} submitLabel="Register structure" busy={action.busy} onSubmit={values => void action.run(() => mutate("/molecules", { ...moleculeSchema.parse(values), project_id: projectId }), "Molecule registered. Chemical validation status is recorded.", () => setRegisterOpen(false))} />

    </Modal>

    <Modal open={uploadOpen} title="Import molecular files" onClose={() => setUploadOpen(false)}>

      <form onSubmit={upload} className="record-form">

        <Notice>

          {"Supported files are SDF, MOL and SMILES text. All records in the upload must pass structural parsing before persistence."}

        </Notice>

        <label className="form-field">

          <span>

            {"Molecular file"}

          </span>

          <input type="file" name="file" required accept=".mol,.sdf,.smi,.smiles,.txt" />

        </label>

        <label className="form-field">

          <span>

            {"Source attribution"}

          </span>

          <input name="source_url" required placeholder="Public source URL or authorised data reference" />

        </label>

        <Button disabled={action.busy}>

          {"Import with provenance"}

          <FileUp size={16} />

        </Button>

      </form>

    </Modal>

    <Modal open={structureSearch} title="Similarity and substructure search" onClose={() => setStructureSearch(false)}>

      <RecordForm fields={[{
        name: "similarity", label: "Similarity query SMILES", help: "Morgan radius-2 Tanimoto similarity ≥ 0.7. Requires RDKit.", defaultValue: similarity
      }, {
        name: "substructure", label: "Substructure SMARTS", help: "Exact SMARTS pattern matching. Requires RDKit.", defaultValue: substructure
      }]} submitLabel="Apply chemical search" onSubmit={values => { setSimilarity(values.similarity); setSubstructure(values.substructure); setPage(1); setStructureSearch(false); }} />

      <Button variant="ghost" onClick={() => { setSimilarity(""); setSubstructure(""); setStructureSearch(false); }}>

        {"Clear chemical search"}

      </Button>

    </Modal>

    <Modal open={compareOpen} title="Molecular evidence comparison" onClose={() => setCompareOpen(false)} wide>

      {comparison.length >= 2 ? <div className="comparison-grid" style={{ "--comparison-columns": comparison.length } as CSSProperties}>

        {comparison.map(moleculeId => <MoleculeComparisonColumn key={moleculeId} moleculeId={moleculeId} />)}

      </div>
        : <EmptyState title="Select two or three molecules" description="Use the registry checkboxes to compare actual structures and available property evidence." />}

    </Modal>

  </div>;
}
function MoleculeComparisonColumn({ moleculeId }: { moleculeId: string }) {
  const query = useResource<Molecule>(`/molecules/${moleculeId}`);
  const [view, setView] = useState("evidence");
  const molecule = query.data;
  const version = molecule?.versions?.find(item => item.version === molecule.current_version);
  const structure = useResource<StructureResponse>(`/molecules/${moleculeId}/structure`, { enabled: view === "3d" });
  const predictions = molecule?.predictions?.filter(item => item.molecule_version_id === version?.id) || [];
  const assays = molecule?.assays?.filter(item => item.molecule_version_id === version?.id) || [];
  return <section className="comparison-column" aria-label={`Evidence for ${molecule?.name || moleculeId}`}>
    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>
      {molecule && <>
        <h3>{molecule.name}</h3>
        <code className="muted text-xs">{molecule.registry_id} · v{molecule.current_version}</code>
        <Tabs active={view} onChange={setView} tabs={[{ id: "evidence", label: "Evidence" }, { id: "3d", label: "3D coordinates" }]} />
        {view === "3d" ? <QueryBoundary loading={structure.loading} error={structure.error} retry={() => void structure.refetch()}>
          <MolecularViewer structure={structure.data} height={340} />
        </QueryBoundary> : <>
          <MolecularPreview molecule={molecule} />
          <dl>
            <DataPair label="Molecular weight" value={molecule.molecular_weight == null ? "Unavailable" : `${number(molecule.molecular_weight)} g/mol`} mono />
            <DataPair label="Calculated logP" value={number(molecule.descriptors.logp?.value)} mono />
            <DataPair label="TPSA" value={molecule.descriptors.tpsa ? `${number(molecule.descriptors.tpsa.value)} ${molecule.descriptors.tpsa.unit}` : "Unavailable"} mono />
            <DataPair label="Source status" value={<Status value={molecule.validation_status} small />} />
          </dl>
          <h4>Source-reported observations</h4>
          {assays.length ? assays.map(assay => <article className="prediction-evidence compact" key={assay.id}>
            <strong>{assay.property} · {assay.assay_type}</strong>
            <p className="mono">{assay.relation} {number(assay.value)} {assay.unit}</p>
            <dl>
              <DataPair label="Source record" value={assay.source_id} mono />
              <DataPair label="Target" value={assay.target_id || "Target independent"} mono />
              <DataPair label="Evidence status" value={<Status value={assay.validation_status} small />} />
            </dl>
          </article>) : <p className="muted text-xs">No source-reported assays for this molecular version.</p>}
          <h4>Computational evidence</h4>
          {predictions.length ? predictions.map(prediction => <PredictionEvidence key={prediction.id} prediction={prediction} compact />)
            : <p className="muted text-xs">Activity, toxicity and uncertainty require a connected scientific model. No prediction is available for this version.</p>}
          <details><summary>Structure provenance</summary><ProvenancePanel record={molecule.provenance} /></details>
        </>}
        <Link href={`/molecules/${molecule.id}`} className="text-link">Inspect molecular history <ArrowRight size={15} /></Link>
      </>}
    </QueryBoundary>
  </section>;
}
export function MoleculeDetailPage({ moleculeId }: {
  moleculeId: string;
}) {
  const { projectId, update, selection, busy } = useResearch();
  const query = useResource<Molecule>(`/molecules/${moleculeId}`), molecule = query.data;
  const [tool, setTool] = useState("3d"), [tab, setTab] = useState("properties"), [versionNumber, setVersionNumber] = useState(""), [selectedAtom, setSelectedAtom] = useState<Atom | null>(null), [modifyOpen, setModifyOpen] = useState(false), [reviewOpen, setReviewOpen] = useState(false);
  const chosenVersion = versionNumber ? Number(versionNumber) : molecule?.current_version;
  const [conformerId, setConformerId] = useState("");
  useEffect(() => { setConformerId(""); }, [chosenVersion]);
  useEffect(() => { setSelectedAtom(null); }, [chosenVersion]);
  const structure = useResource<StructureResponse>(`/molecules/${molecule?.id}/structure${queryString({ version: chosenVersion, conformer_id: conformerId })}`, { enabled: Boolean(molecule) });
  const protein = useResource<StructureResponse>(`/proteins/${structure.data?.protein_id}/structure`, { enabled: Boolean(structure.data?.protein_id && structure.data.is_docking_pose) });
  const graphics = useResource<GraphicsEvidence>(`/molecules/${molecule?.id}/graphics${queryString({ version: chosenVersion })}`, { enabled: Boolean(molecule) });
  const previous = useResource<StructureResponse>(`/molecules/${molecule?.id}/structure${queryString({ version: Math.max(1, (chosenVersion || 1) - 1) })}`, { enabled: Boolean(molecule) && tool === "compare" && (chosenVersion || 0) > 1 });
  const action = useAction(), notify = useNotify();
  const predictions = molecule?.predictions?.filter(prediction => prediction.molecule_version_id === molecule.versions?.find(version => version.version === chosenVersion)?.id) || [];
  const version = molecule?.versions?.find(item => item.version === chosenVersion);
  const versionProvenance = useResource<Provenance>(`/provenance/${version?.provenance_id}`, { enabled: Boolean(version?.provenance_id) });
  const historical = chosenVersion !== molecule?.current_version;
  const displayedMolecule = molecule ? {
    ...molecule,
    current_version: chosenVersion || molecule.current_version,
    smiles: version?.smiles || null,
    inchikey: historical ? version?.profile?.inchikey || null : molecule.inchikey,
    formula: historical ? version?.profile?.formula || null : molecule.formula,
    molecular_weight: historical ? version?.profile?.molecular_weight ?? null : molecule.molecular_weight,
    descriptors: historical ? version?.profile?.descriptors || {} : molecule.descriptors,
    validation_status: version?.validation_status || molecule.validation_status,
    svg_key: version?.svg_key,
  } : undefined;
  const railItems = [{
    id: "3d", icon: AtomIcon, label: "3D view"
  }, {
    id: "2d", icon: Layers3, label: "2D view"
  }, {
    id: "atoms", icon: Ruler, label: "Atoms"
  }, {
    id: "uncertainty", icon: ShieldQuestion, label: "Reliability"
  }, {
    id: "compare", icon: GitCompareArrows, label: "Versions"
  }, {
    id: "history", icon: History, label: "History"
  }];
  const strip = ["molecular_weight", "logp", "tpsa", "hbd", "hba", "rotatable_bonds"];
  return <div className="molecule-detail-page">

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {molecule && <>

        <div className="molecule-context">

          <div>

            <code>

              {molecule.registry_id}

            </code>

            <h1>

              {molecule.name}

            </h1>

            <Status value={molecule.validation_status} small />

          </div>

          <div>

            <Button variant="secondary" disabled={busy || !chosenVersion || projectId !== molecule.project_id}
              aria-pressed={selection.molecule_id === molecule.id && selection.molecule_version === chosenVersion}
              onClick={() => void update({ molecule_id: molecule.id, molecule_version: chosenVersion, stage: "evaluate" })}>
              Use v{chosenVersion} in project
            </Button>
            <Button variant="secondary" onClick={() => setModifyOpen(true)}>

              {"Modify structure"}

            </Button>

            <Button onClick={() => setReviewOpen(true)}>

              <Check size={15} />

              {"Add to review"}

            </Button>

          </div>

        </div>

        <ResizableEvidence rail={<div className="scientific-rail" aria-label="Scientific tools">

          {railItems.map(item => <button key={item.id} className={tool === item.id ? "active" : ""} onClick={() => {
            setTool(item.id);
            if (item.id === "uncertainty")
              setTab("reliability");
            if (item.id === "history")
              setTab("history");
          }} aria-pressed={tool === item.id}>

            <item.icon size={20} />

            <span>

              {item.label}

            </span>

          </button>)}

        </div>} drawer={<>

          <div className="drawer-header">

            <h2>

              {"Evidence drawer"}

            </h2>

            <code className="text-xs muted">

              {"v"}

              {chosenVersion}

            </code>

          </div>

          <div className="drawer-content">

            <SelectField label="Molecular version" value={String(chosenVersion)} onChange={setVersionNumber} options={(molecule.versions || []).map(item => ({ value: String(item.version), label: `Version ${item.version} · ${item.reason}` }))} />

            <SelectField label="Conformer or docking pose" value={conformerId} onChange={setConformerId} options={[{ value: "", label: "Latest available coordinate file" }, ...(molecule.conformers || []).filter(item => item.molecule_version_id === version?.id).map(item => ({ value: item.id, label: `${item.is_docking_pose ? "Docking pose" : "Conformer"} ? ${item.method}` }))]} />

            <Tabs active={tab} onChange={setTab} tabs={[{ id: "properties", label: "Properties" }, { id: "reliability", label: "Reliability" }, { id: "source", label: "Source" }, { id: "history", label: "History" }]} />

            {tab === "properties" && <>

              <MolecularPreview molecule={displayedMolecule || molecule} />

              <dl>

                <DataPair label="Isomeric SMILES" value={version?.smiles || "Structure awaiting source retrieval"} mono />

                <DataPair label="InChIKey" value={displayedMolecule?.inchikey || "Unavailable"} mono />

                <DataPair label="Formula" value={displayedMolecule?.formula || "Unavailable"} mono />

              </dl>

              {predictions.map(prediction => <PredictionEvidence key={prediction.id} prediction={prediction} compact />)}

              {!predictions.length && <EmptyState compact title="No predictions for this version" description="Route a compatible model or calculate molecular descriptors. Biological values require validated evidence." action={<Button variant="secondary" disabled={action.busy} onClick={() => void action.run(() => mutate("/jobs", {
                project_id: molecule.project_id, molecule_id: molecule.id, molecule_version: chosenVersion, kind: "descriptors", parameters: {}
              }), "Descriptor job queued for the current molecule version.")}>

                {"Calculate descriptors"}

              </Button>} />}

              {molecule.assays?.length ? <div>

                <h3>

                  {"Experimental assays"}

                </h3>

                {molecule.assays.map(assay => <DataPair key={assay.id} label={`${assay.assay_type} · ${assay.property}`} value={`${assay.relation} ${number(assay.value)} ${assay.unit}`} mono />)}

              </div>
                : <Notice>

                  {"Experimental activity and ADMET observations are unavailable for this record."}

                </Notice>}

            </>}

            {tab === "reliability" && <>

              <Notice>

                {"Calibrated uncertainty, applicability and model disagreement require a validated model and reference dataset."}

              </Notice>

              {predictions.length ? predictions.map(prediction => <PredictionEvidence key={prediction.id} prediction={prediction} />) : <EmptyState compact icon={<ShieldQuestion size={22} />} title="Reliability unassessed" description="No uncertainty estimate or activity-cliff label is inferred from a source entry." />}

              <Link href="/model-router" className="button button-secondary">

                {"Inspect adaptive routing"}

                <ArrowRight size={15} />

              </Link>

            </>}

            {tab === "source" && <ProvenancePanel record={versionProvenance.data || molecule.provenance} />}

            {tab === "history" && <div className="audit-timeline">

              {molecule.versions?.map(item => <div key={item.id}>

                <span className="activity-dot" />

                <div>

                  <strong>

                    {"Version "}

                    {item.version}

                  </strong>

                  <p>

                    {item.reason}

                  </p>

                  <time>

                    {date(item.created_at)}

                  </time>

                  <Status value={item.validation_status} small />

                </div>

              </div>)}

            </div>}

            {selectedAtom && <dl>

              <DataPair label="Selected atom / residue" value={`${selectedAtom.element} ${selectedAtom.name || selectedAtom.index || selectedAtom.serial || ""} ${selectedAtom.residue || ""} ${selectedAtom.resi || ""}`} mono />

              <DataPair label="Position (Å)" value={`${number(selectedAtom.x, 3)}, ${number(selectedAtom.y, 3)}, ${number(selectedAtom.z, 3)}`} mono />

            </dl>}

          </div>

        </>}>

          {tool === "2d" ? <div className="viewer-empty">

            <h3>

              {"2D chemical structure"}

            </h3>

            <MolecularPreview molecule={displayedMolecule || molecule} />

            <p className="mono" style={{ marginTop: 20 }}>

              {version?.smiles || "Structure source pending"}

            </p>

          </div>
            : tool === "compare" && (chosenVersion || 0) > 1 ? <div className="two-column" style={{ gap: 0 }}>

              <div>

                <p className="muted text-xs" style={{ padding: 15 }}>

                  {"Before · v"}

                  {(chosenVersion || 1) - 1}

                </p>

                <MolecularViewer structure={previous.data} height={450} />

              </div>

              <div>

                <p className="muted text-xs" style={{ padding: 15 }}>

                  {"After · v"}

                  {chosenVersion}

                </p>

                <MolecularViewer structure={structure.data} height={450} />

              </div>

            </div>
              : <MolecularViewer structure={structure.data} protein={protein.data} graphics={graphics.data} onAtomSelect={setSelectedAtom} requestedView={tool === "atoms" ? "coordinates" : "3d"} />}

        </ResizableEvidence>

        <div className="bottom-analysis-strip" tabIndex={0} role="region" aria-label="Structure-derived analysis">

          {strip.map(property => <div key={property}>

            <span>

              {property.replaceAll("_", " ")}

            </span>

            <strong className="mono">

              {number(displayedMolecule?.descriptors[property]?.value ?? (property === "molecular_weight" ? displayedMolecule?.molecular_weight : null))}

            </strong>

            <small>

              {displayedMolecule?.descriptors[property]?.unit || (property === "molecular_weight" ? "g/mol" : "Calculation unavailable")}

            </small>

          </div>)}

        </div>

        <div className="page">

          <div className="flex-row">

            <Notice tone="lilac">

              {"Computational prediction. Experimental validation required."}

            </Notice>

            {version?.sdf_key && <a className="button button-secondary" href={fileUrl(version.sdf_key, true)}>

              {"Export SDF"}

              <FileUp size={15} />

            </a>}

            <Button variant="secondary" disabled={action.busy} onClick={() => void action.run(() => mutate("/jobs", {
              project_id: molecule.project_id, molecule_id: molecule.id, molecule_version: chosenVersion, kind: "conformers", parameters: { seed: 61453 }
            }), "Reproducible conformer job queued.")}>

              {"Generate 3D conformer"}

              <Layers3 size={15} />

            </Button>

            {version?.smiles && <Button variant="ghost" onClick={() => { void navigator.clipboard.writeText(version.smiles || "").then(() => notify("SMILES copied."), () => notify("Clipboard unavailable in this browser.", "error")); }}>

              <Copy size={15} />

              {"Copy SMILES"}

            </Button>}

          </div>

        </div>

      </>}

    </QueryBoundary>

    <Modal open={modifyOpen} title="Create a molecular version" onClose={() => setModifyOpen(false)}>

      <Notice tone="lilac">

        {"The new structure is stored as a version. Each prediction and experiment records its original molecular version."}

      </Notice>

      <div style={{ marginTop: 18 }}>

        <RecordForm fields={[{
          name: "smiles", label: "Modified isomeric SMILES", required: true, type: "textarea", defaultValue: molecule?.smiles || ""
        }, {
          name: "reason", label: "Scientific rationale for the modification", required: true, type: "textarea"
        }]} submitLabel="Create version" busy={action.busy} onSubmit={values => void action.run(() => mutate(
          `/molecules/${molecule?.id}/versions`, { ...values, base_version: chosenVersion }), "New molecular version recorded.", () => { setModifyOpen(false); setVersionNumber(""); })} />

      </div>

    </Modal>

    <Modal open={reviewOpen} title="Add a molecule version to the portfolio" onClose={() => setReviewOpen(false)}>

      <RecordForm fields={[{
        name: "category", label: "Candidate purpose", type: "select", options: ["review", "high_potential", "diverse", "informative", "negative_control"].map(value => ({ value, label: value.replaceAll("_", " ") }))
      }, {
        name: "scientific_reason", label: "Reason for portfolio review", required: true, type: "textarea"
      }]} submitLabel="Add to review" busy={action.busy} onSubmit={values => void action.run(() => mutate("/candidates", {
        ...values, project_id: molecule?.project_id, molecule_id: molecule?.id, molecule_version: chosenVersion
      }), "Molecule version added to the candidate portfolio.", () => setReviewOpen(false))} />

    </Modal>

  </div>;
}
