import importlib.util
from datetime import datetime, timezone
import httpx
from .contracts import Capability, IntegrationStatus, MolecularInput, ScientificPrediction, ServiceOutput
from .chemistry import RDKIT_AVAILABLE, RDKIT_STATUS, feature_version, profile_smiles
from ..config import get_settings


SERVICE_DEFINITIONS = {
    "descriptors": ("Molecular descriptors", ["molecular_weight", "logp", "tpsa", "hbd", "hba", "rotatable_bonds", "heavy_atoms", "rings", "fraction_csp3"], "Deterministic structure-derived descriptors. Crippen logP is a calculated estimate."),
    "fingerprints": ("Molecular fingerprints", ["morgan_fingerprint", "similarity"], "Morgan radius-2, 2,048-bit structural fingerprints."),
    "conformers": ("3D conformers", ["conformer"], "ETKDGv3 conformers with a pinned random seed and force-field relaxation."),
    "activity": ("Target activity", ["pIC50", "pKi", "pKd"], "Assay- and target-specific activity inference."),
    "binding": ("Binding affinity", ["binding_affinity"], "Binding requires a validated, target-compatible predictor."),
    "selectivity": ("Selectivity and off-targets", ["selectivity", "off_target_risk"], "Compares supported targets using assay-compatible evidence."),
    "admet": ("ADMET panel", ["absorption", "distribution", "metabolism", "excretion"], "Endpoints require independent validated models and applicability evidence."),
    "toxicity": ("Toxicity endpoints", ["herg", "hepatotoxicity", "ames"], "Preclinical endpoint predictions cannot establish clinical safety."),
    "solubility": ("Aqueous solubility", ["logS"], "Solubility depends on pH, temperature, form and experimental conditions."),
    "permeability": ("Permeability", ["caco2", "pampa"], "Assay-specific permeability requires calibrated reference data."),
    "stability": ("Molecular stability", ["microsomal_half_life", "chemical_stability"], "Chemical and metabolic stability use distinct datasets."),
    "pkpd": ("PK/PD and physiological response", ["clearance", "exposure", "response"], "Requires species, dosing and validated mechanistic or statistical models."),
    "docking": ("Protein–ligand docking", ["docking_score", "docking_pose"], "Requires a prepared protein, ligand, search box and installed docking engine."),
    "synthesis": ("Synthesis feasibility", ["synthesis_feasibility"], "Descriptors alone do not establish synthetic accessibility or material availability."),
    "reaction": ("Reaction prediction", ["reaction_product", "yield", "side_product_risk"], "Requires a validated reaction engine and fully specified conditions."),
    "retrosynthesis": ("Retrosynthesis", ["synthesis_route"], "Route proposals require a chemistry engine and human review."),
    "uncertainty": ("Prediction uncertainty", ["epistemic", "aleatoric"], "Requires an uncertainty-capable model and independent coverage validation."),
    "calibration": ("Calibration", ["coverage", "calibration_error"], "Requires versioned holdout observations with compatible assay definitions."),
    "ood": ("Applicability and OOD", ["ood_distance", "applicability"], "Requires the selected model's reference domain and threshold evidence."),
    "activity_cliffs": ("Activity-cliff analysis", ["activity_cliff"], "Uses structure similarity and comparable experimental activity measurements."),
    "ranking": ("Candidate ranking", ["pareto_rank", "diversity"], "Ranks available evidence. Missing hard-filter measurements exclude candidates."),
    "active_learning": ("Active learning", ["information_gain"], "Information gain requires calibrated predictive uncertainty and measurement noise."),
    "generation": ("Target-guided molecular design", ["generated_molecules"], "Generation requires a configured engine. Every generated molecule remains experimentally unvalidated."),
}


def capabilities(db=None, user=None) -> list[Capability]:
    settings = get_settings()
    features = feature_version()
    output = []
    for service, (name, properties, description) in SERVICE_DEFINITIONS.items():
        local = service in {"descriptors", "fingerprints", "conformers", "activity_cliffs"}
        infrastructure = service in {"ranking", "active_learning"}
        available_engine = features if service != "conformers" or RDKIT_AVAILABLE else None
        if infrastructure or (local and available_engine):
            status = IntegrationStatus.CONNECTED
            engine = "Nexus evidence algorithms" if infrastructure else "RDKit" if RDKIT_AVAILABLE else "RDKit WASM"
            version = available_engine if local else "1.0.0"
            setup = "Provide versioned, compatible input evidence."
        elif local:
            status, engine, version = IntegrationStatus.BLOCKED, None, None
            setup = RDKIT_STATUS
        elif settings.scientific_adapter_url:
            status, engine, version = IntegrationStatus.VALIDATION, "External adapter", None
            setup = "Register and validate each model version before routing predictions."
        else:
            status, engine, version = IntegrationStatus.CREDENTIALS, None, None
            setup = "Configure NEXUS_SCIENTIFIC_ADAPTER_URL and NEXUS_SCIENTIFIC_ADAPTER_KEY, then register validated model versions."
        output.append(Capability(service=service, name=name, status=status, engine=engine, version=version,
                                 properties=properties, description=description, limitation=description, setup=setup))
    if db is not None and user is not None:
        from sqlalchemy import select
        from ..models import ModelVersion, ScientificModel
        from ..repository import scoped_query
        for model in db.scalars(scoped_query(db, ScientificModel, user)):
            validated = ["scientifically_validated"]
            if features:
                validated.append("computationally_evaluated_baseline")
            ready = db.scalar(scoped_query(db, ModelVersion, user).where(ModelVersion.model_id == model.id, ModelVersion.deployment_status == "connected", ModelVersion.validation_status.in_(validated)))
            if ready:
                for capability in output:
                    if capability.service == model.service:
                        capability.status = IntegrationStatus.CONNECTED
                        capability.engine = model.name
                        capability.version = ready.version
    output.extend([
        Capability(service="public_sources", name="Public scientific sources", status=IntegrationStatus.CONNECTED if settings.enable_public_downloads else IntegrationStatus.BLOCKED,
                   properties=["pubchem", "chembl", "pdb"], description="Verified, source-linked imports from public endpoints.",
                   limitation="This environment has restricted network access. Unretrieved data remains unavailable.", setup="Enable public downloads on a network-enabled host."),
        Capability(service="arvr", name="AR/VR", status=IntegrationStatus.FUTURE, properties=[], description="Immersive molecular interfaces.", limitation="Future integration.", setup="Future extension."),
        Capability(service="robotics", name="Robotic laboratory control", status=IntegrationStatus.FUTURE, properties=[], description="Laboratory actuation.", limitation="Future integration.", setup="Future extension."),
    ])
    return output


def unavailable(service: str, reason: str | None = None) -> ServiceOutput:
    capability = next(cap for cap in capabilities() if cap.service == service)
    return ServiceOutput(status="unavailable", service=service, message=reason or capability.setup,
                         data={"integration_status": capability.status.value}, limitations=[capability.limitation])


def descriptor_result(input_data: MolecularInput) -> ServiceOutput:
    if not feature_version() or input_data.smiles is None:
        return unavailable("descriptors", "A chemically validated structure and RDKit are required for descriptor calculation.")
    profile = profile_smiles(input_data.smiles)
    predictions = []
    for property_name, measurement in profile["descriptors"].items():
        predictions.append(ScientificPrediction(
            property=property_name, value=measurement["value"], unit=measurement["unit"],
            confidence=None, uncertainty=None, model_name="RDKit deterministic descriptors", model_version=profile["engine"],
            dataset_source="Structure-derived calculation. No training dataset.", dataset_version="not applicable",
            ood_status="not applicable to deterministic descriptors", calibration_status="not applicable to deterministic descriptors",
            model_disagreement=None, timestamp=datetime.now(timezone.utc).isoformat(),
            recommended_action="Interpret the descriptor with assay-specific evidence. Experimental validation required for biological properties.",
            explanation="Calculated from the registered, versioned chemical structure. LogP uses the Crippen fragment method.",
            status="completed", validation_status="computational_calculation",
        ))
    return ServiceOutput(status="completed", service="descriptors", message="Versioned molecular descriptors calculated.", predictions=predictions, data=profile,
                         limitations=["Descriptors do not predict target affinity, clinical safety or measured solubility."])


def call_service(service: str, input_data: MolecularInput, selected_model: dict | None = None, api_key: str | None = None) -> ServiceOutput:
    if service == "descriptors":
        return descriptor_result(input_data)
    settings = get_settings()
    if not settings.scientific_adapter_url or selected_model is None:
        return unavailable(service, "Configure a scientifically validated, compatible model version before running this service.")
    try:
        response = httpx.post(
            f"{settings.scientific_adapter_url.rstrip('/')}/v1/{service}",
            json={"input": input_data.model_dump(), "model": selected_model},
            headers={"Authorization": f"Bearer {api_key or settings.scientific_adapter_key}"}, timeout=45,
        )
        response.raise_for_status()
        output = ServiceOutput.model_validate(response.json())
        if output.service != service or output.status not in {"completed", "failed", "unavailable"}:
            raise ValueError("Scientific service and outcome status do not match the request.")
        for prediction in output.predictions:
            if prediction.status == "completed" and prediction.value is None:
                raise ValueError("A completed prediction requires a value.")
            if prediction.model_version != selected_model["version"]:
                raise ValueError("The model returned an unpinned version.")
            if not prediction.dataset_source or not prediction.dataset_version:
                raise ValueError("Prediction dataset provenance is required.")
            if selected_model.get("dataset_version") and prediction.dataset_version != selected_model["dataset_version"]:
                raise ValueError("The dataset version differs from the pinned model dataset.")
            if selected_model.get("properties") and prediction.property not in selected_model["properties"]:
                raise ValueError("The model returned an unsupported property.")
            if prediction.validation_status != "computational_prediction":
                raise ValueError("Model inference must be labelled as a computational prediction.")
            timestamp = datetime.fromisoformat(prediction.timestamp.replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                raise ValueError("The prediction timestamp must include its timezone.")
        return output
    except (httpx.HTTPError, ValueError) as error:
        return ServiceOutput(status="failed", service=service, message=f"Scientific adapter failed its response or provenance contract. {type(error).__name__}", limitations=["No result has been substituted."])


def adapter_credential(db, user) -> str | None:
    from sqlalchemy import select
    from ..models import IntegrationSecret
    from cryptography.fernet import Fernet
    secret = db.scalar(select(IntegrationSecret).where(IntegrationSecret.organisation_id == user.organisation_id, IntegrationSecret.service == "scientific-adapter"))
    if secret is None:
        return None
    key = get_settings().secrets_key
    if not key:
        return None
    return Fernet(key.encode()).decrypt(secret.encrypted_value.encode()).decode()


def model_contract(db, version) -> dict:
    from ..models import Dataset, ScientificModel
    model = db.get(ScientificModel, version.model_id)
    dataset = db.get(Dataset, version.dataset_id) if version.dataset_id else None
    return {"version": version.version, "id": version.id, "dataset_id": version.dataset_id,
            "dataset_version": dataset.version if dataset else None, "dataset_source": dataset.source_url if dataset else None, "properties": model.supported_properties}


def compatible_service_version(db, user, service: str, target=None):
    from ..models import ModelVersion, ScientificModel
    from ..repository import scoped_query
    for model in db.scalars(scoped_query(db, ScientificModel, user).where(ScientificModel.service == service)):
        versions = db.scalars(scoped_query(db, ModelVersion, user).where(ModelVersion.model_id == model.id, ModelVersion.deployment_status == "connected", ModelVersion.validation_status == "scientifically_validated"))
        for version in versions:
            symbols = version.applicability.get("target_symbols", [])
            if version.calibration.get("status") == "validated" and version.applicability and (not symbols or target is not None and target.symbol in symbols):
                return version
    return None
