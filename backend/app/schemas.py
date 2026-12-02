from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
import math


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)

    @model_validator(mode="after")
    def bounded_json_inputs(self):
        stack = [(self.model_dump(), 0)]
        visited = 0
        while stack:
            value, depth = stack.pop()
            visited += 1
            if visited > 20000 or depth > 16:
                raise ValueError("Scientific input metadata exceeds the size or nesting limit.")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("Scientific values must be finite numbers.")
            if isinstance(value, dict):
                stack.extend((item, depth + 1) for item in value.values())
            elif isinstance(value, list):
                stack.extend((item, depth + 1) for item in value)
        return self


class Login(StrictSchema):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class ProjectCreate(StrictSchema):
    name: str = Field(min_length=2, max_length=200)
    disease_area: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=6000)
    objectives: dict = Field(default_factory=dict)


class ProjectUpdate(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    disease_area: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=6000)
    objectives: dict | None = None
    status: Literal["active", "paused", "archived"] | None = None


class TargetCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=2, max_length=200)
    symbol: str = Field(min_length=1, max_length=64)
    family: str = Field(default="", max_length=200)
    organism: str = Field(default="Homo sapiens", max_length=200)
    uniprot_id: str | None = None
    description: str = Field(default="", max_length=6000)
    source_url: str = Field(default="user-entered", max_length=2000)
    mutations: list[str] = Field(default_factory=list, max_length=100)


class MoleculeCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    smiles: str = Field(min_length=1, max_length=5000)
    source_url: str = Field(default="user-entered", max_length=2000)
    source_identifier: str = Field(default="", max_length=300)
    tags: list[str] = Field(default_factory=list, max_length=40)


class MoleculeUpdate(StrictSchema):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    tags: list[str] | None = Field(default=None, max_length=40)
    collections: list[str] | None = Field(default=None, max_length=40)
    status: Literal["registered", "accepted", "rejected", "shortlisted", "review", "archived"] | None = None


class MoleculeModify(StrictSchema):
    smiles: str = Field(min_length=1, max_length=5000)
    reason: str = Field(min_length=5, max_length=2000)
    base_version: int | None = Field(default=None, ge=1)


class JobCreate(StrictSchema):
    kind: Literal["descriptors", "fingerprints", "conformers", "activity", "binding", "selectivity", "admet", "toxicity", "solubility", "permeability", "stability", "pkpd", "docking", "synthesis", "reaction", "retrosynthesis", "uncertainty", "calibration", "ood", "activity_cliffs", "ranking", "active_learning", "generation", "public_import", "feedback", "structure_transform", "response_simulation", "train_baselines"]
    project_id: str
    molecule_id: str | None = None
    molecule_version: int | None = Field(default=None, ge=1)
    target_id: str | None = None
    pocket_id: str | None = None
    reaction_id: str | None = None
    parameters: dict = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=200)


class RouterRequest(StrictSchema):
    project_id: str
    molecule_id: str
    molecule_version: int | None = Field(default=None, ge=1)
    target_id: str | None = None
    property: str = Field(min_length=1, max_length=100)


class RouterOverride(StrictSchema):
    model_version_id: str
    reason: str = Field(min_length=10, max_length=2000)


class CandidateCreate(StrictSchema):
    project_id: str
    molecule_id: str
    molecule_version: int | None = Field(default=None, ge=1)
    category: Literal["review", "high_potential", "diverse", "informative", "negative_control"] = "review"
    scientific_reason: str = Field(min_length=5, max_length=4000)


class ApprovalRequest(StrictSchema):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=5, max_length=4000)
    confirmed: bool


class ExperimentCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=2, max_length=200)
    molecule_id: str
    molecule_version: int | None = Field(default=None, ge=1)
    target_id: str | None = None
    prediction_id: str | None = None
    candidate_id: str | None = None
    property: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=64)
    scientific_reason: str = Field(min_length=10, max_length=6000)
    protocol: str = Field(min_length=10, max_length=20000)
    cost_usd: float | None = Field(default=None, ge=0, le=100000000)
    duration_hours: float | None = Field(default=None, gt=0, le=100000)
    risk: str = Field(default="Requires protocol review", max_length=4000)


class ExperimentState(StrictSchema):
    status: Literal["running", "cancelled"]
    reason: str = Field(min_length=5, max_length=2000)
    confirmed: bool


class ResultCreate(StrictSchema):
    value: float
    unit: str = Field(min_length=1, max_length=64)
    replicate: int = Field(default=1, ge=1, le=10000)
    notes: str = Field(default="", max_length=6000)
    source_identifier: str = Field(min_length=3, max_length=300)
    evidence_kind: Literal["experimental", "computational_validation", "development_fixture"] = "experimental"


class QCRequest(StrictSchema):
    quality_status: Literal["accepted", "rejected"]
    reason: str = Field(min_length=5, max_length=2000)


class ReactionCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=2, max_length=200)
    reactants: list[str] = Field(min_length=1, max_length=20)
    products: list[str] = Field(default_factory=list, max_length=20)
    catalysts: list[str] = Field(default_factory=list, max_length=20)
    solvent: str | None = Field(default=None, max_length=200)
    temperature_c: float | None = Field(default=None, ge=-273.15, le=1000)
    pressure_bar: float | None = Field(default=None, gt=0, le=1000)
    duration_hours: float | None = Field(default=None, gt=0, le=100000)
    source_url: str = Field(default="user-entered", max_length=2000)


class ReportCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=2, max_length=200)
    format: Literal["html", "json", "csv"] = "html"


class Preferences(StrictSchema):
    reduced_motion: bool = False
    density: Literal["comfortable", "compact"] = "comfortable"
    default_project_id: str | None = None
    voice_enabled: bool = False
    saved_views: list[dict] = Field(default_factory=list, max_length=30)


class MemberCreate(StrictSchema):
    user_id: str
    role: Literal["member", "lead", "reviewer"] = "member"


class UserCreate(StrictSchema):
    email: str = Field(min_length=3, max_length=320)
    name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=12, max_length=256)
    role: Literal["researcher", "computational_chemist", "medicinal_chemist", "laboratory_operator", "reviewer", "project_manager", "administrator"]


class SecretCreate(StrictSchema):
    service: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9_-]+$")
    value: str = Field(min_length=1, max_length=10000)


class FeedbackReview(StrictSchema):
    action: Literal["request_recalibration", "accept_observation", "investigate_assay"]
    reason: str = Field(min_length=5, max_length=4000)


class DatasetCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=2, max_length=200)
    version: str = Field(min_length=1, max_length=64)
    source_url: str = Field(min_length=5, max_length=2000)
    license: str = Field(min_length=5, max_length=4000)
    record_count: int | None = Field(default=None, ge=0)
    content_hash: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class ModelCreate(StrictSchema):
    project_id: str
    name: str = Field(min_length=2, max_length=200)
    family: str = Field(min_length=2, max_length=200)
    service: str = Field(min_length=2, max_length=64)
    supported_properties: list[str] = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=6000)
    source_url: str = Field(min_length=5, max_length=2000)


class ModelVersionCreate(StrictSchema):
    version: str = Field(min_length=1, max_length=64)
    dataset_id: str
    validation: dict
    calibration: dict
    applicability: dict
    runtime_seconds: float | None = Field(default=None, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)
    source_url: str = Field(min_length=5, max_length=2000)


class AssayCreate(StrictSchema):
    project_id: str
    molecule_id: str
    target_id: str | None = None
    assay_type: str = Field(min_length=2, max_length=200)
    property: str = Field(min_length=1, max_length=100)
    value: float
    unit: str = Field(min_length=1, max_length=64)
    relation: Literal["=", "<", ">", "<=", ">="] = "="
    source_id: str = Field(min_length=2, max_length=200)
    source_url: str = Field(min_length=5, max_length=2000)
    conditions: dict = Field(default_factory=dict)
    evidence_kind: Literal["experimental", "development_fixture"] = "experimental"


class PolicyUpdate(StrictSchema):
    retention_days: int = Field(ge=1, le=36500)
