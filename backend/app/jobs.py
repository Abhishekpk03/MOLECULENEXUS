import logging
import math
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session
from .config import get_settings
from .database import SessionLocal
from .models import Candidate, Conformer, Experiment, Job, ModelVersion, Molecule, MoleculeVersion, Notification, Prediction, Protein, Provenance, Reaction, RetrosyntheticRoute, ScientificModel, Target, User
from .repository import provenance, scoped_query
from .science.chemistry import RDKIT_AVAILABLE, RDKIT_STATUS, chemical_files, feature_version, morgan_bits, morgan_bitset, profile_smiles, similarity, tanimoto
from .science.baselines import run_baseline, train_job
from .science.acquisition import AcquisitionParameters, acquisition
from .science.contracts import MolecularInput, ServiceOutput
from .science.graphics import validate_graphics
from .science.public_sources import import_pdb, import_pubchem
from .science.router import route_model
from .science.selection import hard_filter, pareto_front
from .science.structures import structure_coordinates
from .science.virtual import ResponseParameters, TransformParameters, response_curve, transform
from .science.services import adapter_credential, call_service, compatible_service_version, model_contract, unavailable
from .security import audit
from .storage import storage


logger = logging.getLogger("nexus.jobs")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def recover_jobs(db: Session) -> int:
    expired = list(db.scalars(select(Job).where(Job.status == "running", Job.lease_expires_at < utc_now()).with_for_update(skip_locked=True)))
    for job in expired:
        job.lease_owner = None
        job.lease_expires_at = None
        if job.cancel_requested:
            job.status = "cancelled"
            job.completed_at = utc_now()
        elif job.attempts >= job.max_attempts:
            job.status = "failed"
            job.error = "Worker lease expired and the retry limit was reached."
            job.completed_at = utc_now()
        else:
            job.status = "retrying"
            job.error = "Worker lease expired. Recovering the persisted job."
        user = db.get(User, job.requested_by)
        audit(db, user, "job.recovered", "job", job.id, {"status": job.status, "attempts": job.attempts}, job.project_id)
    db.commit()
    return len(expired)


def claim_job(db: Session, worker_id: str) -> str | None:
    candidate = db.scalar(select(Job).where(Job.status.in_(["queued", "retrying"]), Job.cancel_requested.is_(False))
                          .order_by(Job.created_at).with_for_update(skip_locked=True).limit(1))
    if candidate is None:
        db.rollback()
        return None
    claimed = db.execute(update(Job).where(Job.id == candidate.id, Job.status.in_(["queued", "retrying"]))
                         .values(status="running", lease_owner=worker_id, lease_expires_at=utc_now() + timedelta(seconds=get_settings().job_lease_seconds),
                                 started_at=utc_now(), attempts=Job.attempts + 1, progress=5, error=None))
    if claimed.rowcount != 1:
        db.rollback()
        return None
    job_id = candidate.id
    db.commit()
    return job_id


def candidate_evidence(db: Session, user: User, project_id: str, target_id: str | None = None, objective_units: dict | None = None) -> list[dict]:
    rows = []
    units = objective_units or {}
    for candidate in db.scalars(scoped_query(db, Candidate, user, project_id)):
        molecule = db.get(Molecule, candidate.molecule_id)
        point = {"id": candidate.id, "molecule_id": molecule.id, "name": molecule.name, "registry_id": molecule.registry_id,
                 "status": candidate.status, "category": candidate.category, "molecule_version_id": candidate.molecule_version_id,
                 "evidence_references": {}}
        version = db.get(MoleculeVersion, candidate.molecule_version_id)
        if version and version.smiles and feature_version() and version.validation_status != "development_fixture":
            for name, descriptor in profile_smiles(version.smiles)["descriptors"].items():
                if name not in units or units[name] == descriptor["unit"]:
                    point[name] = descriptor["value"]
                    point["evidence_references"][name] = {"molecule_version_id": version.id, "method": "RDKit descriptor", "unit": descriptor["unit"]}
        predictions = db.scalars(select(Prediction).where(Prediction.molecule_version_id == candidate.molecule_version_id, Prediction.status == "completed").order_by(Prediction.created_at))
        for prediction in predictions:
            if prediction.property not in units or prediction.unit != units[prediction.property] or prediction.value is None or not math.isfinite(prediction.value):
                continue
            model_version = db.get(ModelVersion, prediction.model_version_id) if prediction.model_version_id else None
            model = db.get(ScientificModel, model_version.model_id) if model_version else None
            if prediction.validation_status != "computational_prediction" or prediction.ood_status != "in_domain" or prediction.calibration_status != "validated":
                continue
            if not model_version or model_version.validation_status != "scientifically_validated" or model_version.calibration.get("status") != "validated":
                continue
            if model and model.service in {"activity", "binding", "selectivity", "docking"}:
                if target_id is None or prediction.target_id != target_id:
                    continue
            elif prediction.target_id not in {None, target_id}:
                continue
            point[prediction.property] = prediction.value
            point["evidence_references"][prediction.property] = {"prediction_id": prediction.id, "unit": prediction.unit, "target_id": prediction.target_id,
                "model_version_id": prediction.model_version_id, "dataset_version": prediction.dataset_version, "provenance_id": prediction.provenance_id}
            if prediction.uncertainty is not None:
                point[f"{prediction.property}_uncertainty"] = prediction.uncertainty
        rows.append(point)
    return rows


def rank_candidates(db: Session, user: User, project_id: str, parameters: dict, target_id: str | None = None) -> dict:
    objectives = parameters.get("objectives", {"pIC50": "maximize", "herg": "minimize"})
    constraints = parameters.get("hard_filters", {})
    objective_units = parameters.get("objective_units", {})
    if not isinstance(objectives, dict) or not isinstance(constraints, dict) or not isinstance(objective_units, dict):
        raise HTTPException(422, "Portfolio objectives, filters and units must be named objects.")
    if not objectives or len(objectives) > 12 or any(direction not in {"maximize", "minimize"} for direction in objectives.values()):
        raise HTTPException(422, "Provide up to 12 named minimization or maximization objectives.")
    for name, limits in constraints.items():
        if not isinstance(limits, dict) or not limits or set(limits) - {"min", "max"} or any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in limits.values()):
            raise HTTPException(422, "Hard filters require finite numeric minimum or maximum bounds.")
        if "min" in limits and "max" in limits and limits["min"] > limits["max"]:
            raise HTTPException(422, "A hard-filter minimum cannot exceed its maximum.")
    for candidate in db.scalars(scoped_query(db, Candidate, user, project_id)):
        candidate.rank = None
        candidate.scores = {"objectives": objectives, "objective_units": objective_units, "target_id": target_id, "hard_filters": constraints}
    points = candidate_evidence(db, user, project_id, target_id, objective_units)
    eligible, excluded = [], []
    for point in points:
        passed, reasons = hard_filter(point, constraints)
        if point["status"] == "rejected":
            passed = False
            reasons.append("The candidate was rejected by human review")
        missing = [name for name in objectives if point.get(name) is None]
        if not passed or missing:
            excluded.append({"id": point["id"], "reasons": reasons + [f"{name} objective evidence is missing" for name in missing]})
        else:
            eligible.append(point)
    front = pareto_front(eligible, objectives)
    layers, remaining = [], list(eligible)
    while remaining:
        layer = pareto_front(remaining, objectives)
        if not layer:
            break
        layers.append(layer)
        remaining = [point for point in remaining if point["id"] not in layer]
    for rank, layer in enumerate(layers, start=1):
        for candidate_id in layer:
            candidate = db.get(Candidate, candidate_id)
            candidate.rank = rank
            candidate.scores = {"objectives": objectives, "objective_units": objective_units, "target_id": target_id, "hard_filters": constraints,
                                "pareto_layer": rank, "evidence_references": next(point["evidence_references"] for point in eligible if point["id"] == candidate_id)}
    diverse = []
    if feature_version() and eligible:
        fingerprints = {}
        for point in eligible:
            candidate_version = db.get(MoleculeVersion, point["molecule_version_id"])
            if candidate_version.smiles:
                fingerprints[point["id"]] = morgan_bitset(candidate_version.smiles)
        available = [point["id"] for point in eligible if point["id"] in fingerprints]
        if available:
            diverse.append(next((candidate_id for candidate_id in front if candidate_id in available), available[0]))
            requested = min(int(parameters.get("diversity_count", 8)), len(available), 64)
            while len(diverse) < requested:
                remaining = [candidate_id for candidate_id in available if candidate_id not in diverse]
                diverse.append(max(remaining, key=lambda candidate_id: min(1 - tanimoto(fingerprints[candidate_id], fingerprints[selected]) for selected in diverse)))
    return {"status": "completed", "service": "ranking", "message": "Candidate portfolio evaluated against complete evidence.", "data": {"points": points, "pareto_front": front, "layers": layers, "excluded": excluded, "objectives": objectives, "diversity_selection": diverse,
            "target_id": target_id, "objective_units": objective_units,
            "diversity_method": "MaxMin Morgan fingerprint distance" if diverse else "Structural diversity requires RDKit and qualified molecular structures"},
            "limitations": ["Missing, out-of-domain, uncalibrated and incompatible-unit predictions are excluded. Target-dependent objectives require a selected target. No safety approval is inferred."]}


def active_learning(db: Session, user: User, project_id: str, parameters: dict, target_id: str | None = None) -> dict:
    from pydantic import ValidationError
    try:
        inputs = AcquisitionParameters.model_validate(parameters)
    except ValidationError as error:
        return {"status": "unavailable", "service": "active_learning", "message": str(error), "data": {"recommendations": []}}
    return acquisition(db, user, project_id, inputs, target_id)


def execute_job(db: Session, job: Job) -> dict:
    user = db.get(User, job.requested_by)
    parameters = job.input.get("parameters", {})
    molecule = db.get(Molecule, job.input.get("molecule_id")) if job.input.get("molecule_id") else None
    version = db.get(MoleculeVersion, job.input.get("molecule_version_id")) if job.input.get("molecule_version_id") else None
    target = db.get(Target, job.input.get("target_id")) if job.input.get("target_id") else None
    if job.kind == "structure_transform":
        if not feature_version():
            return {"status": "unavailable", "service": job.kind, "message": RDKIT_STATUS, "data": {}, "predictions": []}
        return transform(version.smiles, TransformParameters.model_validate(parameters))
    if job.kind == "response_simulation":
        return response_curve(ResponseParameters.model_validate(parameters))
    if job.kind == "train_baselines":
        return train_job(db, user, job)
    if job.kind == "public_import":
        outputs = []
        if molecule:
            outputs.append(import_pubchem(db, user, molecule))
        else:
            for item in db.scalars(scoped_query(db, Molecule, user, job.project_id).where(Molecule.status == "awaiting_source").limit(100)):
                outputs.append(import_pubchem(db, user, item))
        from .science.chembl import import_activity
        targets = list(db.scalars(scoped_query(db, Target, user, job.project_id)))
        if len(targets) == 1:
            for compound in db.scalars(scoped_query(db, Molecule, user, job.project_id).where(Molecule.inchikey.is_not(None))):
                outputs.append(import_activity(db, user, compound, targets[0]))
        for protein in db.scalars(scoped_query(db, Protein, user, job.project_id)):
            outputs.append(import_pdb(db, user, protein))
        status = "completed" if outputs and all(output["status"] == "completed" for output in outputs) else "unavailable"
        return {"status": status, "service": "public_import", "message": "Source import processed.", "data": {"records": outputs}}
    if job.kind == "ranking":
        return rank_candidates(db, user, job.project_id, parameters, job.input.get("target_id"))
    if job.kind == "active_learning":
        return active_learning(db, user, job.project_id, parameters, job.input.get("target_id"))
    if job.kind == "activity_cliffs":
        if not feature_version():
            return unavailable("activity_cliffs").model_dump()
        from .models import Assay
        assays = list(db.scalars(scoped_query(db, Assay, user, job.project_id).where(Assay.value.is_not(None), Assay.relation == "=", Assay.validation_status == "source_verified")))
        cliffs = []
        for index, assay in enumerate(assays):
            for other in assays[index + 1:]:
                if (assay.target_id, assay.assay_type, assay.property, assay.unit, assay.conditions) != (other.target_id, other.assay_type, other.property, other.unit, other.conditions):
                    continue
                first, second = db.get(MoleculeVersion, assay.molecule_version_id), db.get(MoleculeVersion, other.molecule_version_id)
                if not first.smiles or not second.smiles or first.molecule_id == second.molecule_id:
                    continue
                score = similarity(first.smiles, second.smiles)
                difference = abs(assay.value - other.value)
                if score >= parameters.get("similarity_threshold", 0.85) and assay.property.startswith("p") and difference >= parameters.get("activity_difference", 1.0):
                    cliffs.append({"molecule_a": first.molecule_id, "molecule_b": second.molecule_id, "similarity": score, "activity_difference": difference, "unit": assay.unit, "assay_ids": [assay.id, other.id]})
        return {"status": "completed", "service": "activity_cliffs", "message": "Comparable experimental activity-cliff pairs inspected.", "data": {"cliffs": cliffs}}
    if job.kind == "conformers":
        if not molecule or not version or not version.smiles or not RDKIT_AVAILABLE:
            return unavailable("conformers").model_dump()
        seed = int(parameters.get("seed", 61453))
        files = chemical_files(version.smiles, conformer=True, seed=seed)
        stored = storage.put(db, user, files["sdf"], f"{molecule.registry_id}-v{version.version}-3d.sdf", job.project_id, "chemical/x-mdl-sdfile")
        prov = provenance(db, user, job.project_id, "RDKit ETKDGv3", molecule.registry_id, "computational_conformer", molecule_version=str(version.version), details={"seed": seed, "docking_pose": False})
        existing = db.scalar(select(Conformer).where(Conformer.molecule_version_id == version.id, Conformer.object_key == stored.key))
        if not existing:
            db.add(Conformer(organisation_id=user.organisation_id, project_id=job.project_id, molecule_version_id=version.id, object_key=stored.key,
                             method="RDKit ETKDGv3 + force-field relaxation", seed=seed, provenance_id=prov.id, validation_status="computational_conformer"))
        return {"status": "completed", "service": "conformers", "message": "Reproducible conformer generated.", "data": {"object_key": stored.key, "seed": seed, "molecule_version": version.version}}
    if job.kind == "fingerprints":
        if not version or not version.smiles or not feature_version():
            return unavailable("fingerprints").model_dump()
        bits = morgan_bits(version.smiles)
        return {"status": "completed", "service": "fingerprints", "message": "Versioned Morgan fingerprint calculated.", "data": {"radius": 2, "size": 2048, "on_bits": bits}}
    if job.kind == "generation":
        selected = compatible_service_version(db, user, "generation", target)
        if selected is None or not RDKIT_AVAILABLE:
            return unavailable("generation", "A scientifically reviewed generator, target applicability and RDKit validation are required.").model_dump()
        input_data = MolecularInput(smiles=version.smiles if version else None, molecule_id=molecule.id if molecule else "target-guided-design",
                                    molecule_version=version.version if version else 0, target_id=target.id if target else None,
                                    target_version=target.version if target else None, parameters=parameters)
        output = call_service("generation", input_data, model_contract(db, selected), adapter_credential(db, user))
        if output.status != "completed":
            return output.model_dump()
        generated = output.data.get("generated_molecules", [])
        count = int(parameters.get("count", 8))
        if not isinstance(generated, list) or not generated or len(generated) > min(count, 64):
            raise HTTPException(422, "The generator returned an invalid proposal count.")
        from .api.molecular import register_molecule
        from rdkit import Chem
        scaffold = Chem.MolFromSmiles(parameters["scaffold"]) if parameters.get("scaffold") else None
        if parameters.get("scaffold") and scaffold is None:
            raise HTTPException(422, "The scaffold constraint is not a valid chemical structure.")
        registered = []
        for proposal in generated:
            profile = profile_smiles(proposal.get("smiles", ""))
            if scaffold is not None and not Chem.MolFromSmiles(profile["smiles"]).HasSubstructMatch(scaffold):
                raise HTTPException(422, "A generated proposal violates the required scaffold.")
            proposed = register_molecule(db, user, job.project_id, str(proposal.get("name") or "AI-generated proposal"), profile["smiles"],
                                         f"Scientific generator · {selected.version}", str(proposal.get("source_identifier") or job.id), ["AI-generated — experimentally unvalidated"])
            proposed.validation_status = "AI-generated — experimentally unvalidated"
            prov = db.get(Provenance, proposed.provenance_id)
            contract = model_contract(db, selected)
            prov.model_version, prov.dataset_version = selected.version, contract["dataset_version"]
            prov.target_version = target.version if target else None
            prov.details = {"job_id": job.id, "constraints": parameters.get("constraints", {}), "property_constraints_evaluated": False}
            prov.validation_status = proposed.validation_status
            proposed_version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == proposed.id, MoleculeVersion.version == proposed.current_version))
            proposed_version.validation_status = proposed.validation_status
            registered.append({"molecule_id": proposed.id, "registry_id": proposed.registry_id, "smiles": proposed.smiles, "validation_status": proposed.validation_status})
        output.data["registered_proposals"] = registered
        output.limitations.append("Generated structures pass RDKit and scaffold checks. Property objectives require independent evaluation and experimental validation.")
        return output.model_dump()
    if job.kind in {"reaction", "retrosynthesis"}:
        reaction = db.get(Reaction, job.input.get("reaction_id")) if job.input.get("reaction_id") else None
        selected = compatible_service_version(db, user, job.kind, target)
        if reaction and selected and RDKIT_AVAILABLE:
            snapshot = job.input.get("reaction_snapshot") or {"reactants": reaction.reactants, "products": reaction.products, "catalysts": reaction.catalysts,
                                                    "solvent": reaction.solvent, "temperature_c": reaction.temperature_c, "pressure_bar": reaction.pressure_bar,
                                                    "duration_hours": reaction.duration_hours}
            input_data = MolecularInput(smiles=".".join(snapshot["reactants"]), molecule_id=reaction.id, molecule_version=0, parameters={**snapshot, **parameters})
            output = call_service(job.kind, input_data, model_contract(db, selected), adapter_credential(db, user))
            if output.status == "completed":
                proposed_products = output.data.get("products", [])
                for smiles in proposed_products:
                    profile_smiles(smiles)
                reaction.evidence = output.model_dump()
                reaction.status = "computational_prediction"
                contract = model_contract(db, selected)
                prov = provenance(db, user, job.project_id, contract["dataset_source"] or "Scientific reaction engine", reaction.id, "computational_prediction",
                                  model_version=selected.version, dataset_version=contract["dataset_version"],
                                  details={"job_id": job.id, "service": job.kind, "input_provenance_id": reaction.provenance_id})
                reaction.provenance_id = prov.id
                for route in output.data.get("routes", []):
                    db.add(RetrosyntheticRoute(organisation_id=user.organisation_id, project_id=job.project_id, reaction_id=reaction.id,
                                               steps=route.get("steps", []), starting_materials=route.get("starting_materials", []), confidence=route.get("confidence"),
                                               cost_usd=route.get("cost_usd"), provenance_id=prov.id, validation_status="computational_prediction", status="review_required"))
            return output.model_dump()
        if reaction:
            reaction.status = "awaiting_engine"
            reaction.evidence = {"integration_status": "AWAITING CREDENTIALS", "yield": None, "side_product_risk": None, "job_id": job.id}
            if job.kind == "retrosynthesis":
                prov = provenance(db, user, job.project_id, "Retrosynthesis service interface", reaction.id, "unvalidated")
                db.add(RetrosyntheticRoute(organisation_id=user.organisation_id, project_id=job.project_id, reaction_id=reaction.id,
                                           provenance_id=prov.id, status="awaiting_engine"))
        return unavailable(job.kind).model_dump()
    if job.kind == "feedback":
        return {"status": "completed", "service": "feedback", "message": "Feedback review recorded. Recalibration requires versioned holdout data and an approved model release.", "data": {"automatic_model_deployment": False}}
    if not molecule or not version:
        return unavailable(job.kind, "A versioned molecular input is required.").model_dump()
    if job.kind == "docking" and job.input.get("binding_site"):
        site = job.input["binding_site"]
        protein = db.get(Protein, site["protein_id"])
        raw_coordinates = storage.read(site["protein_object_key"])
        parameters = {**parameters, "binding_site": site, "receptor": {"format": protein.format, "coordinates": raw_coordinates.decode("utf-8-sig"),
                                                                       "prepared": False}}
    input_data = MolecularInput(smiles=version.smiles, molecule_id=molecule.id, molecule_version=version.version, target_id=target.id if target else None,
                                target_version=target.version if target else None, parameters=parameters)
    property_name = parameters.get("property")
    selected_model = None
    model_version_id = None
    if job.kind == "descriptors":
        output = call_service(job.kind, input_data)
    else:
        from .science.services import SERVICE_DEFINITIONS
        property_name = property_name or SERVICE_DEFINITIONS.get(job.kind, ("", [job.kind], ""))[1][0]
        decision = route_model(db, user, molecule, target, property_name, molecular_version=version, service=job.kind)
        output = unavailable(job.kind, "No compatible, validated model is available.")
        attempts = []
        if decision.selected_model_version_id:
            candidates = [decision.evidence["selected"], *decision.evidence["alternatives"]]
            for candidate in candidates:
                selected = db.get(ModelVersion, candidate["model_version_id"])
                selected_model = model_contract(db, selected)
                model_version_id = selected.id
                if candidate["origin"] == "trained_local_baseline":
                    try:
                        output = run_baseline(db, job.kind, selected, input_data)
                    except (OSError, ValueError, KeyError, HTTPException):
                        output = ServiceOutput(status="failed", service=job.kind, message="The local artifact could not be evaluated.")
                else:
                    output = call_service(job.kind, input_data, selected_model, adapter_credential(db, user))
                if output.status == "completed" and job.kind in {"activity", "binding", "selectivity", "admet", "toxicity", "solubility", "permeability", "stability"}:
                    if not any(prediction.property == property_name and prediction.value is not None and prediction.status == "completed" for prediction in output.predictions):
                        output = ServiceOutput(status="failed", service=job.kind, message="The model returned no completed prediction for the requested property.")
                attempts.append({"model_version_id": selected.id, "version": selected.version, "origin": candidate["origin"],
                                 "name": candidate["name"], "status": output.status, "message": output.message})
                if output.status == "completed":
                    break
        output.data = {**output.data, "routing_decision_id": decision.id, "inference_attempts": attempts,
                       "executed_model_version_id": model_version_id if output.status == "completed" else None}
    if output.status == "completed":
        job_provenance = db.get(Provenance, job.provenance_id)
        if output.predictions:
            job_provenance.model_version = output.predictions[0].model_version
            job_provenance.dataset_version = output.predictions[0].dataset_version
            job_provenance.validation_status = output.predictions[0].validation_status
        job_provenance.target_version = target.version if target else None
        if job.kind == "descriptors":
            from .api.molecular import store_structure
            if not version.svg_key or not version.sdf_key:
                store_structure(db, user, molecule, version)
            version.profile = {**version.profile, **output.data, "derived_by_job_id": job.id}
            version.validation_status = "chemical_identity_validated"
        pose = output.data.get("docking_pose")
        coordinate_key = job.input.get("coordinate_object_key")
        aligned_protein_id = job.input.get("protein_id")
        if pose:
            from .science.chemistry import parse_mol_coordinates
            content = str(pose.get("content", "")).encode()
            parse_mol_coordinates(content.decode())
            if not RDKIT_AVAILABLE:
                raise HTTPException(422, "Docking pose identity validation requires RDKit.")
            from rdkit import Chem
            posed_molecule = Chem.MolFromMolBlock(content.decode(), sanitize=True)
            if posed_molecule is None or Chem.MolToSmiles(posed_molecule) != Chem.MolToSmiles(Chem.MolFromSmiles(version.smiles)):
                raise HTTPException(422, "The returned docking pose does not preserve the input chemical identity.")
            protein = db.scalar(select(Protein).where(Protein.id == pose.get("protein_id"), Protein.organisation_id == user.organisation_id,
                                Protein.project_id == job.project_id, Protein.target_id == (target.id if target else "")))
            if protein is None or not protein.object_key:
                raise HTTPException(422, "The docking pose requires a matching imported target protein.")
            stored = storage.put(db, user, content, f"{molecule.registry_id}-docking.sdf", job.project_id, "chemical/x-mdl-sdfile")
            contract = model_contract(db, db.get(ModelVersion, model_version_id))
            prov = provenance(db, user, job.project_id, contract.get("dataset_source") or "Docking adapter", molecule.registry_id, "computational_docking_pose",
                              molecule_version=str(version.version), target_version=target.version, model_version=selected_model["version"], dataset_version=contract.get("dataset_version"), content_hash=stored.sha256)
            db.add(Conformer(organisation_id=user.organisation_id, project_id=job.project_id, molecule_version_id=version.id, protein_id=protein.id,
                             object_key=stored.key, method=f"Scientific docking adapter {selected_model['version']}", is_docking_pose=True, provenance_id=prov.id,
                             validation_status="computational_docking_pose"))
            coordinate_key = stored.key
            aligned_protein_id = protein.id
            output.data["docking_pose"] = {"object_key": stored.key, "sha256": stored.sha256, "protein_id": protein.id}
        if output.data.get("atom_overlays") or output.data.get("interactions"):
            from .science.chemistry import parse_mol_coordinates
            import hashlib
            if not coordinate_key:
                raise HTTPException(422, "Graphical annotations require a pinned molecular coordinate file.")
            content = storage.read(coordinate_key)
            checksum = hashlib.sha256(content).hexdigest()
            for annotation in output.data.get("atom_overlays", []) + output.data.get("interactions", []):
                if annotation.get("coordinate_sha256") != checksum:
                    raise HTTPException(422, "Annotation provenance differs from the molecular coordinate file.")
            protein_coordinates = None
            if output.data.get("interactions") and aligned_protein_id:
                protein = db.scalar(select(Protein).where(Protein.id == aligned_protein_id, Protein.organisation_id == user.organisation_id, Protein.project_id == job.project_id))
                if protein and protein.object_key:
                    protein_coordinates = structure_coordinates(storage.read(protein.object_key).decode("utf-8-sig"), protein.format)
            validate_graphics(output.data, parse_mol_coordinates(content.decode()), protein_coordinates)
        for predicted in output.predictions:
            prov = provenance(db, user, job.project_id, predicted.dataset_source, molecule.registry_id, predicted.validation_status,
                              molecule_version=str(version.version), target_version=target.version if target else None, model_version=predicted.model_version,
                              dataset_version=predicted.dataset_version, source_timestamp=predicted.timestamp, details={"job_id": job.id, "property": predicted.property})
            fields = predicted.model_dump(exclude={"timestamp", "validation_status"})
            db.add(Prediction(**fields, organisation_id=user.organisation_id, project_id=job.project_id, molecule_id=molecule.id,
                              molecule_version_id=version.id, target_id=target.id if target else None, model_version_id=model_version_id,
                              job_id=job.id, provenance_id=prov.id, validation_status=predicted.validation_status))
        if job.kind == "descriptors" and version.version == molecule.current_version:
            molecule.descriptors = output.data.get("descriptors", {})
            molecule.molecular_weight = output.data.get("molecular_weight")
            molecule.formula = output.data.get("formula")
            molecule.inchikey = output.data.get("inchikey")
            molecule.scaffold = output.data.get("scaffold")
            molecule.validation_status = "chemical_identity_validated"
    return output.model_dump()


def run_claimed(job_id: str, worker_id: str) -> None:
    heartbeat_stop = threading.Event()
    def heartbeat():
        while not heartbeat_stop.wait(max(5, get_settings().job_lease_seconds // 3)):
            try:
                with SessionLocal() as db:
                    db.execute(update(Job).where(Job.id == job_id, Job.status == "running", Job.lease_owner == worker_id)
                               .values(lease_expires_at=utc_now() + timedelta(seconds=get_settings().job_lease_seconds)))
                    db.commit()
            except Exception:
                logger.exception("Job heartbeat failed")
    heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
    heartbeat_thread.start()
    try:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if job is None or job.lease_owner != worker_id or job.status != "running":
                return
            output = execute_job(db, job)
            # A cancellation may arrive in another transaction while the engine is running.
            db.refresh(job, attribute_names=["cancel_requested", "status", "lease_owner"])
            if job.lease_owner != worker_id or job.status != "running":
                db.rollback()
                return
            if job.cancel_requested:
                db.rollback()
                db.execute(update(Job).where(Job.id == job_id, Job.lease_owner == worker_id).values(status="cancelled", completed_at=utc_now(), lease_owner=None, lease_expires_at=None))
                db.commit()
                return
            job.output = output
            if job.kind in {"response_simulation", "structure_transform"} and output.get("status") == "completed":
                job.validation_status = "simulation"
                record = db.get(Provenance, job.provenance_id)
                record.validation_status = "simulation"
                record.model_version = output["data"].get("software") or output["data"].get("version")
            job.status = "failed" if output.get("status") == "failed" else "completed"
            job.error = output.get("message") if job.status == "failed" else None
            job.progress = 100
            job.completed_at = utc_now()
            job.lease_owner, job.lease_expires_at = None, None
            user = db.get(User, job.requested_by)
            audit(db, user, f"job.{job.status}", "job", job.id, {"kind": job.kind, "scientific_status": output.get("status")}, job.project_id)
            db.add(Notification(organisation_id=job.organisation_id, user_id=job.requested_by, project_id=job.project_id,
                                title=f"{job.kind.replace('_', ' ').title()} job {job.status}", message=output.get("message", "Open the analysis queue to inspect the result."), href="/analysis"))
            db.commit()
    except Exception as error:
        logger.exception("Scientific job failed")
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if job and job.lease_owner == worker_id and job.status == "running":
                job.status = "retrying" if job.attempts < job.max_attempts else "failed"
                job.error = f"{type(error).__name__}. Inspect server logs and retry after correcting the input or integration."
                job.lease_owner, job.lease_expires_at = None, None
                job.completed_at = utc_now() if job.status == "failed" else None
                user = db.get(User, job.requested_by)
                audit(db, user, f"job.{job.status}", "job", job.id, {"kind": job.kind, "error_type": type(error).__name__}, job.project_id)
                db.commit()
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=2)


def worker_loop(stop: threading.Event | None = None) -> None:
    worker_id = str(uuid4())
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            with SessionLocal() as db:
                recover_jobs(db)
                job_id = claim_job(db, worker_id)
            if job_id:
                run_claimed(job_id, worker_id)
            else:
                stop.wait(get_settings().worker_poll_seconds)
        except Exception:
            logger.exception("Worker polling failed")
            stop.wait(3)


if __name__ == "__main__":
    worker_loop()
