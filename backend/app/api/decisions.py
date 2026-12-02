from uuid import uuid4
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..jobs import candidate_evidence
from ..models import Approval, Assay, Candidate, Experiment, ExperimentResult, FeedbackEvent, Molecule, MoleculeVersion, Prediction, Reaction, RetrosyntheticRoute, Target, User
from ..repository import current_molecule_version, provenance, scoped_query, serialize
from ..schemas import ApprovalRequest, CandidateCreate, ExperimentCreate, ExperimentState, FeedbackReview, QCRequest, ReactionCreate, ResultCreate
from ..science.chemistry import profile_smiles
from ..science.selection import compare_observation
from ..security import audit, current_user, digest, project_access, require, resource


router = APIRouter(tags=["Candidate decisions and experimental feedback"])


@router.get("/candidates")
def candidates(project_id: str | None = None, status: str | None = None, category: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = scoped_query(db, Candidate, user, project_id)
    if status:
        query = query.where(Candidate.status == status)
    if category:
        query = query.where(Candidate.category == category)
    items = []
    for candidate in db.scalars(query.order_by(Candidate.created_at.desc()).limit(500)):
        item = serialize(candidate)
        item["molecule"] = serialize(db.get(Molecule, candidate.molecule_id))
        item["version"] = serialize(db.get(MoleculeVersion, candidate.molecule_version_id))
        item["predictions"] = [serialize(prediction) for prediction in db.scalars(select(Prediction).where(Prediction.molecule_version_id == candidate.molecule_version_id).order_by(Prediction.created_at.desc()))]
        item["assays"] = [serialize(assay) for assay in db.scalars(select(Assay).where(Assay.molecule_version_id == candidate.molecule_version_id).order_by(Assay.created_at.desc()))]
        items.append(item)
    return {"items": items, "total": len(items), "evidence": candidate_evidence(db, user, project_id) if project_id else []}


@router.post("/candidates", status_code=201)
def add_candidate(body: CandidateCreate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    molecule = resource(db, Molecule, body.molecule_id, user)
    if molecule.project_id != body.project_id:
        raise HTTPException(422, "The molecule belongs to a different project.")
    version = current_molecule_version(db, molecule)
    if body.molecule_version is not None:
        version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == body.molecule_version))
        if version is None:
            raise HTTPException(404, "Molecular version not found.")
    existing = db.scalar(select(Candidate).where(Candidate.project_id == body.project_id, Candidate.molecule_version_id == version.id))
    if existing:
        return serialize(existing)
    prov = provenance(db, user, body.project_id, "Human-guided candidate review", molecule.registry_id, "review_required", molecule_version=str(version.version), details={"reason": body.scientific_reason})
    candidate = Candidate(**body.model_dump(exclude={"molecule_version"}), organisation_id=user.organisation_id, molecule_version_id=version.id, provenance_id=prov.id, validation_status="review_required")
    db.add(candidate)
    db.flush()
    audit(db, user, "candidate.shortlisted", "candidate", candidate.id, {"molecule_id": molecule.id, "version": version.version, "category": body.category}, body.project_id)
    if molecule.current_version == version.version:
        molecule.status = "review"
    db.commit()
    return serialize(candidate)


def record_approval(db: Session, user: User, kind: str, item, body: ApprovalRequest) -> Approval:
    if not body.confirmed:
        raise HTTPException(422, "Explicit human confirmation is required.")
    prov = provenance(db, user, item.project_id, "Human review", item.id, "human_reviewed", details={"decision": body.decision, "reason": body.reason})
    signature = digest(f"{kind}|{item.id}|{body.decision}|{body.reason}|{user.id}|{prov.created_at.isoformat()}")
    approval = Approval(organisation_id=user.organisation_id, project_id=item.project_id, resource_type=kind, resource_id=item.id,
                        decision=body.decision, reason=body.reason, reviewer_id=user.id, signature=signature, provenance_id=prov.id, validation_status="human_reviewed")
    db.add(approval)
    db.flush()
    audit(db, user, f"{kind}.{body.decision}", kind, item.id, {"approval_id": approval.id, "reason": body.reason, "signature": signature}, item.project_id)
    return approval


@router.post("/candidates/{candidate_id}/approval")
def approve_candidate(candidate_id: str, body: ApprovalRequest, user: User = Depends(require("approve")), db: Session = Depends(get_db)):
    candidate = resource(db, Candidate, candidate_id, user)
    db.scalar(select(Candidate).where(Candidate.id == candidate.id).with_for_update())
    if candidate.status != "review":
        raise HTTPException(409, "This candidate already has a review decision.")
    approval = record_approval(db, user, "candidate", candidate, body)
    candidate.status, candidate.approved_by = body.decision, user.id if body.decision == "approved" else None
    db.commit()
    return {"candidate": serialize(candidate), "approval": serialize(approval), "message": "Human review recorded. Experimental protocols require their own approval."}


@router.get("/experiments")
def experiments(project_id: str | None = None, status: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = scoped_query(db, Experiment, user, project_id)
    if status:
        query = query.where(Experiment.status == status)
    items = []
    for experiment in db.scalars(query.order_by(Experiment.created_at.desc()).limit(500)):
        item = serialize(experiment)
        item["molecule"] = serialize(db.get(Molecule, experiment.molecule_id))
        item["prediction"] = serialize(db.get(Prediction, experiment.prediction_id)) if experiment.prediction_id else None
        item["results"] = [serialize(result) for result in db.scalars(select(ExperimentResult).where(ExperimentResult.experiment_id == experiment.id))]
        item["approvals"] = [serialize(approval) for approval in db.scalars(select(Approval).where(Approval.resource_type == "experiment", Approval.resource_id == experiment.id))]
        items.append(item)
    return {"items": items, "total": len(items)}


@router.post("/experiments", status_code=201)
def propose_experiment(body: ExperimentCreate, user: User = Depends(require("propose")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    molecule = resource(db, Molecule, body.molecule_id, user)
    if molecule.project_id != body.project_id:
        raise HTTPException(422, "The molecule belongs to a different project.")
    version = current_molecule_version(db, molecule)
    if body.molecule_version is not None:
        version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id,
                                                         MoleculeVersion.version == body.molecule_version))
        if not version:
            raise HTTPException(404, "Molecular version not found.")
    if body.candidate_id:
        candidate = resource(db, Candidate, body.candidate_id, user)
        if candidate.project_id != body.project_id or candidate.molecule_id != molecule.id:
            raise HTTPException(422, "The candidate does not match this molecular input.")
        version = db.get(MoleculeVersion, candidate.molecule_version_id)
    target = resource(db, Target, body.target_id, user) if body.target_id else None
    if target and target.project_id != body.project_id:
        raise HTTPException(422, "The target belongs to a different project.")
    if body.prediction_id:
        prediction = resource(db, Prediction, body.prediction_id, user)
        if prediction.molecule_id != molecule.id or prediction.value is None or prediction.status != "completed":
            raise HTTPException(422, "Pin a completed numeric prediction for this molecular input.")
        if not body.candidate_id and body.molecule_version is None:
            version = db.get(MoleculeVersion, prediction.molecule_version_id)
        if prediction.molecule_version_id != version.id or prediction.property != body.property or prediction.unit != body.unit or prediction.target_id != body.target_id:
            raise HTTPException(422, "Prediction, molecular version, target, property and unit must match the experiment.")
    prov = provenance(db, user, body.project_id, "Human experiment proposal", molecule.registry_id, "review_required", molecule_version=str(version.version), target_version=target.version if target else None)
    experiment = Experiment(**body.model_dump(exclude={"molecule_version"}), organisation_id=user.organisation_id, experiment_id=f"EXP-{uuid4().hex[:8].upper()}", molecule_version_id=version.id,
                            proposed_by=user.id, provenance_id=prov.id, validation_status="review_required")
    db.add(experiment)
    db.flush()
    audit(db, user, "experiment.proposed", "experiment", experiment.id, {"property": body.property, "version": version.version}, body.project_id)
    db.commit()
    return serialize(experiment)


@router.post("/experiments/{experiment_id}/approval")
def approve_experiment(experiment_id: str, body: ApprovalRequest, user: User = Depends(require("approve")), db: Session = Depends(get_db)):
    experiment = resource(db, Experiment, experiment_id, user)
    db.scalar(select(Experiment).where(Experiment.id == experiment.id).with_for_update())
    if experiment.status != "proposed":
        raise HTTPException(409, "Only proposed experiments can receive a review decision.")
    approval = record_approval(db, user, "experiment", experiment, body)
    experiment.status = body.decision
    db.commit()
    return {"experiment": serialize(experiment), "approval": serialize(approval)}


@router.patch("/experiments/{experiment_id}/status")
def experiment_state(experiment_id: str, body: ExperimentState, user: User = Depends(require("results")), db: Session = Depends(get_db)):
    experiment = resource(db, Experiment, experiment_id, user)
    if not body.confirmed:
        raise HTTPException(422, "Explicit confirmation is required to change experimental state.")
    transitions = {"running": {"approved"}, "cancelled": {"proposed", "approved", "running"}}
    if experiment.status not in transitions[body.status]:
        raise HTTPException(409, "This experiment state transition is unavailable.")
    experiment.status = body.status
    audit(db, user, f"experiment.{body.status}", "experiment", experiment.id, {"reason": body.reason, "laboratory_actuation": False}, experiment.project_id)
    db.commit()
    return serialize(experiment)


@router.post("/experiments/{experiment_id}/results", status_code=201)
def upload_result(experiment_id: str, body: ResultCreate, user: User = Depends(require("results")), db: Session = Depends(get_db)):
    experiment = resource(db, Experiment, experiment_id, user)
    if experiment.status not in {"approved", "running", "completed"}:
        raise HTTPException(409, "Results require an approved experiment.")
    if body.unit != experiment.unit:
        raise HTTPException(422, "The observed unit must match the approved protocol. Convert explicitly before upload.")
    prov = provenance(db, user, experiment.project_id, "User-submitted experiment result", body.source_identifier, body.evidence_kind,
                      molecule_version=str(db.get(MoleculeVersion, experiment.molecule_version_id).version), details={"replicate": body.replicate, "evidence_kind": body.evidence_kind})
    result = ExperimentResult(organisation_id=user.organisation_id, project_id=experiment.project_id, experiment_id=experiment.id, value=body.value, unit=body.unit,
                              replicate=body.replicate, notes=body.notes, submitted_by=user.id, provenance_id=prov.id, validation_status=body.evidence_kind)
    db.add(result)
    db.flush()
    audit(db, user, "experiment.result_uploaded", "experiment_result", result.id, {"quality_status": "pending_review", "source_identifier": body.source_identifier, "evidence_kind": body.evidence_kind}, experiment.project_id)
    db.commit()
    return serialize(result)


@router.post("/results/{result_id}/qc")
def quality_control(result_id: str, body: QCRequest, user: User = Depends(require("qc")), db: Session = Depends(get_db)):
    result = resource(db, ExperimentResult, result_id, user)
    if result.quality_status != "pending_review":
        raise HTTPException(409, "This result already has a quality-control decision.")
    result.quality_status = body.quality_status
    experiment = db.get(Experiment, result.experiment_id)
    prediction = db.get(Prediction, experiment.prediction_id) if experiment.prediction_id else None
    comparison = compare_observation(prediction.value if prediction else None, result.value, prediction.unit if prediction else None, result.unit, result.quality_status)
    if result.validation_status == "development_fixture":
        comparison = {"error": None, "status": "development_fixture", "reason": "Development fixtures are excluded from scientific learning."}
    if body.quality_status == "accepted":
        experiment.status = "completed"
        prov = provenance(db, user, result.project_id, "Prediction versus observation", result.id, result.validation_status,
                          model_version=prediction.model_version if prediction else None, dataset_version=prediction.dataset_version if prediction else None,
                          details={"comparison": comparison, "qc_reason": body.reason})
        event = FeedbackEvent(organisation_id=user.organisation_id, project_id=result.project_id, experiment_id=experiment.id, result_id=result.id,
                              prediction_id=prediction.id if prediction else None, error=comparison.get("error"), unit=result.unit, action=comparison["reason"],
                              status="review_required" if comparison["status"] == "comparable" else comparison["status"], provenance_id=prov.id, validation_status=result.validation_status)
        db.add(event)
    audit(db, user, "result.qc_reviewed", "experiment_result", result.id, {"quality_status": body.quality_status, "reason": body.reason, "comparison_status": comparison["status"]}, result.project_id)
    db.commit()
    return {"result": serialize(result), "comparison": comparison}


@router.post("/experiments/{experiment_id}/results/upload", status_code=201)
async def upload_result_file(experiment_id: str, file: UploadFile = File(...), source_identifier: str = Form(...), evidence_kind: str = Form("experimental"),
                             user: User = Depends(require("results")), db: Session = Depends(get_db)):
    import csv
    import io
    from ..config import get_settings
    from ..storage import storage
    experiment = resource(db, Experiment, experiment_id, user)
    if experiment.status not in {"approved", "running", "completed"}:
        raise HTTPException(409, "Result files require an approved experiment.")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(422, "Upload a CSV with value, unit, replicate and optional notes columns.")
    content = await file.read(get_settings().max_upload_bytes + 1)
    if len(content) > get_settings().max_upload_bytes:
        raise HTTPException(413, "The upload exceeds the size limit.")
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        rows = list(reader)
        if not rows or len(rows) > 1000 or not {"value", "unit", "replicate"}.issubset(reader.fieldnames or []):
            raise ValueError("A result CSV requires 1–1,000 rows and value, unit and replicate columns.")
        parsed = [ResultCreate(value=float(row["value"]), unit=row["unit"], replicate=int(row["replicate"]), notes=row.get("notes", ""),
                               source_identifier=source_identifier, evidence_kind=evidence_kind) for row in rows]
        if any(result.unit != experiment.unit for result in parsed) or len({result.replicate for result in parsed}) != len(parsed):
            raise ValueError("Units must match the protocol and replicate numbers must be unique.")
    except (UnicodeDecodeError, ValueError, TypeError) as error:
        raise HTTPException(422, f"Invalid result file. {error}") from error
    existing = set(db.scalars(select(ExperimentResult.replicate).where(ExperimentResult.experiment_id == experiment.id)))
    if existing.intersection(result.replicate for result in parsed):
        raise HTTPException(409, "This result file contains a replicate already recorded for the experiment.")
    stored = storage.put(db, user, content, file.filename, experiment.project_id, "text/csv")
    results = []
    for submitted in parsed:
        prov = provenance(db, user, experiment.project_id, "Uploaded instrument/assay CSV", source_identifier, evidence_kind,
                          content_hash=stored.sha256, molecule_version=str(db.get(MoleculeVersion, experiment.molecule_version_id).version), details={"replicate": submitted.replicate, "object_key": stored.key})
        result = ExperimentResult(organisation_id=user.organisation_id, project_id=experiment.project_id, experiment_id=experiment.id, value=submitted.value,
                                  unit=submitted.unit, replicate=submitted.replicate, notes=submitted.notes, submitted_by=user.id, instrument_key=stored.key,
                                  provenance_id=prov.id, validation_status=evidence_kind)
        db.add(result); db.flush(); results.append(result)
    audit(db, user, "experiment.result_file_uploaded", "experiment", experiment.id, {"rows": len(results), "sha256": stored.sha256, "source_identifier": source_identifier}, experiment.project_id)
    db.commit()
    return {"items": [serialize(result) for result in results], "total": len(results), "message": "Result file stored. Every observation requires quality-control review."}


@router.get("/feedback")
def feedback(project_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = []
    for event in db.scalars(scoped_query(db, FeedbackEvent, user, project_id).order_by(FeedbackEvent.created_at.desc()).limit(500)):
        item = serialize(event)
        item["experiment"] = serialize(db.get(Experiment, event.experiment_id))
        item["result"] = serialize(db.get(ExperimentResult, event.result_id))
        item["prediction"] = serialize(db.get(Prediction, event.prediction_id)) if event.prediction_id else None
        items.append(item)
    return {"items": items, "total": len(items), "workflow": ["Prediction", "Experiment", "Result", "Error", "Recalibration review", "Router update review", "Next experiment"]}


@router.post("/feedback/{feedback_id}/review")
def review_feedback(feedback_id: str, body: FeedbackReview, user: User = Depends(require("qc")), db: Session = Depends(get_db)):
    event = resource(db, FeedbackEvent, feedback_id, user)
    if event.validation_status == "development_fixture" and body.action == "request_recalibration":
        raise HTTPException(422, "Development fixtures cannot be used for scientific recalibration.")
    event.status = body.action
    event.action, event.reviewed_by = body.reason, user.id
    audit(db, user, "feedback.reviewed", "feedback_event", event.id, body.model_dump(), event.project_id)
    db.commit()
    return serialize(event)


@router.get("/reactions")
def reactions(project_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = []
    for reaction in db.scalars(scoped_query(db, Reaction, user, project_id).order_by(Reaction.created_at.desc()).limit(100)):
        item = serialize(reaction)
        item["routes"] = [serialize(route) for route in db.scalars(select(RetrosyntheticRoute).where(RetrosyntheticRoute.reaction_id == reaction.id))]
        items.append(item)
    return {"items": items, "total": len(items)}


@router.post("/reactions", status_code=201)
def create_reaction(body: ReactionCreate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    for smiles in body.reactants + body.products:
        profile_smiles(smiles)
    prov = provenance(db, user, body.project_id, body.source_url, body.name, "human_entered_reaction", details={"conditions": body.model_dump(exclude={"project_id", "source_url"})})
    reaction = Reaction(**body.model_dump(exclude={"source_url"}), organisation_id=user.organisation_id, provenance_id=prov.id, validation_status="human_entered_reaction")
    db.add(reaction)
    db.flush()
    audit(db, user, "reaction.created", "reaction", reaction.id, {"source": body.source_url}, reaction.project_id)
    db.commit()
    return serialize(reaction)


@router.post("/reactions/{reaction_id}/review")
def review_reaction(reaction_id: str, body: ApprovalRequest, user: User = Depends(require("approve")), db: Session = Depends(get_db)):
    reaction = resource(db, Reaction, reaction_id, user)
    approval = record_approval(db, user, "reaction", reaction, body)
    reaction.status = "reviewed" if body.decision == "approved" else "rejected"
    reaction.reviewed_by = user.id
    db.commit()
    return {"reaction": serialize(reaction), "approval": serialize(approval)}


@router.get("/approvals")
def approvals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [serialize(approval) for approval in db.scalars(scoped_query(db, Approval, user).order_by(Approval.created_at.desc()).limit(200))]}
