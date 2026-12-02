import hashlib

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .intelligence import enqueue
from .molecular import register_molecule
from ..database import get_db
from ..models import Job, Molecule, Pocket, Protein, Provenance, Target, User
from ..repository import current_molecule_version, provenance, scoped_query, serialize
from ..schemas import JobCreate, StrictSchema
from ..science.chemistry import RDKIT_STATUS, feature_version
from ..science.structures import ligand_contacts, structure_coordinates
from ..science.virtual import TRANSFORMS
from ..security import audit, current_user, require, resource
from ..storage import storage


router = APIRouter(tags=["Virtual experiments and evaluation"])


class PocketRequest(StrictSchema):
    chain: str = Field(min_length=1, max_length=16)
    residue_number: int
    insertion: str = Field(default="", max_length=5)
    ligand_name: str = Field(min_length=1, max_length=16)
    radius_angstrom: float = Field(default=5, ge=3, le=8)


class SaveProduct(StrictSchema):
    confirmed: bool
    name: str = Field(min_length=1, max_length=200)


class EvaluationRequest(StrictSchema):
    project_id: str
    molecule_id: str
    molecule_version: int | None = Field(default=None, ge=1)
    target_id: str | None = None
    pocket_id: str | None = None
    services: list[str] = Field(min_length=1, max_length=9)
    idempotency_key: str = Field(min_length=8, max_length=100)


EVALUATION_SERVICES = {"descriptors", "activity", "binding", "selectivity", "admet", "toxicity", "synthesis", "solubility", "docking"}


@router.get("/virtual-chemistry/templates")
def templates(user: User = Depends(current_user)):
    engine = feature_version()
    return {"items": [{"id": key, "name": rule[0], "version": "1"} for key, rule in TRANSFORMS.items()],
            "available": bool(engine), "detail": f"RDKit engine {engine} ready." if engine else RDKIT_STATUS}


@router.post("/virtual-chemistry/{job_id}/products/{index}", status_code=201)
def save_product(job_id: str, index: int, body: SaveProduct, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    job = resource(db, Job, job_id, user)
    if not body.confirmed:
        raise HTTPException(422, "Confirm saving the derived product to the project.")
    if job.kind != "structure_transform" or job.status != "completed" or not job.output or job.output["status"] != "completed":
        raise HTTPException(409, "A completed transformation with valid products is required.")
    products = job.output["data"]["products"]
    if index < 0 or index >= len(products):
        raise HTTPException(404, "Product was not found in this experiment.")
    product = products[index]
    db.refresh(job, with_for_update=True)
    identifier = f"{job.id}:{index}"
    existing = db.scalar(scoped_query(db, Molecule, user, job.project_id).join(Provenance, Molecule.provenance_id == Provenance.id)
                         .where(Provenance.source == "MolecuLens virtual chemistry", Provenance.source_identifier == identifier))
    if existing:
        return serialize(existing)
    molecule = register_molecule(db, user, job.project_id, body.name, product["smiles"],
                                 "MolecuLens virtual chemistry", identifier, ["virtual product"])
    version = current_molecule_version(db, molecule)
    prov = db.get(Provenance, version.provenance_id)
    prov.validation_status = "derived_virtual_product"
    prov.model_version = job.output["data"]["software"]
    prov.details = {"job_id": job.id, "reactant_version_id": job.input["molecule_version_id"],
                    "template": job.output["data"]["template"], "template_version": job.output["data"]["template_version"],
                    "evidence_kind": "simulation", "atom_mapping": product["atom_mapping"]}
    molecule.validation_status = version.validation_status = "derived_virtual_product"
    audit(db, user, "virtual_product.saved", "molecule", molecule.id, {"job_id": job.id, "product_index": index}, job.project_id)
    db.commit()
    return serialize(molecule)


@router.post("/proteins/{protein_id}/pockets", status_code=201)
def define_pocket(protein_id: str, body: PocketRequest, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    protein = resource(db, Protein, protein_id, user)
    if not protein.object_key:
        raise HTTPException(422, "Import an atomic coordinate file before identifying ligand contact residues.")
    raw = storage.read(protein.object_key)
    geometry = ligand_contacts(structure_coordinates(raw.decode("utf-8-sig"), protein.format),
                               (body.chain, body.residue_number, body.insertion, body.ligand_name), body.radius_angstrom)
    target = db.get(Target, protein.target_id)
    source = provenance(db, user, protein.project_id, "MolecuLens coordinate geometry", protein.id, "derived_geometry",
                        target_version=target.version, content_hash=hashlib.sha256(raw).hexdigest(),
                        model_version="ligand-heavy-atom-neighborhood-1", details=body.model_dump())
    pocket = Pocket(organisation_id=user.organisation_id, project_id=protein.project_id, protein_id=protein.id,
                    name=f"{body.ligand_name} · chain {body.chain} · {body.radius_angstrom:g} Å", residues=geometry["residues"],
                    center=geometry["center"], method="Ligand-to-residue heavy-atom distances", confidence=None,
                    provenance_id=source.id, validation_status="derived_geometry")
    db.add(pocket)
    db.flush()
    audit(db, user, "pocket.derived", "pocket", pocket.id, {"protein_id": protein.id, "residue_count": len(pocket.residues)}, protein.project_id)
    db.commit()
    return serialize(pocket)


@router.post("/evaluations", status_code=202)
def queue_evaluation(body: EvaluationRequest, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    services = list(dict.fromkeys(body.services))
    if set(services) - EVALUATION_SERVICES:
        raise HTTPException(422, "Choose services from the molecular evaluation workflow.")
    jobs = []
    for service in services:
        jobs.append(enqueue(JobCreate(kind=service, project_id=body.project_id, molecule_id=body.molecule_id,
                                     molecule_version=body.molecule_version, target_id=body.target_id,
                                     pocket_id=body.pocket_id if service == "docking" else None,
                                     idempotency_key=f"evaluation:{body.idempotency_key}:{service}"), user, db))
    db.commit()
    return {"jobs": [serialize(job) for job in jobs]}
