import math

from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from ..models import Dataset, ModelVersion, Molecule, MoleculeVersion, Prediction, RoutingDecision, ScientificModel, Target, User
from ..repository import provenance, scoped_query
from ..security import audit
from .chemistry import feature_version, profile_smiles
from .services import capabilities


def order_eligible(candidates: list[dict]) -> list[dict]:
    ordered = sorted((candidate for candidate in candidates if candidate["compatible"]), key=lambda candidate: (
        candidate["runtime_seconds"] if candidate["runtime_seconds"] is not None else float("inf"),
        candidate["cost_usd"] if candidate["cost_usd"] is not None else float("inf"), candidate["name"], candidate["version"]))
    cohorts: dict[tuple, list[int]] = {}
    for index, candidate in enumerate(ordered):
        validation = candidate["validation"]
        comparison = validation.get("comparison_key")
        model_metrics = validation.get("metrics")
        fold = model_metrics.get("validation") if isinstance(model_metrics, dict) else None
        if not isinstance(comparison, str) or not comparison or not isinstance(fold, dict):
            continue
        rmse = fold.get("rmse")
        roc_auc = fold.get("roc_auc")
        if isinstance(rmse, (int, float)) and math.isfinite(rmse) and rmse >= 0:
            cohorts.setdefault((comparison, str(validation.get("unit")), "regression"), []).append(index)
        elif isinstance(roc_auc, (int, float)) and math.isfinite(roc_auc):
            cohorts.setdefault((comparison, str(validation.get("unit")), "classification"), []).append(index)
    for (_, _, kind), indexes in cohorts.items():
        if kind == "classification":
            qualified = sorted(
                (ordered[index] for index in indexes),
                key=lambda c: (
                    -c["validation"]["metrics"]["validation"]["roc_auc"],
                    c["validation"]["metrics"]["validation"].get("brier_score") or 1.0,
                ),
            )
        else:
            qualified = sorted(
                (ordered[index] for index in indexes),
                key=lambda candidate: (
                    candidate["validation"]["metrics"]["validation"]["rmse"],
                    candidate["uncertainty"] if candidate["uncertainty"] is not None else float("inf"),
                ),
            )
        for index, candidate in zip(indexes, qualified):
            ordered[index] = candidate
    return ordered


def route_model(db: Session, user: User, molecule: Molecule, target: Target | None, property_name: str, *,
                molecular_version: MoleculeVersion | None = None, service: str | None = None) -> RoutingDecision:
    if molecular_version is None:
        molecular_version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == molecule.current_version))
    smiles = molecular_version.smiles if molecular_version else molecule.smiles
    version_number = molecular_version.version if molecular_version else molecule.current_version
    profile = profile_smiles(smiles) if smiles else {"validation_status": "missing_structure", "descriptors": {}}
    candidates = []
    local_status = {cap.service: cap.status.value for cap in capabilities()}
    models = scoped_query(db, ScientificModel, user).where(or_(ScientificModel.project_id.is_(None), ScientificModel.project_id == molecule.project_id))
    if service:
        models = models.where(ScientificModel.service == service)
    for model in db.scalars(models):
        if property_name not in model.supported_properties:
            continue
        for version in db.scalars(scoped_query(db, ModelVersion, user).where(ModelVersion.model_id == model.id)):
            reasons = []
            deterministic = version.validation.get("kind") == "deterministic_calculation"
            baseline = bool(version.artifact_key and version.validation.get("kind") == "trained_local_baseline" and
                            version.validation_status in {"computationally_evaluated_baseline", "scientifically_validated"})
            if deterministic and local_status.get(model.service) != "CONNECTED":
                reasons.append("The installed deterministic engine is unavailable")
            if baseline and not feature_version():
                reasons.append("The baseline's RDKit feature engine is unavailable")
            if version.deployment_status != "connected":
                reasons.append("Engine or model artifact is unavailable")
            if not smiles:
                reasons.append("Molecular structure has not been imported")
            if not (deterministic or baseline) and version.validation_status != "scientifically_validated":
                reasons.append("Independent scientific validation is missing")
            if not deterministic and not version.applicability:
                reasons.append("Applicability domain is unassessed")
            target_symbols = version.applicability.get("target_symbols") or []
            if target_symbols and (not isinstance(target_symbols, list) or target is None or target.symbol not in target_symbols):
                reasons.append("Target is outside the supported domain")
            pinned_target = version.applicability.get("target_id")
            if pinned_target and (target is None or pinned_target != target.id):
                reasons.append("The model is pinned to a different biological target")
            required = version.applicability.get("required_features") or []
            if not isinstance(required, list):
                reasons.append("The model's required features are invalid")
                required = []
            if (baseline or "verified_chemical_structure" in required) and profile["validation_status"] != "chemical_identity_validated":
                reasons.append("Verified chemical features are required")
            if "target" in required and target is None:
                reasons.append("A target context is required")
            descriptors = profile.get("descriptors", {})
            descriptor_ranges = version.applicability.get("descriptor_ranges", {})
            for descriptor, bounds in descriptor_ranges.items() if isinstance(descriptor_ranges, dict) else ():
                value = descriptors.get(descriptor, {}).get("value")
                lo = bounds.get("min", float("-inf")) if isinstance(bounds, dict) else None
                hi = bounds.get("max", float("inf")) if isinstance(bounds, dict) else None
                if value is None or not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)) or not lo <= value <= hi:
                    reasons.append(f"{descriptor} is outside the validated applicability range")
            calibrated = deterministic or baseline or version.calibration.get("status") == "validated"
            if not calibrated:
                reasons.append("Uncertainty calibration is unvalidated")
            prior = db.scalar(select(Prediction).where(Prediction.molecule_version_id == (molecular_version.id if molecular_version else ""), Prediction.model_version_id == version.id,
                              Prediction.property == property_name, Prediction.target_id == (target.id if target else None), Prediction.status == "completed").order_by(Prediction.created_at.desc()))
            if not (deterministic or baseline) and version.validation.get("scaffold_split") is None:
                reasons.append("Scaffold split evidence is missing")
            candidates.append({"model_id": model.id, "model_version_id": version.id, "name": model.name, "version": version.version,
                               "service": model.service, "compatible": not reasons, "reasons": reasons,
                               "origin": "trained_local_baseline" if baseline else "deterministic_calculation" if deterministic else "external_adapter",
                               "runtime_seconds": version.runtime_seconds, "cost_usd": version.cost_usd,
                               "validation": version.validation, "calibration": version.calibration, "applicability": version.applicability,
                               "uncertainty": prior.uncertainty if prior and prior.calibration_status == "validated" and prior.ood_status == "in_domain" else None,
                               "cached_value": prior.value if prior else None, "cached_unit": prior.unit if prior else None, "disagreement": None})
    eligible = order_eligible(candidates)
    selected = eligible[0] if eligible else None
    comparable = [candidate for candidate in eligible if candidate.get("cached_value") is not None]
    disagreement = None
    if len(comparable) > 1 and len({candidate["cached_unit"] for candidate in comparable}) == 1:
        disagreement = max(candidate["cached_value"] for candidate in comparable) - min(candidate["cached_value"] for candidate in comparable)
    explanation = (f"Selected {selected['name']} {selected['version']} based on compatible inputs and evidence. Validation RMSE orders comparable holdouts. Runtime and cost order the remaining alternatives." if selected else
                   "No model satisfies the structure, target, deployment, applicability and scientific-validation requirements. Import the structure and connect a validated model.")
    record_provenance = provenance(db, user, molecule.project_id, "MolecuLens adaptive router", molecule.registry_id,
                                  "computational_decision", molecule_version=str(version_number), target_version=target.version if target else None,
                                  model_version=selected["version"] if selected else None,
                                  details={"property": property_name, "candidate_model_count": len(candidates)})
    decision = RoutingDecision(organisation_id=user.organisation_id, project_id=molecule.project_id, molecule_id=molecule.id,
                               target_id=target.id if target else None, property=property_name,
                               selected_model_version_id=selected["model_version_id"] if selected else None,
                               evidence={"profile": profile, "molecule_version": version_number, "target": {"symbol": target.symbol, "version": target.version, "family": target.family} if target else None,
                                         "candidates": candidates, "selected": selected, "alternatives": eligible[1:], "model_disagreement": disagreement,
                                         "disagreement_method": "Range of compatible cached predictions in the same unit" if disagreement is not None else "unassessed",
                                         "uncertainty": selected["uncertainty"] if selected else None,
                                         "selection_policy": "Project and feature eligibility, validation RMSE only on comparable holdouts, then runtime and cost. Inference can fall back to another eligible model."},
                               explanation=explanation, provenance_id=record_provenance.id, validation_status="computational_decision")
    db.add(decision)
    db.flush()
    audit(db, user, "router.selected" if selected else "router.unavailable", "routing_decision", decision.id,
          {"property": property_name, "selected_model": selected["name"] if selected else None}, molecule.project_id)
    return decision
