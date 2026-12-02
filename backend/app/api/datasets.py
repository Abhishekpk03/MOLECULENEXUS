import csv
import io
import json
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..config import get_settings
from ..database import get_db
from ..models import Dataset, DatasetArtifact, Experiment, ExperimentResult, MoleculeVersion, Target, User
from ..repository import provenance, scoped_query, serialize
from ..schemas import StrictSchema
from ..science.chembl import curate_target_activities
from ..science.datasets import COLUMNS, parse_dataset
from ..science.public_datasets import fetch_public_preset, list_public_presets
from ..security import audit, current_user, project_access, require, resource
from ..storage import storage


router = APIRouter(tags=["Dataset releases"])


class ObservationLink(StrictSchema):
    result_id: str
    observed_on: date


class ChEMBLCurationRequest(StrictSchema):
    project_id: str
    target_id: str | None = None
    uniprot_id: str | None = Field(default=None, min_length=6, max_length=32)
    target_chembl_id: str | None = Field(default=None, min_length=6, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    version: str | None = Field(default=None, min_length=1, max_length=64)
    standard_types: list[Literal["IC50", "Ki", "Kd"]] = Field(default_factory=lambda: ["IC50"])
    property_override: str | None = Field(default=None, min_length=1, max_length=100)
    unit: str = Field(default="dimensionless", min_length=1, max_length=64)
    split_method: Literal["temporal", "scaffold", "identity"] = "temporal"
    max_records: int = Field(default=500, ge=25, le=5000)


class PublicPresetImportRequest(StrictSchema):
    project_id: str
    preset_id: Literal["esol", "bbbp", "bace", "clintox", "tox21", "hiv"]
    target_id: str | None = None
    split_method: Literal["identity", "scaffold"] = "identity"
    max_rows: int | None = Field(default=None, ge=50, le=4900)


class DatasetReleaseRequest(StrictSchema):
    version: str = Field(min_length=1, max_length=64)
    license: str = Field(min_length=3, max_length=4000)
    merge_dataset_ids: list[str] = Field(default_factory=list, max_length=5)
    observations: list[ObservationLink] = Field(default_factory=list, max_length=100)


def dataset_response(db: Session, dataset: Dataset) -> dict:
    artifact = db.scalar(select(DatasetArtifact).where(DatasetArtifact.dataset_id == dataset.id))
    return {**serialize(dataset), "artifact": serialize(artifact) if artifact else None}


@router.get("/datasets")
def list_datasets(project_id: str, limit: int = Query(50, ge=1, le=100),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    datasets = db.scalars(scoped_query(db, Dataset, user, project_id).order_by(Dataset.created_at.desc()).limit(limit))
    return {"items": [dataset_response(db, item) for item in datasets]}


@router.post("/datasets/import", status_code=201)
async def import_dataset(project_id: str = Form(...), name: str = Form(..., min_length=2, max_length=200),
                         version: str = Form(..., min_length=1, max_length=64), source_url: str = Form(..., min_length=5, max_length=2000),
                         license: str = Form(..., min_length=3, max_length=4000),
                         split_method: Literal["temporal", "scaffold", "identity"] = Form("temporal"), target_id: str | None = Form(None),
                         file: UploadFile = File(...), user: User = Depends(require("models")), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    if target_id and resource(db, Target, target_id, user).project_id != project_id:
        raise HTTPException(422, "The dataset target must belong to this project.")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(422, "Upload an observation CSV.")
    content = await file.read(get_settings().max_upload_bytes + 1)
    if len(content) > get_settings().max_upload_bytes:
        raise HTTPException(413, "Dataset upload exceeds the configured size limit.")
    records, quality, split = await run_in_threadpool(parse_dataset, content, split_method)
    return persist_release(db, user, project_id, name, version, source_url, license, target_id,
                           file.filename, content, records, quality, split)


@router.post("/datasets/curate-chembl", status_code=201)
def curate_chembl_dataset(body: ChEMBLCurationRequest, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    uniprot = body.uniprot_id
    if body.target_id:
        target = resource(db, Target, body.target_id, user)
        if target.project_id != body.project_id:
            raise HTTPException(422, "The dataset target must belong to this project.")
        uniprot = uniprot or target.uniprot_id
    content, digest, meta = curate_target_activities(
        uniprot_id=uniprot,
        target_chembl_id=body.target_chembl_id,
        standard_types=tuple(body.standard_types),
        property_override=body.property_override,
        unit=body.unit,
        max_records=body.max_records,
    )
    records, quality, split = parse_dataset(content, body.split_method)
    dataset_name = body.name or f"ChEMBL {meta['target_chembl_id']} ({meta['target_name']})"[:200]
    dataset_version = body.version or f"chembl-{digest[:12]}"
    return persist_release(
        db, user, body.project_id, dataset_name, dataset_version,
        meta["source_url"], meta["license"], body.target_id,
        f"{meta['target_chembl_id'].lower()}-activities.csv", content, records, quality, split,
    )


@router.get("/datasets/public-presets")
def public_dataset_presets(user: User = Depends(current_user)):
    return {"items": list_public_presets()}


@router.post("/datasets/import-public", status_code=201)
async def import_public_preset(body: PublicPresetImportRequest, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    if body.target_id and resource(db, Target, body.target_id, user).project_id != body.project_id:
        raise HTTPException(422, "The dataset target must belong to this project.")
    content, digest, meta = await run_in_threadpool(fetch_public_preset, body.preset_id, max_rows=body.max_rows)
    records, quality, split = await run_in_threadpool(parse_dataset, content, body.split_method)
    return persist_release(
        db, user, body.project_id, meta["name"], f"{body.preset_id}-{digest[:12]}",
        meta["source_url"], meta["license"], body.target_id,
        f"{body.preset_id}.csv", content, records, quality, split,
    )


def persist_release(db, user, project_id, name, version, source_url, license, target_id,
                    filename, content, records, quality, split, *, parents=None, result_ids=None):
    # Serialize release registration for the same project, including duplicate checks.
    project = project_access(db, user, project_id)
    db.refresh(project, with_for_update=True)
    if db.scalar(scoped_query(db, Dataset, user, project_id).where(Dataset.name == name, Dataset.version == version)):
        raise HTTPException(409, "This project already contains that dataset release. Choose a new version.")
    raw = storage.put(db, user, content, filename, project_id, "text/csv")
    cleaned = storage.put(db, user, json.dumps(records, allow_nan=False, separators=(",", ":")).encode(),
                          "standardized-observations.json", project_id, "application/json")
    record = provenance(db, user, project_id, source_url, name, "user_supplied_dataset", dataset_version=version, content_hash=raw.sha256,
                        license=license, details={"cleaned_sha256": cleaned.sha256, "split": split, "target_id": target_id,
                                                  "parent_release_ids": parents or [], "qc_observation_ids": result_ids or []})
    dataset = Dataset(organisation_id=user.organisation_id, project_id=project_id, name=name, version=version,
                      source_url=source_url, license=license, record_count=len(records), status="registered",
                      validation_status="user_supplied_dataset", content_hash=raw.sha256, provenance_id=record.id)
    db.add(dataset)
    db.flush()
    artifact = DatasetArtifact(organisation_id=user.organisation_id, project_id=project_id, dataset_id=dataset.id,
                               raw_key=raw.key, records_key=cleaned.key, quality=quality, split=split,
                               processing={"schema": list(COLUMNS), "version": "observation-csv-1", "target_id": target_id,
                                           "parent_release_ids": parents or [], "qc_observation_ids": result_ids or [],
                                           "operations": ["validated CSV and finite values", "standardized identities where supported",
                                                          "removed exact duplicates", "assigned identity-disjoint partitions"]},
                               validation_status="user_supplied_dataset", provenance_id=record.id)
    db.add(artifact)
    audit(db, user, "dataset.imported", "dataset", dataset.id, {"version": version, "sha256": raw.sha256, "observations": len(records)}, project_id)
    db.commit()
    return {**serialize(dataset), "artifact": serialize(artifact)}


def matching_results(db, dataset, artifact):
    return select(ExperimentResult, Experiment, MoleculeVersion).join(Experiment, Experiment.id == ExperimentResult.experiment_id).join(
        MoleculeVersion, MoleculeVersion.id == Experiment.molecule_version_id).where(
        ExperimentResult.organisation_id == dataset.organisation_id, ExperimentResult.project_id == dataset.project_id,
        Experiment.target_id == artifact.processing.get("target_id"), ExperimentResult.quality_status == "accepted",
        ExperimentResult.validation_status == "experimental", MoleculeVersion.smiles.is_not(None))


def release_inputs(db, dataset):
    artifact = db.scalar(select(DatasetArtifact).where(DatasetArtifact.dataset_id == dataset.id))
    if not artifact:
        raise HTTPException(422, "Import scientific observations before deriving a release from this dataset.")
    return artifact


@router.get("/datasets/{dataset_id}/eligible-observations")
def eligible_observations(dataset_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    dataset = resource(db, Dataset, dataset_id, user)
    artifact = release_inputs(db, dataset)
    rows = db.execute(matching_results(db, dataset, artifact).order_by(ExperimentResult.created_at.desc()).limit(100))
    return {"items": [{"id": result.id, "experiment": experiment.name, "property": experiment.property, "unit": result.unit,
                       "replicate": result.replicate, "value": result.value} for result, experiment, _ in rows]}


@router.post("/datasets/{dataset_id}/releases", status_code=201)
def derive_release(dataset_id: str, body: DatasetReleaseRequest, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    dataset = resource(db, Dataset, dataset_id, user)
    base = release_inputs(db, dataset)
    if not (body.merge_dataset_ids or body.observations):
        raise HTTPException(422, "Select a dataset release to merge or QC-accepted observations to append.")
    target_id = base.processing.get("target_id")
    parent_ids = list(dict.fromkeys([dataset_id, *body.merge_dataset_ids]))
    records = []
    for parent_id in parent_ids:
        parent = resource(db, Dataset, parent_id, user)
        if parent.project_id != dataset.project_id:
            raise HTTPException(422, "Merge releases within the same project.")
        inputs = release_inputs(db, parent)
        if inputs.processing.get("target_id") != target_id:
            raise HTTPException(422, "Merged releases must share the target context.")
        records.extend(json.loads(storage.read(inputs.records_key)))
    requested = {item.result_id: item.observed_on for item in body.observations}
    eligible = {result.id: (result, experiment, version) for result, experiment, version in db.execute(
        matching_results(db, dataset, base).where(ExperimentResult.id.in_(requested)))}
    if set(requested) != set(eligible):
        raise HTTPException(422, "Select QC-accepted laboratory observations from this project and target context.")
    present = {row["source_identifier"] for row in records}
    for result_id, (result, experiment, version) in eligible.items():
        identifier = f"nexus-observation:{result_id}"
        if identifier in present:
            raise HTTPException(409, "The selected observation is already included in a parent release.")
        records.append({"smiles": version.smiles, "property": experiment.property, "value": result.value, "unit": result.unit,
                        "source_identifier": identifier, "observed_on": requested[result_id].isoformat(), "evidence_kind": "qc_accepted_laboratory"})
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=COLUMNS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(records)
    content = output.getvalue().encode()
    clean, quality, split = parse_dataset(content, base.split["method"], trusted_qc=True)
    return persist_release(db, user, dataset.project_id, dataset.name, body.version, dataset.source_url, body.license,
                           target_id, "derived-observations.csv", content, clean, quality, split,
                           parents=parent_ids, result_ids=list(requested))
