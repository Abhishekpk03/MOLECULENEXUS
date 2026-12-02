import hashlib
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .molecular import register_molecule, register_protein
from ..config import get_settings
from ..database import get_db
from ..models import Molecule, Provenance, Target, TargetSequence, User
from ..repository import current_molecule_version, provenance, scoped_query, serialize
from ..schemas import StrictSchema
from ..science.chemistry import profile_smiles
from ..science.discovery import ACCESSION, ALPHAFOLD, PDB_ID, UNIPROT, compound_search, fasta, gateway, retrieve, source_json, target_search, uniprot_record
from ..security import audit, current_user, project_access, require, resource
from ..storage import storage


router = APIRouter(tags=["Public scientific discovery"])
CompoundKind = Literal["auto", "name", "cid", "chembl", "smiles", "inchi", "inchikey"]


class CompoundImport(StrictSchema):
    project_id: str
    identifier: str = Field(min_length=1, max_length=40)
    source: Literal["PubChem", "ChEMBL"]


class TargetImport(StrictSchema):
    project_id: str
    accession: str = Field(min_length=6, max_length=32)


class SequenceUpload(StrictSchema):
    fasta: str = Field(min_length=1, max_length=60000)
    source: str = Field(min_length=2, max_length=2000)


class StructureImport(StrictSchema):
    source: Literal["pdb", "alphafold"]
    identifier: str = Field(min_length=4, max_length=32)
    format: Literal["pdb", "cif"] = "cif"


@router.get("/discovery/compounds")
def search_compounds(query: str = Query(min_length=1, max_length=5000), kind: CompoundKind = "auto",
                     user: User = Depends(current_user)):
    with gateway() as client:
        return compound_search(client, query.strip(), kind)


@router.get("/discovery/targets")
def search_targets(query: str = Query(min_length=1, max_length=120), user: User = Depends(current_user)):
    with gateway() as client:
        return target_search(client, query.strip())


@router.post("/discovery/compounds", status_code=201)
def import_compound(body: CompoundImport, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project = project_access(db, user, body.project_id)
    with gateway() as client:
        result = compound_search(client, body.identifier, "cid" if body.source == "PubChem" else "chembl")
    records = result["items"]
    if not records and any(attempt["status"] == "unavailable" for attempt in result["attempts"]):
        raise HTTPException(503, "The source is currently unavailable. Try again when retrieval is restored.")
    if len(records) != 1 or not records[0].get("smiles") or not records[0].get("inchikey"):
        raise HTTPException(404, "The source did not resolve a unique compound with a structure and InChIKey.")
    record = records[0]
    profile = profile_smiles(record["smiles"])
    if profile.get("inchikey") and profile["inchikey"] != record["inchikey"]:
        raise HTTPException(422, "The source InChIKey does not match the locally parsed structure.")
    db.refresh(project, with_for_update=True)
    existing = db.scalar(scoped_query(db, Molecule, user, project.id).where(Molecule.inchikey == record["inchikey"]).order_by(Molecule.created_at))
    if existing:
        return {"molecule": serialize(existing), "reused": True}
    molecule = register_molecule(db, user, project.id, record["name"][:200], profile["smiles"], record["source_url"],
                                 record["identifier"], [record["source"]])
    version = current_molecule_version(db, molecule)
    molecule.inchikey = record["inchikey"]
    molecule.formula = record["formula"] or molecule.formula
    molecule.pubchem_cid = int(record["identifier"]) if body.source == "PubChem" else None
    if molecule.pubchem_cid and molecule.pubchem_cid > 2_147_483_647:
        raise HTTPException(422, "This PubChem CID exceeds the current registry's numeric identifier range.")
    molecule.status = "registered"
    molecule.validation_status = "chemical_identity_validated" if profile.get("inchikey") else "source_reported_identity"
    version.profile = {**version.profile, "inchikey": molecule.inchikey, "formula": molecule.formula, "source_identifier": record["identifier"]}
    version.validation_status = molecule.validation_status
    source = db.get(Provenance, molecule.provenance_id)
    source.validation_status = molecule.validation_status
    source.details = {"record": record, "identity_checked_locally": bool(profile.get("inchikey"))}
    source.license = "CC BY-SA 3.0 for ChEMBL data. Preserve attribution." if body.source == "ChEMBL" else "PubChem source terms vary by contributor."
    audit(db, user, "compound.source_imported", "molecule", molecule.id, {"source": body.source, "identifier": record["identifier"]}, project.id)
    db.commit()
    return {"molecule": serialize(molecule), "reused": False}


def save_sequence(db: Session, user: User, target: Target, text: str, source_url: str, accession: str | None = None) -> TargetSequence:
    label, sequence = fasta(text)
    content_hash = hashlib.sha256(sequence.encode()).hexdigest()
    db.refresh(target, with_for_update=True)
    existing = db.scalar(select(TargetSequence).where(TargetSequence.target_id == target.id, TargetSequence.content_hash == content_hash))
    if existing:
        return existing
    content = (f">{label}\n" + "\n".join(sequence[offset:offset + 80] for offset in range(0, len(sequence), 80)) + "\n").encode()
    stored = storage.put(db, user, content, f"{accession or 'target-sequence'}.fasta", target.project_id, "text/plain")
    status = "source_reported_sequence" if accession else "uploaded_sequence"
    prov = provenance(db, user, target.project_id, source_url, accession or label, status, target_version=target.version,
                      content_hash=stored.sha256, details={"sequence_sha256": content_hash, "parser": "nexus-fasta-1"})
    record = TargetSequence(organisation_id=user.organisation_id, project_id=target.project_id, target_id=target.id, accession=accession,
                            label=label, length=len(sequence), content_hash=content_hash, object_key=stored.key,
                            provenance_id=prov.id, validation_status=status)
    db.add(record)
    db.flush()
    audit(db, user, "target.sequence_registered", "target_sequence", record.id, {"target_id": target.id, "length": record.length}, target.project_id)
    return record


@router.post("/discovery/targets", status_code=201)
def import_target(body: TargetImport, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project = project_access(db, user, body.project_id)
    accession = body.accession.upper()
    if not ACCESSION.fullmatch(accession):
        raise HTTPException(422, "Enter a UniProt accession selected from the result list.")
    with gateway() as client:
        payload, checksum = source_json(client, f"{UNIPROT}/{accession}.json")
    if not payload or not payload.get("primaryAccession"):
        raise HTTPException(404, "UniProt did not return this accession.")
    record = uniprot_record(payload, checksum)
    db.refresh(project, with_for_update=True)
    target = db.scalar(scoped_query(db, Target, user, project.id).where(Target.uniprot_id == record["identifier"]).order_by(Target.created_at))
    reused = target is not None
    if target is None:
        source = provenance(db, user, project.id, record["source_url"], accession, "source_verified", content_hash=checksum,
                            target_version="1", license="UniProt CC BY 4.0. Preserve attribution.", details=record)
        target = Target(organisation_id=user.organisation_id, project_id=project.id, name=record["name"][:200],
                        symbol=record["symbol"][:64], organism=record["organism"][:200], uniprot_id=record["identifier"],
                        evidence=[{"type": "UniProt record", "source": record["source_url"], "pdb_ids": record["pdb_ids"]}],
                        provenance_id=source.id, validation_status="source_verified")
        db.add(target)
        db.flush()
        audit(db, user, "target.source_imported", "target", target.id, {"accession": accession}, project.id)
    value = (payload.get("sequence") or {}).get("value")
    sequence = save_sequence(db, user, target, f">{accession}\n{value}", record["source_url"], accession) if value else None
    db.commit()
    return {"target": serialize(target), "sequence": serialize(sequence) if sequence else None, "pdb_ids": record["pdb_ids"], "reused": reused}


@router.post("/targets/{target_id}/sequences", status_code=201)
def upload_sequence(target_id: str, body: SequenceUpload, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    target = resource(db, Target, target_id, user)
    sequence = save_sequence(db, user, target, body.fasta, body.source)
    db.commit()
    return serialize(sequence)


@router.post("/targets/{target_id}/public-structure", status_code=201)
def import_structure(target_id: str, body: StructureImport, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    target = resource(db, Target, target_id, user)
    identifier = body.identifier.upper()
    with gateway() as client:
        if body.source == "pdb":
            if not PDB_ID.fullmatch(identifier):
                raise HTTPException(422, "Enter a four-character RCSB PDB accession.")
            url = f"https://files.rcsb.org/download/{identifier}.{body.format}"
            source = f"https://www.rcsb.org/structure/{identifier}"
            status = "source_verified"
        else:
            if not ACCESSION.fullmatch(identifier) or identifier != target.uniprot_id:
                raise HTTPException(422, "Use the selected target's UniProt accession for AlphaFold retrieval.")
            metadata, _ = source_json(client, f"{ALPHAFOLD}/api/prediction/{identifier}")
            candidates = metadata if isinstance(metadata, list) else []
            if not candidates:
                raise HTTPException(404, "AlphaFold DB did not return a structure for this accession.")
            url = candidates[0].get("pdbUrl" if body.format == "pdb" else "cifUrl", "")
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.netloc != "alphafold.ebi.ac.uk" or not parsed.path.startswith("/files/"):
                raise HTTPException(502, "AlphaFold DB did not return a supported structure URL.")
            source, status = f"{ALPHAFOLD}/entry/{identifier}", "source_reported_predicted_structure"
        content = retrieve(client, url, limit=get_settings().max_upload_bytes)
    if not content:
        raise HTTPException(404, "The requested coordinate format was unavailable from the source.")
    protein = register_protein(db, user, target, content, f"{identifier}.{body.format}", body.format, source, identifier, status)
    db.commit()
    return serialize(protein)
