import math
from collections import defaultdict
from statistics import stdev
from typing import Literal

from pydantic import Field
from sqlalchemy import select

from ..models import Candidate, Experiment, ExperimentResult, ModelVersion, Molecule, MoleculeVersion, Prediction
from ..repository import scoped_query
from ..schemas import StrictSchema
from .chemistry import feature_version, morgan_bitset, tanimoto
from .selection import information_gain


class AcquisitionParameters(StrictSchema):
    strategy: Literal["information_gain", "uncertainty", "committee", "diversity", "expected_improvement", "pareto_uncertainty"] = "information_gain"
    property: str = Field(min_length=1, max_length=100)
    measurement_unit: str = Field(min_length=1, max_length=64)
    measurement_noise_variance: float | None = Field(default=None, gt=0)
    uncertainty_kind: Literal["gaussian", "conformal"] = "gaussian"
    direction: Literal["maximize", "minimize"] = "maximize"
    reference_experiment_id: str | None = None
    count: int = Field(default=20, ge=1, le=50)


def expected_improvement(value: float, sigma: float, reference: float, direction: str) -> float:
    improvement = value - reference if direction == "maximize" else reference - value
    if sigma == 0:
        return max(0.0, improvement)
    z = improvement / sigma
    probability = .5 * math.erfc(-z / math.sqrt(2.0))
    density = math.exp(-.5 * z * z) / math.sqrt(2.0 * math.pi)
    return max(0.0, improvement * probability + sigma * density)


def acquisition(db, user, project_id: str, parameters: AcquisitionParameters, target_id: str | None) -> dict:
    strategy = parameters.strategy
    scoped = scoped_query(db, Prediction, user, project_id).where(
        Prediction.status == "completed", Prediction.target_id == target_id, Prediction.property == parameters.property,
        Prediction.unit == parameters.measurement_unit, Prediction.validation_status == "computational_prediction",
        Prediction.ood_status == "in_domain",
    ).order_by(Prediction.created_at.desc()).limit(2000)
    groups = defaultdict(list)
    for prediction in db.scalars(scoped):
        molecule = db.get(Molecule, prediction.molecule_id)
        version = db.get(MoleculeVersion, prediction.molecule_version_id)
        model = db.get(ModelVersion, prediction.model_version_id) if prediction.model_version_id else None
        if not molecule or not version or version.version != molecule.current_version:
            continue
        if prediction.value is None or not math.isfinite(prediction.value) or not model:
            continue
        gaussian = (model.validation_status == "scientifically_validated" and model.calibration.get("status") == "validated" and
                    prediction.calibration_status == "validated" and prediction.uncertainty_method in {"standard_deviation", "gaussian_standard_deviation"})
        conformal = (model.validation_status == "computationally_evaluated_baseline" and model.calibration.get("status") == "split_conformal"
                     and prediction.calibration_status == "split_conformal")
        if gaussian or conformal:
            groups[version.id].append((prediction, molecule, version, gaussian, conformal))
    reference_records = []
    if strategy == "expected_improvement" and parameters.reference_experiment_id:
        experiment = db.scalar(scoped_query(db, Experiment, user, project_id).where(
            Experiment.id == parameters.reference_experiment_id, Experiment.target_id == target_id,
            Experiment.property == parameters.property, Experiment.unit == parameters.measurement_unit))
        if experiment:
            reference_records = list(db.scalars(scoped_query(db, ExperimentResult, user, project_id).where(
                ExperimentResult.experiment_id == experiment.id, ExperimentResult.quality_status == "accepted",
                ExperimentResult.validation_status == "experimental")))
    reference = (max if parameters.direction == "maximize" else min)(reference_records, key=lambda row: row.value) if reference_records else None
    pareto_versions = set()
    if strategy == "pareto_uncertainty":
        pareto_versions = {candidate.molecule_version_id for candidate in db.scalars(scoped_query(db, Candidate, user, project_id).where(Candidate.rank == 1))
                           if candidate.scores.get("target_id") == target_id and candidate.status != "rejected"}
    recommendations = []
    fingerprints = {}
    for version_id, items in groups.items():
        prediction, molecule, version, _, _ = items[0]
        ids = [prediction.id]
        score = None
        units = parameters.measurement_unit
        if strategy == "diversity":
            if not feature_version() or not version.smiles:
                continue
            fingerprints[version_id] = morgan_bitset(version.smiles)
            score, units = 0, "Tanimoto distance"
        elif strategy == "committee":
            committee = {}
            for item, _, _, _, _ in items:
                committee.setdefault(item.model_version_id, item)
            if len(committee) >= 2:
                score = stdev(item.value for item in committee.values())
                ids = [item.id for item in committee.values()]
        else:
            for prediction, _, _, gaussian, conformal in items:
                uncertainty = prediction.uncertainty
                if uncertainty is None or not math.isfinite(uncertainty) or uncertainty < 0:
                    continue
                if strategy == "information_gain" and gaussian:
                    score, units = information_gain(uncertainty, parameters.measurement_noise_variance, True), "nats"
                elif strategy == "expected_improvement" and gaussian and reference:
                    score = expected_improvement(prediction.value, uncertainty, reference.value, parameters.direction)
                elif strategy in {"uncertainty", "pareto_uncertainty"} and (gaussian if parameters.uncertainty_kind == "gaussian" else conformal):
                    if strategy == "uncertainty" or version_id in pareto_versions:
                        score = uncertainty
                if score is not None:
                    ids = [prediction.id]
                    break
        if score is not None and math.isfinite(score):
            recommendations.append({"prediction_id": prediction.id, "evidence_prediction_ids": ids, "molecule_id": molecule.id, "name": molecule.name,
                                    "molecule_version_id": version_id, "property": prediction.property, "score": score, "unit": units,
                                    "information_gain": score if strategy == "information_gain" else None, "model_version": prediction.model_version,
                                    "target_id": prediction.target_id})
    if fingerprints and recommendations:
        remaining = sorted(recommendations, key=lambda item: item["molecule_version_id"])
        recommendations = [remaining.pop(0)]
        recommendations[0]["score"] = None
        distances = {item["molecule_version_id"]: 1.0 for item in remaining}
        while remaining and len(recommendations) < parameters.count:
            previous = fingerprints[recommendations[-1]["molecule_version_id"]]
            for key in distances:
                distances[key] = min(distances[key], 1 - tanimoto(previous, fingerprints[key]))
            best = max(remaining, key=lambda item: distances[item["molecule_version_id"]])
            best["score"] = distances.pop(best["molecule_version_id"])
            remaining.remove(best)
            recommendations.append(best)
    else:
        recommendations.sort(key=lambda item: item["score"], reverse=True)
    limitations = {
        "information_gain": "Requires calibrated Gaussian standard deviation and positive assay-noise variance.",
        "uncertainty": "Compares like uncertainty methods in one endpoint and unit.",
        "committee": "Spread across distinct eligible model versions measures disagreement, not calibrated uncertainty.",
        "diversity": "Deterministic MaxMin Morgan selection among eligible predicted structures. The first item is the seed.",
        "expected_improvement": "Requires Gaussian uncertainty and a QC-accepted experimental observation from the selected reference experiment.",
        "pareto_uncertainty": "Reviews uncertainty among current Pareto-front candidates in the same target context.",
    }
    return {"status": "completed" if recommendations else "unavailable", "service": "active_learning",
            "message": "Acquisition recommendations calculated." if recommendations else "No candidates met this strategy's evidence requirements.",
            "data": {"strategy": strategy, "recommendations": recommendations[:parameters.count],
                     "reference_result_id": reference.id if reference else None},
            "limitations": [limitations[strategy]]}
