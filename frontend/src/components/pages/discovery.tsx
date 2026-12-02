"use client";

import Link from "next/link";
import { Search, Upload, ArrowRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useResource } from "@platform";
import { api, fileUrl, mutate, queryString } from "@/lib/api";
import type { Molecule, Target } from "@/lib/types";
import { useResearch } from "../research-context";
import { ProjectRequired } from "../scientific/evidence";
import { useAction } from "../ui/feedback";
import { Button, EmptyState, ErrorState, Notice, Panel, Status } from "../ui/primitives";

type Hit = {
  source: "PubChem" | "ChEMBL" | "UniProt" | "RCSB PDB";
  name: string;
  identifier: string;
  source_url: string;
  formula?: string | null;
  organism?: string;
  smiles?: string | null;
  pdb_ids?: string[];
};
type Results = { items: Hit[]; attempts: { source: string; status: string; detail?: string }[] };

export function DiscoveryPage() {
  const { projectId, selection, update, busy } = useResearch();
  const [kind, setKind] = useState<"targets" | "compounds">("targets");
  const [input, setInput] = useState("");
  const [format, setFormat] = useState("auto");
  const [results, setResults] = useState<Results | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [searching, setSearching] = useState(false);
  const target = useResource<Target>(`/targets/${selection.target_id}`, { enabled: Boolean(selection.target_id) });
  const action = useAction();

  async function search(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setSearching(true);
    setError(null);
    setResults(null);
    try {
      setResults(await api<Results>(`/discovery/${kind}${queryString({ query: input.trim(), kind: kind === "compounds" ? format : undefined })}`));
    } catch (problem) {
      setError(problem instanceof Error ? problem : new Error("Public lookup failed."));
    } finally {
      setSearching(false);
    }
  }

  async function importHit(hit: Hit) {
    if (hit.source === "UniProt") {
      const result = await action.run(() => mutate<{ target: Target }>("/discovery/targets", { project_id: projectId, accession: hit.identifier }), "Target and available sequence saved.");
      if (result) await update({ target_id: result.target.id, stage: "molecule" });
    } else if (hit.source === "RCSB PDB") {
      await action.run(() => mutate(`/targets/${selection.target_id}/public-structure`, { source: "pdb", identifier: hit.identifier, format: "pdb" }), "Structure attached to the active target.");
    } else {
      const result = await action.run(() => mutate<{ molecule: Molecule; reused: boolean }>("/discovery/compounds",
        { project_id: projectId, source: hit.source, identifier: hit.identifier }), "Compound retrieved with source provenance.");
      if (result) await update({ molecule_id: result.molecule.id, stage: "evaluate" });
    }
  }

  async function uploadSequence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const file = values.get("file");
    await action.run(async () => {
      if (file instanceof File && file.size > 120_000) throw new Error("Choose one FASTA file under 120 KB.");
      const sequence = file instanceof File && file.size ? await file.text() : String(values.get("sequence") || "");
      return mutate(`/targets/${selection.target_id}/sequences`, { fasta: sequence, source: values.get("source") });
    }, "Sequence saved with a content hash.", () => form.reset());
  }

  async function retrieveStructure(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    await action.run(() => mutate(`/targets/${selection.target_id}/public-structure`, Object.fromEntries(values)), "Coordinates imported with provenance.");
  }

  return <div className="page">
    <div className="research-heading"><div><h1>Find scientific data</h1><p className="page-description">Resolve a public record, then bring it into your project.</p></div></div>
    <ProjectRequired>
      <div className="research-find">
        <Panel title="Public search">
          <div className="panel-body">
            <div className="flex-row mb-4" aria-label="Search type">
              {(["targets", "compounds"] as const).map(item =>
                <Button key={item} variant={item === kind ? "primary" : "secondary"} aria-pressed={item === kind} disabled={searching}
                  onClick={() => { setKind(item); setResults(null); setError(null); setInput(""); }}>{item === "targets" ? "Proteins & targets" : "Compounds"}</Button>)}
            </div>
            <form className="research-form research-search-row" onSubmit={search}>
              <label>{kind === "targets" ? "Protein, gene or accession" : "Name, synonym or identifier"}
                <input value={input} onChange={event => setInput(event.target.value)} placeholder={kind === "targets" ? "EGFR, P00533 or 1M17" : "Name, CID, ChEMBL ID, SMILES or InChI"}
                  required maxLength={kind === "targets" ? 120 : 5000} />
              </label>
              {kind === "compounds" && <label>Input format<select value={format} onChange={event => setFormat(event.target.value)}>
                <option value="auto">Detect automatically</option><option value="name">Name or synonym</option><option value="cid">PubChem CID</option>
                <option value="chembl">ChEMBL ID</option><option value="smiles">SMILES</option><option value="inchi">InChI</option><option value="inchikey">InChIKey</option>
              </select></label>}
              <Button disabled={searching || !input.trim()}><Search size={16} />{searching ? "Searching sources…" : "Search"}</Button>
            </form>
            {error && <div className="mt-4"><ErrorState error={error} retry={() => void search()} /></div>}
            {results && <div aria-live="polite" className="mt-4">
              <div className="flex-row">{results.attempts.map(attempt => <span key={attempt.source} title={attempt.detail}>{attempt.source} <Status value={attempt.status} small /></span>)}</div>
              {results.items.length ? results.items.map(hit => <article className="research-result" key={`${hit.source}:${hit.identifier}`}>
                <div><h3>{hit.name}</h3><p>{hit.source} · {hit.identifier}{hit.organism ? ` · ${hit.organism}` : ""}{hit.formula ? ` · ${hit.formula}` : ""}</p>
                  {hit.smiles && <code>{hit.smiles}</code>}
                  {hit.pdb_ids?.length ? <p>Associated PDB entries {hit.pdb_ids.join(", ")}</p> : null}
                  <a href={hit.source_url} className="text-link" target="_blank" rel="noreferrer">Source record <ArrowRight size={13} /></a></div>
                <Button variant="secondary" disabled={action.busy || busy || (hit.source === "RCSB PDB" && !selection.target_id)}
                  onClick={() => void importHit(hit)}>{hit.source === "RCSB PDB" ? "Attach to active target" : "Import to project"}</Button>
              </article>) : <EmptyState compact title="No matching record" description="Try a different synonym or a source accession, or upload the record." />}
            </div>}
          </div>
        </Panel>
        <div className="stack">
          <Panel title={target.data ? `Structures for ${target.data.symbol}` : "Import research files"}>
            <div className="panel-body stack">
              {target.data ? <>
                <form className="research-form" onSubmit={retrieveStructure}>
                  <label>Accession<input name="identifier" required placeholder="PDB or the target's UniProt accession" defaultValue={target.data.proteins[0]?.pdb_id || ""} /></label>
                  <div className="research-form-grid"><label>Source<select name="source"><option value="pdb">RCSB PDB</option><option value="alphafold">AlphaFold DB</option></select></label>
                    <label>Format<select name="format"><option value="pdb">PDB</option><option value="cif">mmCIF</option></select></label></div>
                  <Button variant="secondary" disabled={action.busy}>Retrieve structure</Button>
                </form>
                <Link href={`/targets/${target.data.id}`} className="text-link">Open target and coordinate uploads <ArrowRight size={14} /></Link>
              </> : <Link href="/targets" className="button button-secondary">Open target registry</Link>}
              <Link href="/molecules" className="button button-secondary">Open molecule uploads</Link>
            </div>
          </Panel>
          {target.data && <Panel title="Amino-acid sequence">
            <div className="panel-body">
              <form className="research-form" onSubmit={uploadSequence}>
                <label>FASTA file<input name="file" type="file" accept=".fa,.fasta,.faa,.txt" /></label>
                <label>Or paste one sequence<textarea name="sequence" rows={3} maxLength={60_000} /></label>
                <label>Source reference<input name="source" required placeholder="Accession, URL or laboratory reference" /></label>
                <Button variant="secondary" disabled={action.busy}><Upload size={15} />Save sequence</Button>
              </form>
              {target.data.sequences?.map(sequence => <div key={sequence.id} className="research-result"><span>{sequence.label} · {sequence.length.toLocaleString()} aa</span><a className="text-link" href={fileUrl(sequence.object_key, true)}>FASTA</a></div>)}
            </div>
          </Panel>}
          {!target.data && <Notice tone="lilac">Select an active target in the overview to attach a sequence or structure.</Notice>}
        </div>
      </div>
    </ProjectRequired>
  </div>;
}
