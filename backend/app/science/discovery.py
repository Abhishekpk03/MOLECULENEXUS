import hashlib
import json
import re
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from ..config import get_settings


PUBCHEM = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound"
CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
UNIPROT = "https://rest.uniprot.org/uniprotkb"
RCSB = "https://data.rcsb.org/rest/v1/core/entry"
ALPHAFOLD = "https://alphafold.ebi.ac.uk"
PUBCHEM_PROPERTIES = "SMILES,ConnectivitySMILES,InChI,InChIKey,MolecularFormula,MolecularWeight,Title"
ACCESSION = re.compile(r"(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-[1-9][0-9]*)?")
PDB_ID = re.compile(r"[0-9][A-Z0-9]{3}")


def gateway():
    if not get_settings().enable_public_downloads:
        raise HTTPException(503, "Public retrieval is disabled. Enable NEXUS_ENABLE_PUBLIC_DOWNLOADS or upload a source file.")
    return httpx.Client(timeout=12.0, follow_redirects=False)


def retrieve(client: httpx.Client, url: str, *, params=None, data=None, limit: int = 3 * 1024 * 1024) -> bytes | None:
    try:
        with client.stream("POST" if data is not None else "GET", url, params=params, data=data) as reply:
            if reply.status_code in {400, 404}:
                return None
            reply.raise_for_status()
            content = bytearray()
            for chunk in reply.iter_bytes():
                content.extend(chunk)
                if len(content) > limit:
                    raise HTTPException(422, "The source record exceeds the configured scientific import limit.")
            return bytes(content)
    except httpx.HTTPError as error:
        raise HTTPException(503, "The public source could not be reached or rejected the request. Try another source or upload a record.") from error


def source_json(client: httpx.Client, url: str, *, params=None, data=None):
    raw = retrieve(client, url, params=params, data=data)
    if raw is None:
        return None, None
    try:
        return json.loads(raw), hashlib.sha256(raw).hexdigest()
    except (ValueError, UnicodeError) as error:
        raise HTTPException(502, "The public source returned an invalid record.") from error


def pubchem(client: httpx.Client, query: str, kind: str) -> list[dict]:
    if kind in {"smiles", "inchi"}:
        payload, checksum = source_json(client, f"{PUBCHEM}/{kind}/property/{PUBCHEM_PROPERTIES}/JSON", data={kind: query})
    else:
        payload, checksum = source_json(client, f"{PUBCHEM}/{kind}/{quote(query, safe='')}/property/{PUBCHEM_PROPERTIES}/JSON")
    if not payload:
        return []
    return [{
        "source": "PubChem", "identifier": str(row["CID"]), "name": row.get("Title") or f"PubChem {row['CID']}",
        "smiles": row.get("SMILES") or row.get("IsomericSMILES") or row.get("ConnectivitySMILES") or row.get("CanonicalSMILES"),
        "inchi": row.get("InChI"), "inchikey": row.get("InChIKey"), "formula": row.get("MolecularFormula"),
        "source_url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{row['CID']}", "source_sha256": checksum,
    } for row in payload.get("PropertyTable", {}).get("Properties", [])[:20] if isinstance(row.get("CID"), int)]


def chembl(client: httpx.Client, query: str, exact: bool) -> list[dict]:
    endpoint = f"molecule/{quote(query, safe='')}.json" if exact else "molecule/search.json"
    payload, checksum = source_json(client, f"{CHEMBL}/{endpoint}", params=None if exact else {"q": query, "limit": 12})
    if not payload:
        return []
    records = []
    for row in ([payload] if exact else payload.get("molecules", []))[:20]:
        identifier = row.get("molecule_chembl_id")
        structure = row.get("molecule_structures") or {}
        if identifier and structure.get("canonical_smiles"):
            records.append({"source": "ChEMBL", "identifier": identifier, "name": row.get("pref_name") or identifier,
                            "smiles": structure["canonical_smiles"], "inchi": structure.get("standard_inchi"),
                            "inchikey": structure.get("standard_inchi_key"), "formula": (row.get("molecule_properties") or {}).get("full_molformula"),
                            "source_url": f"https://www.ebi.ac.uk/chembl/explore/compound/{identifier}", "source_sha256": checksum})
    return records


def compound_search(client: httpx.Client, query: str, kind: str) -> dict:
    if kind == "auto":
        if query.isascii() and query.isdecimal():
            kind = "cid"
        elif re.fullmatch(r"CHEMBL[0-9]+", query, re.I):
            kind = "chembl"
        elif query.startswith("InChI="):
            kind = "inchi"
        elif re.fullmatch(r"[A-Z]{14}-[A-Z]{10}-[A-Z]", query.upper()):
            kind = "inchikey"
        else:
            kind = "name"
    if kind == "cid" and not re.fullmatch(r"[0-9]{1,14}", query):
        raise HTTPException(422, "Enter a numeric PubChem CID.")
    if kind == "chembl" and not re.fullmatch(r"CHEMBL[0-9]{1,14}", query.upper()):
        raise HTTPException(422, "Enter a ChEMBL compound identifier.")
    sources = [("ChEMBL", lambda: chembl(client, query.upper(), True))] if kind == "chembl" else [
        ("PubChem", lambda: pubchem(client, query.upper() if kind == "inchikey" else query, kind))]
    if kind == "name":
        sources.append(("ChEMBL", lambda: chembl(client, query, False)))
    attempts = []
    for source, search in sources:
        try:
            hits = search()
        except HTTPException as error:
            if error.status_code not in {502, 503}:
                raise
            attempts.append({"source": source, "status": "unavailable", "detail": error.detail})
            continue
        attempts.append({"source": source, "status": "found" if hits else "no_match"})
        if hits:
            return {"items": hits, "attempts": attempts}
    return {"items": [], "attempts": attempts}


def uniprot_record(payload: dict, checksum: str) -> dict:
    description = payload.get("proteinDescription") or {}
    recommended = description.get("recommendedName") or next(iter(description.get("submissionNames", [])), {})
    gene = next(iter(payload.get("genes", [])), {}).get("geneName", {}).get("value")
    accession = payload["primaryAccession"]
    return {"source": "UniProt", "identifier": accession, "name": recommended.get("fullName", {}).get("value") or payload.get("uniProtkbId") or accession,
            "symbol": gene or payload.get("uniProtkbId") or accession, "organism": (payload.get("organism") or {}).get("scientificName") or "Unspecified",
            "length": (payload.get("sequence") or {}).get("length"), "source_url": f"https://www.uniprot.org/uniprotkb/{accession}/entry",
            "pdb_ids": [item["id"] for item in payload.get("uniProtKBCrossReferences", []) if item.get("database") == "PDB"][:15],
            "source_sha256": checksum}


def target_search(client: httpx.Client, query: str) -> dict:
    identifier = query.upper()
    if PDB_ID.fullmatch(identifier):
        payload, checksum = source_json(client, f"{RCSB}/{identifier}")
        if not payload:
            return {"items": [], "attempts": [{"source": "RCSB PDB", "status": "no_match"}]}
        return {"items": [{"source": "RCSB PDB", "identifier": identifier, "name": (payload.get("struct") or {}).get("title", identifier),
                           "source_url": f"https://www.rcsb.org/structure/{identifier}", "source_sha256": checksum}],
                "attempts": [{"source": "RCSB PDB", "status": "found"}]}
    if ACCESSION.fullmatch(identifier):
        payload, checksum = source_json(client, f"{UNIPROT}/{identifier}.json")
        if payload and payload.get("primaryAccession"):
            return {"items": [uniprot_record(payload, checksum)], "attempts": [{"source": "UniProt", "status": "found"}]}
    phrase = query.replace("\\", " ").replace('"', " ")
    expression = f'gene_exact:{phrase} OR "{phrase}"' if re.fullmatch(r"[A-Za-z0-9_.-]+", phrase) else f'"{phrase}"'
    payload, checksum = source_json(client, f"{UNIPROT}/search",
                                    params={"query": expression, "format": "json", "size": 12, "fields": "accession,id,protein_name,gene_names,organism_name,length,xref_pdb"})
    items = [uniprot_record(row, checksum) for row in (payload or {}).get("results", []) if row.get("primaryAccession")]
    return {"items": items, "attempts": [{"source": "UniProt", "status": "found" if items else "no_match"}]}


def fasta(text: str) -> tuple[str, str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise HTTPException(422, "Provide one amino-acid sequence or FASTA record.")
    label = lines.pop(0)[1:].strip() if lines[0].startswith(">") else "Uploaded sequence"
    sequence = "".join("".join(line.split()) for line in lines).upper()
    if not 1 <= len(sequence) <= 50000 or not re.fullmatch(r"[ACDEFGHIKLMNPQRSTVWYBXZJUO]+", sequence):
        raise HTTPException(422, "Use a single FASTA record with supported amino-acid symbols and at most 50,000 residues.")
    return (label or "Uploaded sequence")[:200], sequence
