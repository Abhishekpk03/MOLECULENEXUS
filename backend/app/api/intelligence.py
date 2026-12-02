from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..database import get_db
from ..jobs import candidate_evidence
from ..models import AuditEvent, Candidate, Dataset, Experiment, FeedbackEvent, Job, ModelVersion, Molecule, MoleculeVersion, Notification, Pocket, Prediction, Project, Protein, RoutingDecision, ScientificModel, Target, User
from ..repository import current_molecule_version, provenance, scoped_query, serialize
from ..schemas import ApprovalRequest, DatasetCreate, JobCreate, ModelCreate, ModelVersionCreate, RouterOverride, RouterRequest
from ..science.router import route_model
from ..science.services import SERVICE_DEFINITIONS, capabilities
from ..security import accessible_projects, audit, current_user, project_access, require, resource


router = APIRouter(tags=["Scientific services and intelligence"])


@router.get("/dashboard")
def dashboard(project_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if project_id:
        project_access(db, user, project_id)
    projects = list(db.scalars(select(Project).where(Project.id.in_(accessible_projects(db, user)), Project.organisation_id == user.organisation_id)))
    molecules = list(db.scalars(scoped_query(db, Molecule, user, project_id)))
    experiments = list(db.scalars(scoped_query(db, Experiment, user, project_id)))
    predictions = list(db.scalars(scoped_query(db, Prediction, user, project_id)))
    jobs = list(db.scalars(scoped_query(db, Job, user, project_id).order_by(Job.created_at.desc()).limit(20)))
    candidates = list(db.scalars(scoped_query(db, Candidate, user, project_id)))
    caps = capabilities(db, user)
    verified = sum(molecule.validation_status in {"chemical_identity_validated", "source_verified"} for molecule in molecules)
    awaiting = sum(molecule.status == "awaiting_source" for molecule in molecules)
    pending_approvals = [serialize(experiment) for experiment in experiments if experiment.status == "proposed"]
    next_action = {"title": "Import the benchmark structures", "reason": f"{awaiting} public ligand sources await retrieval. Molecular files unlock profiling and real-coordinate viewing.", "href": "/molecules", "action": "Open molecular registry"} if awaiting else (
        {"title": "Review proposed experiments", "reason": f"{len(pending_approvals)} experiments await a documented human decision.", "href": "/experiments", "action": "Open experiment queue"} if pending_approvals else
        {"title": "Evaluate a versioned molecule", "reason": "Choose a molecular input and inspect available scientific services.", "href": "/analysis", "action": "Open analysis workspace"})
    chemical_space = [{"id": molecule.id, "name": molecule.name, "molecular_weight": molecule.molecular_weight,
                       "logp": molecule.descriptors.get("logp", {}).get("value"), "tpsa": molecule.descriptors.get("tpsa", {}).get("value")} for molecule in molecules if molecule.molecular_weight is not None]
    uncertainty_alerts = [{"prediction_id": prediction.id, "property": prediction.property, "reason": "Applicability or calibration requires review"} for prediction in predictions
                          if prediction.value is not None and prediction.validation_status != "computational_calculation" and (prediction.ood_status != "in_domain" or prediction.calibration_status != "validated")]
    return {"projects": [serialize(project) for project in projects], "counts": {"projects": len(projects), "molecules": len(molecules), "verified_structures": verified,
            "predictions": sum(prediction.value is not None for prediction in predictions), "candidates": len(candidates), "experiments": len(experiments),
            "approvals_pending": len(pending_approvals), "running_jobs": sum(job.status in {"queued", "running", "retrying"} for job in jobs)},
            "next_decision": next_action, "candidate_alerts": [serialize(candidate) for candidate in candidates if candidate.status == "review"], "uncertainty_alerts": uncertainty_alerts,
            "model_health": [cap.model_dump() for cap in caps], "experiment_approvals": pending_approvals, "jobs": [serialize(job) for job in jobs],
            "chemical_space": chemical_space, "active_learning": {"status": "awaiting_calibrated_evidence", "recommendations": []},
            "learning_loop": {"observations": db.scalar(select(func.count()).select_from(scoped_query(db, FeedbackEvent, user, project_id).subquery())), "status": "Human-reviewed feedback"},
            "activity": [serialize(event) for event in db.scalars(scoped_query(db, AuditEvent, user, project_id).order_by(AuditEvent.created_at.desc()).limit(12))]}


@router.get("/capabilities")
def integration_capabilities(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..config import get_settings
    from ..science.chemistry import RDKIT_AVAILABLE, feature_version
    return {"items": [cap.model_dump() for cap in capabilities(db, user)], "environment": get_settings().environment, "rdkit_available": bool(feature_version()),
            "native_rdkit_available": RDKIT_AVAILABLE, "chemistry_engine_version": feature_version(),
            "prediction_notice": "Computational prediction. Experimental validation required.", "generated_notice": "AI-generated — experimentally unvalidated"}


@router.get("/models")
def models(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = []
    live = {cap.service: cap for cap in capabilities(db, user)}
    for model in db.scalars(scoped_query(db, ScientificModel, user)):
        item = serialize(model)
        item["capability"] = live[model.service].model_dump() if model.service in live else None
        item["versions"] = [serialize(version) for version in db.scalars(scoped_query(db, ModelVersion, user).where(ModelVersion.model_id == model.id).order_by(ModelVersion.created_at.desc()))]
        if item["capability"] and item["capability"]["status"] == "CONNECTED" and model.service not in {"ranking", "active_learning"}:
            if not any(version["deployment_status"] == "connected" and version["validation_status"] in {"scientifically_validated", "computational_calculation", "computationally_evaluated_baseline"} for version in item["versions"]):
                item["capability"].update(status="AWAITING SCIENTIFIC VALIDATION", engine=None, version=None)
        items.append(item)
    return {"items": items, "total": len(items), "datasets": [serialize(dataset) for dataset in db.scalars(scoped_query(db, Dataset, user))]}


MODEL_CATALOGUE = [
    {"id": "ridge", "name": "Descriptor Ridge Regression", "category": "Traditional ML", "tasks": ["regression"],
     "representation": "9 RDKit physicochemical descriptors", "status": "local_cpu_ready", "hardware": "CPU",
     "license": "Built-in (NumPy/MIT)", "notes": "Fast linear baseline with exact descriptor feature attributions."},
    {"id": "morgan_ridge", "name": "Morgan Substructure Ridge", "category": "Traditional ML", "tasks": ["regression"],
     "representation": "256-bit folded Morgan FP + descriptors", "status": "local_cpu_ready", "hardware": "CPU",
     "license": "Built-in (NumPy/RDKit)", "notes": "Captures pharmacophore substructure signals for target potency and solubility."},
    {"id": "morgan_knn", "name": "Morgan Tanimoto k-NN", "category": "Traditional ML", "tasks": ["regression", "classification"],
     "representation": "2048-bit Morgan radius-2 fingerprint", "status": "local_cpu_ready", "hardware": "CPU",
     "license": "Built-in (RDKit)", "notes": "Similarity-weighted local neighbourhood predictor with natural domain bounds."},
    {"id": "logistic_ridge", "name": "Descriptor Logistic Regression", "category": "Traditional ML", "tasks": ["classification"],
     "representation": "9 RDKit physicochemical descriptors", "status": "local_cpu_ready", "hardware": "CPU",
     "license": "Built-in (NumPy)", "notes": "Class-balanced L2 logistic baseline with ROC-AUC, PR-AUC, F1, and Brier calibration."},
    {"id": "morgan_logistic", "name": "Morgan Substructure Logistic", "category": "Traditional ML", "tasks": ["classification"],
     "representation": "256-bit folded Morgan FP + descriptors", "status": "local_cpu_ready", "hardware": "CPU",
     "license": "Built-in (NumPy/RDKit)", "notes": "High-dimensional substructure classifier for toxicity, BBBP, BACE, and HIV."},
    {"id": "neural_mlp", "name": "Descriptor + Morgan Neural MLP", "category": "Deep Learning", "tasks": ["regression", "classification"],
     "representation": "265-dim standardized descriptors + folded Morgan FP", "status": "local_cpu_ready", "hardware": "CPU",
     "license": "Built-in (NumPy)", "notes": "2-layer ReLU MLP trained with Adam and validation early stopping."},
    {"id": "tree_ensembles", "name": "Random Forest / XGBoost / LightGBM", "category": "Ensemble Learning", "tasks": ["regression", "classification"],
     "representation": "RDKit descriptors + Morgan/MACCS fingerprints", "status": "requires_external_adapter", "hardware": "CPU",
     "license": "Apache-2.0 / MIT (adapter)", "notes": "Connect via NEXUS_SCIENTIFIC_ADAPTER_URL when gradient-boosted packages are deployed."},
    {"id": "gnn_dmpnn", "name": "D-MPNN / GAT / GIN / AttentiveFP", "category": "Graph Neural Networks", "tasks": ["regression", "classification"],
     "representation": "Molecular atom-bond graph", "status": "requires_external_adapter", "hardware": "GPU recommended",
     "license": "MIT (Chemprop / PyG)", "notes": "Requires PyTorch Geometric or Chemprop adapter service with versioned checkpoints."},
    {"id": "pretrained_transformers", "name": "ChemBERTa / MolFormer / Uni-Mol", "category": "Pretrained Molecular AI", "tasks": ["regression", "classification"],
     "representation": "Canonical SMILES / 3D conformers", "status": "requires_external_adapter", "hardware": "GPU (8GB+ VRAM)",
     "license": "MIT / Apache-2.0 (HuggingFace)", "notes": "Pretrained foundation checkpoints hosted via NEXUS_SCIENTIFIC_ADAPTER_URL."},
    {"id": "autodock_vina", "name": "AutoDock Vina + Meeko", "category": "Structure-Based Docking", "tasks": ["docking"],
     "representation": "Receptor PDBQT + 3D ETKDGv3 ligand PDBQT", "status": "requires_external_adapter", "hardware": "Linux CPU",
     "license": "Apache-2.0", "notes": "Reference adapter provided at scripts/vina-adapter.py; requires Linux host with vina & meeko."},
]


@router.get("/models/catalogue")
def model_catalogue(user: User = Depends(current_user)):
    return {"items": MODEL_CATALOGUE}


@router.get("/predictions")
def predictions(project_id: str | None = None, molecule_id: str | None = None, property: str | None = None,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = scoped_query(db, Prediction, user, project_id)
    if molecule_id:
        resource(db, Molecule, molecule_id, user)
        query = query.where(Prediction.molecule_id == molecule_id)
    if property:
        query = query.where(Prediction.property == property)
    return {"items": [serialize(prediction) for prediction in db.scalars(query.order_by(Prediction.created_at.desc()).limit(500))]}


@router.post("/models", status_code=201)
def register_model(body: ModelCreate, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    if body.service not in SERVICE_DEFINITIONS or any(not name.strip() or len(name) > 100 for name in body.supported_properties):
        raise HTTPException(422, "Provide a supported scientific service and nonempty endpoint names of at most 100 characters.")
    prov = provenance(db, user, body.project_id, body.source_url, body.name, "review_required")
    model = ScientificModel(**body.model_dump(exclude={"source_url"}), organisation_id=user.organisation_id, provenance_id=prov.id,
                            status="AWAITING SCIENTIFIC VALIDATION", validation_status="review_required")
    db.add(model); db.flush()
    audit(db, user, "model.registered", "model", model.id, {"service": model.service, "properties": model.supported_properties}, model.project_id)
    db.commit()
    return serialize(model)


@router.post("/datasets", status_code=201)
def register_dataset(body: DatasetCreate, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    prov = provenance(db, user, body.project_id, body.source_url, body.name, "user_supplied_dataset", dataset_version=body.version, content_hash=body.content_hash, license=body.license)
    dataset = Dataset(**body.model_dump(), organisation_id=user.organisation_id, provenance_id=prov.id, status="registered", validation_status="user_supplied_dataset")
    db.add(dataset); db.flush()
    audit(db, user, "dataset.registered", "dataset", dataset.id, {"version": body.version, "sha256": body.content_hash}, body.project_id)
    db.commit()
    return serialize(dataset)


@router.post("/models/{model_id}/versions", status_code=201)
def register_model_version(model_id: str, body: ModelVersionCreate, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    model = resource(db, ScientificModel, model_id, user)
    dataset = resource(db, Dataset, body.dataset_id, user)
    if model.project_id != dataset.project_id:
        raise HTTPException(422, "Model and dataset must share a project.")
    prov = provenance(db, user, model.project_id, body.source_url, model.name, "review_required", model_version=body.version, dataset_version=dataset.version)
    version = ModelVersion(**body.model_dump(exclude={"source_url"}), organisation_id=user.organisation_id, project_id=model.project_id,
                           model_id=model.id, provenance_id=prov.id, deployment_status="awaiting_review", validation_status="review_required")
    db.add(version); db.flush()
    audit(db, user, "model.version_registered", "model_version", version.id, {"model_id": model.id, "version": version.version}, model.project_id)
    db.commit()
    return serialize(version)


@router.post("/model-versions/{version_id}/review")
def review_model_version(version_id: str, body: ApprovalRequest, user: User = Depends(require("approve")), db: Session = Depends(get_db)):
    from .decisions import record_approval
    version = resource(db, ModelVersion, version_id, user)
    if body.decision == "approved":
        required = ["scaffold_split", "temporal_split", "external_validation", "source_reference"]
        if any(key not in version.validation for key in required) or not version.applicability or version.calibration.get("status") != "validated":
            raise HTTPException(422, "Scientific model review requires scaffold, temporal, external, source, applicability and calibration evidence.")
        version.validation_status = "scientifically_validated"
        version.deployment_status = "awaiting_engine"
    else:
        version.validation_status = "review_rejected"
        version.deployment_status = "unavailable"
    approval = record_approval(db, user, "model_version", version, body)
    db.commit()
    return {"version": serialize(version), "approval": serialize(approval), "message": "Scientific review recorded. Connect and verify the model engine before deployment."}


@router.post("/model-versions/{version_id}/connect")
def connect_model_version(version_id: str, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    import httpx
    from ..config import get_settings
    settings = get_settings()
    version = resource(db, ModelVersion, version_id, user)
    model = resource(db, ScientificModel, version.model_id, user)
    if version.validation_status != "scientifically_validated":
        raise HTTPException(409, "Scientific validation and review are required before connection.")
    if not settings.scientific_adapter_url:
        raise HTTPException(503, "Configure the scientific adapter endpoint before connecting a model.")
    try:
        from ..science.services import adapter_credential
        response = httpx.get(f"{settings.scientific_adapter_url.rstrip('/')}/v1/health", headers={"Authorization": f"Bearer {adapter_credential(db, user) or settings.scientific_adapter_key}"}, timeout=10)
        response.raise_for_status()
        registered = response.json().get("models", [])
        if not any(item.get("service") == model.service and item.get("version") == version.version and item.get("status") == "ready" for item in registered):
            raise HTTPException(503, "The adapter did not confirm the pinned model version is ready.")
    except httpx.HTTPError:
        raise HTTPException(503, "The scientific adapter connection check failed.")
    version.deployment_status, model.status = "connected", "CONNECTED"
    audit(db, user, "model.connected", "model_version", version.id, {"service": model.service, "version": version.version}, version.project_id)
    db.commit()
    return serialize(version)


def enqueue(body: JobCreate, user: User, db: Session) -> Job:
    project = project_access(db, user, body.project_id)
    molecule, version = None, None
    if body.molecule_id:
        molecule = resource(db, Molecule, body.molecule_id, user)
        if molecule.project_id != project.id:
            raise HTTPException(422, "The molecule belongs to a different project.")
        version = current_molecule_version(db, molecule)
        if body.molecule_version is not None:
            version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == body.molecule_version))
            if version is None:
                raise HTTPException(404, "Molecular version not found.")
    if body.target_id:
        target = resource(db, Target, body.target_id, user)
        if target.project_id != project.id:
            raise HTTPException(422, "The target belongs to a different project.")
    binding_site = None
    if body.pocket_id:
        pocket = resource(db, Pocket, body.pocket_id, user)
        protein = resource(db, Protein, pocket.protein_id, user)
        if pocket.project_id != project.id or protein.target_id != body.target_id or not protein.object_key or not pocket.center:
            raise HTTPException(422, "Use a pocket with coordinates from the selected target.")
        binding_site = {"pocket_id": pocket.id, "protein_id": protein.id, "protein_object_key": protein.object_key,
                        "center_angstrom": pocket.center, "residues": pocket.residues, "method": pocket.method}
    if body.kind in {"structure_transform", "response_simulation"}:
        from pydantic import ValidationError
        from ..science.virtual import ResponseParameters, TransformParameters, response_curve
        if not version:
            raise HTTPException(422, "Select a registered molecular version for this experiment.")
        if body.kind == "structure_transform" and not version.smiles:
            raise HTTPException(422, "This transformation requires a molecular structure.")
        try:
            if body.kind == "structure_transform":
                TransformParameters.model_validate(body.parameters)
            else:
                response_curve(ResponseParameters.model_validate(body.parameters))
        except (ValidationError, ValueError) as error:
            raise HTTPException(422, str(error)) from error
    if body.kind == "train_baselines":
        from pydantic import ValidationError
        from ..science.baselines import TrainParameters, can_train
        from ..security import authorize
        authorize(user, "models")
        try:
            training = TrainParameters.model_validate(body.parameters)
        except ValidationError as error:
            raise HTTPException(422, str(error)) from error
        can_train(db, user, project.id, training, body.target_id)
    reaction_snapshot = None
    if body.reaction_id:
        from ..models import Reaction
        reaction = resource(db, Reaction, body.reaction_id, user)
        if reaction.project_id != project.id:
            raise HTTPException(422, "The reaction belongs to a different project.")
        reaction_snapshot = serialize(reaction)
    if body.idempotency_key:
        existing = db.scalar(select(Job).where(Job.organisation_id == user.organisation_id, Job.idempotency_key == body.idempotency_key))
        if existing:
            if existing.project_id != project.id:
                raise HTTPException(409, "This idempotency key was used in a different project.")
            if any(existing.input.get(key) != value for key, value in body.model_dump(exclude={"idempotency_key"}).items()):
                raise HTTPException(409, "This idempotency key was used with different inputs.")
            return existing
    prov = provenance(db, user, project.id, "MolecuLens workflow submission", body.kind, "unvalidated", molecule_version=str(version.version) if version else None,
                      workflow_version=project.workflow_version, details={"parameters": body.parameters})
    coordinate_key = None
    protein_id = None
    if version:
        from ..models import Conformer
        conformer = db.scalar(select(Conformer).where(Conformer.molecule_version_id == version.id).order_by(Conformer.created_at.desc()))
        coordinate_key = conformer.object_key if conformer else version.sdf_key or version.mol_key
        protein_id = conformer.protein_id if conformer else None
    job = Job(organisation_id=user.organisation_id, project_id=project.id, kind=body.kind, input={**body.model_dump(exclude={"idempotency_key"}), "molecule_version_id": version.id if version else None,
              "coordinate_object_key": coordinate_key,
              "protein_id": protein_id,
              "binding_site": binding_site,
              "reaction_snapshot": reaction_snapshot},
              requested_by=user.id, provenance_id=prov.id, idempotency_key=body.idempotency_key)
    db.add(job)
    db.flush()
    audit(db, user, "job.queued", "job", job.id, {"kind": body.kind, "molecule_version_id": version.id if version else None}, project.id)
    return job


@router.get("/jobs")
def jobs(project_id: str | None = None, status: str | None = None, kind: str | None = None, page: int = Query(1, ge=1), limit: int = Query(30, ge=1, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = scoped_query(db, Job, user, project_id)
    if status:
        query = query.where(Job.status == status)
    if kind:
        query = query.where(Job.kind == kind)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    return {"items": [serialize(job) for job in db.scalars(query.order_by(Job.created_at.desc()).offset((page - 1) * limit).limit(limit))], "total": total, "page": page, "limit": limit}


@router.post("/jobs", status_code=202)
def create_job(body: JobCreate, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    job = enqueue(body, user, db)
    db.commit()
    return serialize(job)


@router.post("/science/{service}", status_code=202)
def submit_service(service: str, body: JobCreate, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    if service not in SERVICE_DEFINITIONS or service != body.kind:
        raise HTTPException(422, "The service and job kind must match a registered scientific interface.")
    job = enqueue(body, user, db)
    db.commit()
    return serialize(job)


@router.get("/jobs/{job_id}")
def job_detail(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return serialize(resource(db, Job, job_id, user))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    job = resource(db, Job, job_id, user)
    if job.status not in {"queued", "running", "retrying"}:
        raise HTTPException(409, "Only active jobs can be cancelled.")
    job.cancel_requested = True
    if job.status in {"queued", "retrying"}:
        job.status = "cancelled"
    audit(db, user, "job.cancel_requested", "job", job.id, {}, job.project_id)
    db.commit()
    return serialize(job)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    job = resource(db, Job, job_id, user)
    if job.status not in {"failed", "cancelled"}:
        raise HTTPException(409, "Only failed or cancelled jobs can be retried.")
    job.status, job.cancel_requested, job.error, job.attempts = "retrying", False, None, 0
    job.output, job.completed_at = None, None
    audit(db, user, "job.retry_requested", "job", job.id, {}, job.project_id)
    db.commit()
    return serialize(job)


@router.post("/router/decisions", status_code=201)
def router_decision(body: RouterRequest, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    molecule = resource(db, Molecule, body.molecule_id, user)
    target = resource(db, Target, body.target_id, user) if body.target_id else None
    if molecule.project_id != body.project_id or (target and target.project_id != body.project_id):
        raise HTTPException(422, "Router inputs must belong to the selected project.")
    version = current_molecule_version(db, molecule) if body.molecule_version is None else db.scalar(select(MoleculeVersion).where(
        MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == body.molecule_version))
    if version is None:
        raise HTTPException(404, "Molecular version not found.")
    decision = route_model(db, user, molecule, target, body.property, molecular_version=version)
    db.commit()
    return serialize(decision)


@router.get("/router/decisions")
def routing_history(project_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [serialize(decision) for decision in db.scalars(scoped_query(db, RoutingDecision, user, project_id).order_by(RoutingDecision.created_at.desc()).limit(100))]}


@router.post("/router/decisions/{decision_id}/override")
def router_override(decision_id: str, body: RouterOverride, user: User = Depends(require("models")), db: Session = Depends(get_db)):
    decision = resource(db, RoutingDecision, decision_id, user)
    version = resource(db, ModelVersion, body.model_version_id, user)
    model = resource(db, ScientificModel, version.model_id, user)
    if decision.property not in model.supported_properties:
        raise HTTPException(422, "The selected model does not support this property.")
    if version.deployment_status != "connected":
        raise HTTPException(409, "An unavailable model cannot execute an override.")
    selected = next((candidate for candidate in decision.evidence.get("candidates", []) if candidate["model_version_id"] == version.id), None)
    if selected is None:
        raise HTTPException(422, "Choose an alternative from the recorded routing candidates.")
    prov = provenance(db, user, decision.project_id, "Documented human model override", decision.id, "human_reviewed", model_version=version.version, details={"reason": body.reason})
    override = RoutingDecision(organisation_id=user.organisation_id, project_id=decision.project_id, molecule_id=decision.molecule_id, target_id=decision.target_id,
                               property=decision.property, selected_model_version_id=version.id, override_reason=body.reason, overridden_by=user.id,
                               evidence={**decision.evidence, "selected": selected, "supersedes_decision_id": decision.id},
                               explanation=f"Human override selected {model.name} {version.version}. {body.reason}", provenance_id=prov.id, validation_status="human_reviewed")
    db.add(override); db.flush()
    audit(db, user, "router.overridden", "routing_decision", override.id, {"model_version_id": version.id, "reason": body.reason, "previous_decision_id": decision.id}, decision.project_id)
    db.commit()
    return serialize(override)


@router.get("/notifications")
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [serialize(notification) for notification in db.scalars(scoped_query(db, Notification, user).where((Notification.user_id == user.id) | Notification.user_id.is_(None)).order_by(Notification.created_at.desc()).limit(40))]}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    notification = resource(db, Notification, notification_id, user)
    if notification.user_id not in {None, user.id}:
        raise HTTPException(404, "Notification not found.")
    notification.read = True
    db.commit()
    return serialize(notification)
