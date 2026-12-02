import hashlib
import json
from uuid import uuid4
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from ..config import get_settings
from ..database import get_db
from ..models import Assay, Conformer, Job, Molecule, MoleculeVersion, Pocket, Prediction, Protein, Provenance, Target, TargetSequence, User
from ..repository import current_molecule_version, provenance, scoped_query, serialize
from ..schemas import AssayCreate, MoleculeCreate, MoleculeModify, MoleculeUpdate, TargetCreate
from ..science.chemistry import RDKIT_AVAILABLE, RDKIT_STATUS, chemical_files, feature_version, parse_mol_coordinates, parse_pdb, profile_smiles, similarity, substructure
from ..science.structures import structure_coordinates, structure_summary
from ..security import audit, current_user, project_access, require, resource
from ..storage import storage


router = APIRouter(tags=["Molecular and target data"])


def store_structure(db: Session, user: User, molecule: Molecule, version: MoleculeVersion) -> None:
    if not version.smiles or not feature_version():
        return
    files = chemical_files(version.smiles)
    for extension, attribute, media_type in (("mol", "mol_key", "chemical/x-mdl-molfile"), ("sdf", "sdf_key", "chemical/x-mdl-sdfile"), ("svg", "svg_key", "image/svg+xml")):
        stored = storage.put(db, user, files[extension], f"{molecule.registry_id}-v{version.version}.{extension}", molecule.project_id, media_type)
        setattr(version, attribute, stored.key)


def register_molecule(db: Session, user: User, project_id: str, name: str, smiles: str | None, source: str, source_identifier: str, tags: list[str], mol_bytes: bytes | None = None, filename: str = "molecule.mol") -> Molecule:
    project = project_access(db, user, project_id)
    profile = profile_smiles(smiles) if smiles else {"validation_status": "coordinate_file_parsed", "descriptors": {}}
    prov = provenance(db, user, project_id, source, source_identifier, profile["validation_status"], molecule_version="1", workflow_version=project.workflow_version,
                      content_hash=hashlib.sha256(mol_bytes).hexdigest() if mol_bytes else hashlib.sha256((smiles or "").encode()).hexdigest())
    molecule = Molecule(organisation_id=user.organisation_id, project_id=project_id, registry_id=f"MLX-{uuid4().hex[:8].upper()}", name=name,
                        smiles=profile.get("smiles"), inchikey=profile.get("inchikey"), formula=profile.get("formula"), molecular_weight=profile.get("molecular_weight"),
                        scaffold=profile.get("scaffold"), descriptors=profile.get("descriptors", {}), tags=tags, source_url=source,
                        provenance_id=prov.id, validation_status=profile["validation_status"], status="registered" if profile["validation_status"] == "chemical_identity_validated" else "awaiting_structure_validation")
    db.add(molecule)
    db.flush()
    version = MoleculeVersion(organisation_id=user.organisation_id, project_id=project_id, molecule_id=molecule.id, version=1,
                              smiles=molecule.smiles, author_id=user.id, provenance_id=prov.id, validation_status=profile["validation_status"], profile=profile)
    db.add(version)
    db.flush()
    if mol_bytes:
        parsed = parse_mol_coordinates(mol_bytes.decode("utf-8-sig"))
        stored = storage.put(db, user, mol_bytes, filename, project_id, "chemical/x-mdl-sdfile" if filename.lower().endswith(".sdf") else "chemical/x-mdl-molfile")
        if filename.lower().endswith(".sdf"):
            version.sdf_key = stored.key
        else:
            version.mol_key = stored.key
            sdf_bytes = mol_bytes.rstrip(b"\r\n") + b"\n$$$$\n"
            version.sdf_key = storage.put(db, user, sdf_bytes, f"{molecule.registry_id}.sdf", project_id, "chemical/x-mdl-sdfile").key
        if parsed["dimension"] == "3D":
            db.add(Conformer(organisation_id=user.organisation_id, project_id=project_id, molecule_version_id=version.id, object_key=stored.key,
                             method="User-uploaded coordinates. Source and computational method require review.", provenance_id=prov.id, validation_status="unvalidated_uploaded_coordinates"))
    store_structure(db, user, molecule, version)
    audit(db, user, "molecule.registered", "molecule", molecule.id, {"registry_id": molecule.registry_id, "validation_status": molecule.validation_status}, project_id)
    return molecule


@router.get("/targets")
def targets(q: str = "", project_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = scoped_query(db, Target, user, project_id)
    if q:
        query = query.where(or_(Target.name.ilike(f"%{q}%"), Target.symbol.ilike(f"%{q}%"), Target.family.ilike(f"%{q}%")))
    items = []
    for target in db.scalars(query.order_by(Target.name).limit(100)):
        item = serialize(target)
        item["proteins"] = [serialize(protein) for protein in db.scalars(select(Protein).where(Protein.target_id == target.id))]
        items.append(item)
    return {"items": items, "total": len(items)}


@router.post("/targets", status_code=201)
def create_target(body: TargetCreate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    prov = provenance(db, user, body.project_id, body.source_url, body.symbol, "user_entered", target_version="1")
    target = Target(**body.model_dump(exclude={"source_url"}), organisation_id=user.organisation_id, provenance_id=prov.id, validation_status="user_entered")
    db.add(target)
    db.flush()
    audit(db, user, "target.created", "target", target.id, {"symbol": target.symbol}, body.project_id)
    db.commit()
    return serialize(target)


@router.get("/targets/{target_id}")
def get_target(target_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    target = resource(db, Target, target_id, user)
    result = serialize(target)
    proteins = list(db.scalars(select(Protein).where(Protein.target_id == target.id)))
    result["proteins"] = [serialize(protein) for protein in proteins]
    result["pockets"] = [serialize(pocket) for pocket in db.scalars(select(Pocket).where(Pocket.protein_id.in_([protein.id for protein in proteins])))]
    result["assays"] = [serialize(assay) for assay in db.scalars(select(Assay).where(Assay.target_id == target.id).limit(100))]
    result["sequences"] = [serialize(sequence) for sequence in db.scalars(select(TargetSequence).where(TargetSequence.target_id == target.id).order_by(TargetSequence.created_at.desc()))]
    result["provenance"] = serialize(db.get(Provenance, target.provenance_id)) if target.provenance_id else None
    return result


@router.post("/targets/{target_id}/structures", status_code=201)
async def upload_protein(target_id: str, file: UploadFile = File(...), source_url: str = Form("user-upload"), user: User = Depends(require("write")), db: Session = Depends(get_db)):
    target = resource(db, Target, target_id, user)
    if not file.filename or not file.filename.lower().endswith((".pdb", ".cif", ".mmcif")):
        raise HTTPException(422, "Upload a PDB or mmCIF atomic-coordinate file.")
    content = await file.read(get_settings().max_upload_bytes + 1)
    if len(content) > get_settings().max_upload_bytes:
        raise HTTPException(413, "The upload is too large.")
    format = "pdb" if file.filename.lower().endswith(".pdb") else "cif"
    protein = register_protein(db, user, target, content, file.filename, format, source_url)
    db.commit()
    return serialize(protein)


def register_protein(db: Session, user: User, target: Target, content: bytes, filename: str, format: str, source_url: str,
                     accession: str | None = None, status: str = "coordinate_file_parsed") -> Protein:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "Protein files must be UTF-8 text.")
    parsed = structure_coordinates(text, format)
    stored = storage.put(db, user, content, filename, target.project_id, "chemical/x-pdb" if format == "pdb" else "chemical/x-mmcif")
    db.refresh(target, with_for_update=True)
    existing = db.scalar(select(Protein).where(Protein.target_id == target.id, Protein.object_key == stored.key))
    if existing:
        return existing
    prov = provenance(db, user, target.project_id, source_url, accession or filename, status, target_version=target.version,
                      content_hash=stored.sha256, details=structure_summary(parsed))
    protein = Protein(organisation_id=user.organisation_id, project_id=target.project_id, target_id=target.id, name=filename[:200], object_key=stored.key,
                      format=format, pdb_id=accession if len(accession or "") == 4 else None,
                      atom_count=parsed["atom_count"], chain_ids=parsed["chain_ids"], status="connected", provenance_id=prov.id, validation_status=status)
    db.add(protein)
    db.flush()
    audit(db, user, "protein.uploaded", "protein", protein.id, {"atoms": protein.atom_count, "sha256": stored.sha256}, target.project_id)
    return protein


@router.get("/proteins/{protein_id}/structure")
def protein_structure(protein_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    protein = resource(db, Protein, protein_id, user)
    if not protein.object_key:
        return {"status": "unavailable", "message": "Atomic coordinates have not been imported.", "protein": serialize(protein)}
    content = storage.read(protein.object_key).decode("utf-8-sig")
    coordinates = structure_coordinates(content, protein.format)
    return {"status": "connected", "format": protein.format, "content": content, "coordinates": coordinates,
            "summary": structure_summary(coordinates), "protein": serialize(protein)}


@router.get("/molecules")
def molecules(q: str = "", project_id: str | None = None, tag: str | None = None, status: str | None = None,
              scaffold: str | None = None, min_weight: float | None = None, max_weight: float | None = None,
              similarity_smiles: str | None = None, similarity_threshold: float = Query(0.7, ge=0, le=1), substructure_smarts: str | None = None,
              sort: str = "name", page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = scoped_query(db, Molecule, user, project_id)
    if q:
        query = query.where(or_(Molecule.name.ilike(f"%{q}%"), Molecule.registry_id.ilike(f"%{q}%"), Molecule.smiles.ilike(f"%{q}%")))
    if status:
        query = query.where(Molecule.status == status)
    if scaffold:
        query = query.where(Molecule.scaffold == scaffold)
    if min_weight is not None:
        query = query.where(Molecule.molecular_weight >= min_weight)
    if max_weight is not None:
        query = query.where(Molecule.molecular_weight <= max_weight)
    order = {"name": Molecule.name, "weight": Molecule.molecular_weight, "recent": Molecule.created_at.desc()}.get(sort, Molecule.name)
    if not (tag or similarity_smiles or substructure_smarts):
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        records = list(db.scalars(query.order_by(order, Molecule.id).offset((page - 1) * limit).limit(limit)))
        items = []
        for molecule in records:
            item = serialize(molecule)
            item["similarity"] = None
            item["svg_key"] = current_molecule_version(db, molecule).svg_key
            items.append(item)
        return {"items": items, "total": total, "page": page, "limit": limit, "rdkit_available": RDKIT_AVAILABLE}
    records = list(db.scalars(query.order_by(order, Molecule.id)))
    if tag:
        records = [molecule for molecule in records if tag in molecule.tags]
    similarity_scores = {}
    if similarity_smiles or substructure_smarts:
        if not feature_version():
            raise HTTPException(503, RDKIT_STATUS)
        filtered = []
        for molecule in records:
            if not molecule.smiles:
                continue
            if similarity_smiles:
                score = similarity(molecule.smiles, similarity_smiles)
                if score < similarity_threshold:
                    continue
                similarity_scores[molecule.id] = score
            if substructure_smarts and not substructure(molecule.smiles, substructure_smarts):
                continue
            filtered.append(molecule)
        records = filtered
    total = len(records)
    items = []
    for molecule in records[(page - 1) * limit:page * limit]:
        item = serialize(molecule)
        item["similarity"] = similarity_scores.get(molecule.id)
        version = current_molecule_version(db, molecule)
        item["svg_key"] = version.svg_key
        items.append(item)
    return {"items": items, "total": total, "page": page, "limit": limit, "rdkit_available": RDKIT_AVAILABLE}


@router.post("/molecules", status_code=201)
def create_molecule(body: MoleculeCreate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    molecule = register_molecule(db, user, body.project_id, body.name, body.smiles, body.source_url, body.source_identifier, body.tags)
    db.commit()
    return serialize(molecule)


@router.post("/molecules/upload", status_code=201)
async def upload_molecules(project_id: str = Form(...), source_url: str = Form("user-upload"), coordinate_kind: str = Form("conformer"), protein_id: str | None = Form(None),
                           file: UploadFile = File(...), user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    if coordinate_kind not in {"conformer", "docking_pose"}:
        raise HTTPException(422, "Coordinate kind must be conformer or docking_pose.")
    if coordinate_kind == "docking_pose":
        protein = resource(db, Protein, protein_id or "", user)
        if protein.project_id != project_id or not protein.object_key:
            raise HTTPException(422, "An imported protein coordinate file from the same project is required for a docking pose.")
    filename = file.filename or ""
    extension = filename.rsplit(".", 1)[-1].lower()
    if extension not in {"sdf", "mol", "smi", "smiles", "txt"}:
        raise HTTPException(422, "Supported molecular files are SDF, MOL and SMILES text.")
    content = await file.read(get_settings().max_upload_bytes + 1)
    if len(content) > get_settings().max_upload_bytes:
        raise HTTPException(413, "The upload is too large.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "Molecular files must be UTF-8 text.")
    inputs = []
    if extension in {"sdf", "mol"}:
        records = []
        for index, record in enumerate(text.split("$$$$")):
            if not record.strip():
                continue
            if index > 0:
                record = record.removeprefix("\r\n").removeprefix("\n")
            records.append(record)
        if len(records) > get_settings().max_molecules_per_upload:
            raise HTTPException(422, "The upload contains too many molecular records.")
        for record in records:
            parse_mol_coordinates(record)
            smiles = None
            if RDKIT_AVAILABLE:
                from rdkit import Chem
                molecular_object = Chem.MolFromMolBlock(record, sanitize=True, removeHs=False)
                if molecular_object is None:
                    raise HTTPException(422, "RDKit rejected a molecular record. The complete upload was rolled back.")
                smiles = Chem.MolToSmiles(Chem.RemoveHs(molecular_object), isomericSmiles=True)
            molecular_bytes = record.encode()
            if extension == "sdf":
                molecular_bytes = molecular_bytes.rstrip(b"\r\n") + b"\n$$$$\n"
            inputs.append((record.splitlines()[0].strip() or filename, smiles, molecular_bytes))
    else:
        records = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
        if len(records) > get_settings().max_molecules_per_upload:
            raise HTTPException(422, "The upload contains too many molecular records.")
        for line in records:
            fields = line.split(maxsplit=1)
            profile_smiles(fields[0])
            inputs.append((fields[1] if len(fields) > 1 else filename, fields[0], None))
    if not inputs:
        raise HTTPException(422, "The file contains no molecular records.")
    molecules = [register_molecule(db, user, project_id, name, smiles, source_url, filename, ["Imported"], mol_bytes, filename) for name, smiles, mol_bytes in inputs]
    if coordinate_kind == "docking_pose":
        for molecule in molecules:
            molecular_version = current_molecule_version(db, molecule)
            conformer = db.scalar(select(Conformer).where(Conformer.molecule_version_id == molecular_version.id))
            if conformer is None:
                raise HTTPException(422, "Docking poses require a 3D coordinate file.")
            conformer.protein_id, conformer.is_docking_pose = protein_id, True
            conformer.method = "User-uploaded docking pose. Coordinate alignment and docking method require scientific review."
            conformer.validation_status = "unvalidated_uploaded_docking_pose"
    db.commit()
    return {"items": [serialize(molecule) for molecule in molecules], "total": len(molecules), "status": "success", "message": "Molecular records imported with source provenance."}


@router.get("/molecules/{molecule_id}")
def molecule_detail(molecule_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if molecule_id.startswith("MLX-"):
        molecule = db.scalar(scoped_query(db, Molecule, user).where(Molecule.registry_id == molecule_id))
        if molecule is None:
            raise HTTPException(404, "Molecule not found.")
    else:
        molecule = resource(db, Molecule, molecule_id, user)
    result = serialize(molecule)
    versions = list(db.scalars(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id).order_by(MoleculeVersion.version.desc())))
    result["versions"] = [serialize(version) for version in versions]
    result["conformers"] = [serialize(conformer) for conformer in db.scalars(select(Conformer).where(Conformer.molecule_version_id.in_([version.id for version in versions])))]
    result["predictions"] = [serialize(prediction) for prediction in db.scalars(select(Prediction).where(Prediction.molecule_id == molecule.id).order_by(Prediction.created_at.desc()))]
    result["assays"] = [serialize(assay) for assay in db.scalars(select(Assay).where(Assay.molecule_id == molecule.id))]
    result["provenance"] = serialize(db.get(Provenance, molecule.provenance_id)) if molecule.provenance_id else None
    return result


@router.patch("/molecules/{molecule_id}")
def update_molecule(molecule_id: str, body: MoleculeUpdate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    molecule = resource(db, Molecule, molecule_id, user)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(molecule, key, value)
    audit(db, user, "molecule.updated", "molecule", molecule.id, body.model_dump(exclude_none=True), molecule.project_id)
    db.commit()
    return serialize(molecule)


@router.post("/molecules/{molecule_id}/versions", status_code=201)
def modify_molecule(molecule_id: str, body: MoleculeModify, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    molecule = resource(db, Molecule, molecule_id, user)
    db.refresh(molecule, with_for_update=True)
    parent_number = body.base_version or molecule.current_version
    parent = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == parent_number))
    if parent is None:
        raise HTTPException(404, "The molecular version to modify was not found.")
    profile = profile_smiles(body.smiles)
    if profile.get("smiles") != molecule.smiles:
        molecule.pubchem_cid = None
        molecule.source_url = "Human-guided molecular modification"
    new_version = molecule.current_version + 1
    prov = provenance(db, user, molecule.project_id, "human-guided molecular modification", molecule.registry_id, profile["validation_status"],
                      molecule_version=str(new_version), details={"reason": body.reason, "parent_version": parent.version, "parent_version_id": parent.id})
    for key in ("smiles", "inchikey", "formula", "molecular_weight", "scaffold", "descriptors"):
        setattr(molecule, key, profile.get(key, {} if key == "descriptors" else None))
    molecule.current_version, molecule.provenance_id, molecule.validation_status = new_version, prov.id, profile["validation_status"]
    molecule.status = "registered" if profile["validation_status"] == "chemical_identity_validated" else "awaiting_structure_validation"
    version = MoleculeVersion(organisation_id=user.organisation_id, project_id=molecule.project_id, molecule_id=molecule.id, version=new_version,
                              smiles=molecule.smiles, reason=body.reason, author_id=user.id, provenance_id=prov.id, validation_status=profile["validation_status"], profile=profile)
    db.add(version)
    db.flush()
    store_structure(db, user, molecule, version)
    audit(db, user, "molecule.version_created", "molecule", molecule.id, {"version": new_version, "reason": body.reason}, molecule.project_id)
    db.commit()
    return serialize(version)


@router.get("/molecules/{molecule_id}/structure")
def molecule_structure(molecule_id: str, version: int | None = None, conformer_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    molecule = resource(db, Molecule, molecule_id, user)
    molecular_version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == (version or molecule.current_version)))
    if molecular_version is None:
        raise HTTPException(404, "Molecule version not found.")
    if conformer_id:
        conformer = resource(db, Conformer, conformer_id, user)
        if conformer.molecule_version_id != molecular_version.id:
            raise HTTPException(422, "The conformer belongs to a different molecule version.")
    else:
        conformer = db.scalar(select(Conformer).where(Conformer.molecule_version_id == molecular_version.id).order_by(Conformer.created_at.desc()))
    key = conformer.object_key if conformer else molecular_version.sdf_key or molecular_version.mol_key
    if not key:
        return {"status": "unavailable", "message": "No molecular coordinate file is available. Import a source file or generate a validated conformer.", "smiles": molecular_version.smiles, "version": molecular_version.version}
    content_bytes = storage.read(key)
    content = content_bytes.decode("utf-8-sig")
    return {"status": "connected", "format": "sdf" if "$$$$" in content else "mol", "content": content, "coordinates": parse_mol_coordinates(content),
            "method": conformer.method if conformer else "2D molecular coordinate file", "is_docking_pose": conformer.is_docking_pose if conformer else False, "version": molecular_version.version,
            "svg_key": molecular_version.svg_key, "protein_id": conformer.protein_id if conformer else None, "coordinate_sha256": hashlib.sha256(content_bytes).hexdigest()}


@router.get("/molecules/{molecule_id}/graphics")
def graphical_evidence(molecule_id: str, version: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    molecule = resource(db, Molecule, molecule_id, user)
    molecular_version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == (version or molecule.current_version)))
    if molecular_version is None:
        raise HTTPException(404, "Molecular version not found.")
    overlays, interactions = [], []
    for job in db.scalars(scoped_query(db, Job, user, molecule.project_id).where(Job.status == "completed").order_by(Job.created_at.desc()).limit(100)):
        if job.input.get("molecule_version_id") != molecular_version.id or not job.output or job.output.get("status") != "completed":
            continue
        data = job.output.get("data", {})
        for overlay in data.get("atom_overlays", []):
            if overlay.get("kind") in {"uncertainty", "model_disagreement"} and overlay.get("coordinate_sha256") and overlay.get("method") and overlay.get("unit") and isinstance(overlay.get("values"), dict):
                overlays.append({**overlay, "job_id": job.id, "provenance_id": job.provenance_id, "validation_status": "computational_annotation"})
        for interaction in data.get("interactions", []):
            if interaction.get("kind") in {"hydrogen_bond", "hydrophobic_contact"} and interaction.get("method") and interaction.get("coordinate_sha256"):
                interactions.append({**interaction, "job_id": job.id, "validation_status": "computational_annotation"})
    return {"status": "connected" if overlays or interactions else "unavailable", "overlays": overlays, "interactions": interactions,
            "message": "Per-atom annotations require a source method, a coordinate-file hash and an aligned protein–ligand frame. Missing annotations remain unavailable."}


@router.get("/provenance/{provenance_id}")
def get_provenance(provenance_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return serialize(resource(db, Provenance, provenance_id, user))


@router.post("/assays", status_code=201)
def register_assay(body: AssayCreate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    molecule = resource(db, Molecule, body.molecule_id, user)
    target = resource(db, Target, body.target_id, user) if body.target_id else None
    if molecule.project_id != body.project_id or (target and target.project_id != body.project_id):
        raise HTTPException(422, "Assay inputs must share a project.")
    version = current_molecule_version(db, molecule)
    prov = provenance(db, user, body.project_id, body.source_url, body.source_id, body.evidence_kind, molecule_version=str(version.version),
                      target_version=target.version if target else None, details={"conditions": body.conditions, "relation": body.relation})
    assay = Assay(**body.model_dump(exclude={"source_url", "evidence_kind"}), organisation_id=user.organisation_id, molecule_version_id=version.id,
                  provenance_id=prov.id, validation_status="user_submitted_experimental" if body.evidence_kind == "experimental" else "development_fixture")
    db.add(assay); db.flush()
    audit(db, user, "assay.registered", "assay", assay.id, {"property": body.property, "source": body.source_id, "evidence_kind": body.evidence_kind}, body.project_id)
    db.commit()
    return serialize(assay)
