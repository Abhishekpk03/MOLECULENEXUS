from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


def identifier() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class Record:
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=identifier)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class TenantRecord(Record):
    organisation_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True)


class ScientificRecord(TenantRecord):
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    provenance_id: Mapped[str | None] = mapped_column(ForeignKey("provenance.id"), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(64), default="unvalidated")


class Organisation(Record, Base):
    __tablename__ = "organisations"
    name: Mapped[str] = mapped_column(String(200))
    retention_days: Mapped[int] = mapped_column(Integer, default=365)


class Role(Record, Base):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(64), unique=True)
    permissions: Mapped[list] = mapped_column(JSON, default=list)


class User(TenantRecord, Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email"),)
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(ForeignKey("roles.name"), default="researcher")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)


class AuthSession(TenantRecord, Base):
    __tablename__ = "auth_sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Project(TenantRecord, Base):
    __tablename__ = "projects"
    name: Mapped[str] = mapped_column(String(200))
    disease_area: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    objectives: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(64), default="active")
    workflow_version: Mapped[str] = mapped_column(String(64), default="nexus-workflow-1.0")
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class ProjectMember(TenantRecord, Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String(64), default="member")


class Provenance(TenantRecord, Base):
    __tablename__ = "provenance"
    source: Mapped[str] = mapped_column(Text)
    source_identifier: Mapped[str] = mapped_column(String(300), default="")
    source_timestamp: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    molecule_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dataset_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    workflow_version: Mapped[str] = mapped_column(String(64), default="nexus-workflow-1.0")
    validation_status: Mapped[str] = mapped_column(String(64), default="unvalidated")
    license: Mapped[str] = mapped_column(Text, default="User supplied. Verify source terms before redistribution.")
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class Target(ScientificRecord, Base):
    __tablename__ = "targets"
    name: Mapped[str] = mapped_column(String(200))
    symbol: Mapped[str] = mapped_column(String(64), index=True)
    family: Mapped[str] = mapped_column(String(200), default="")
    organism: Mapped[str] = mapped_column(String(200), default="Homo sapiens")
    uniprot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[str] = mapped_column(String(64), default="1")
    description: Mapped[str] = mapped_column(Text, default="")
    mutations: Mapped[list] = mapped_column(JSON, default=list)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[str] = mapped_column(String(64), default="unassessed")


class Protein(ScientificRecord, Base):
    __tablename__ = "proteins"
    target_id: Mapped[str] = mapped_column(ForeignKey("targets.id"), index=True)
    pdb_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    object_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    format: Mapped[str] = mapped_column(String(16), default="pdb")
    resolution: Mapped[float | None] = mapped_column(Float, nullable=True)
    chain_ids: Mapped[list] = mapped_column(JSON, default=list)
    atom_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(64), default="awaiting_source")


class Pocket(ScientificRecord, Base):
    __tablename__ = "pockets"
    protein_id: Mapped[str] = mapped_column(ForeignKey("proteins.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    residues: Mapped[list] = mapped_column(JSON, default=list)
    center: Mapped[list | None] = mapped_column(JSON, nullable=True)
    method: Mapped[str] = mapped_column(String(200), default="unassigned")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class Molecule(ScientificRecord, Base):
    __tablename__ = "molecules"
    __table_args__ = (UniqueConstraint("organisation_id", "registry_id"), Index("ix_molecules_name", "name"))
    registry_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    smiles: Mapped[str | None] = mapped_column(Text, nullable=True)
    inchikey: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    formula: Mapped[str | None] = mapped_column(String(200), nullable=True)
    molecular_weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    scaffold: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    collections: Mapped[list] = mapped_column(JSON, default=list)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(64), default="registered")
    pubchem_cid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    descriptors: Mapped[dict] = mapped_column(JSON, default=dict)


class MoleculeVersion(ScientificRecord, Base):
    __tablename__ = "molecule_versions"
    __table_args__ = (UniqueConstraint("molecule_id", "version"),)
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    smiles: Mapped[str | None] = mapped_column(Text, nullable=True)
    mol_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sdf_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    svg_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="Initial registration")
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    profile: Mapped[dict] = mapped_column(JSON, default=dict)


class Conformer(ScientificRecord, Base):
    __tablename__ = "conformers"
    molecule_version_id: Mapped[str] = mapped_column(ForeignKey("molecule_versions.id"), index=True)
    protein_id: Mapped[str | None] = mapped_column(ForeignKey("proteins.id"), nullable=True)
    object_key: Mapped[str] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(200))
    energy: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_docking_pose: Mapped[bool] = mapped_column(Boolean, default=False)


class Dataset(ScientificRecord, Base):
    __tablename__ = "datasets"
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(64))
    source_url: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(Text)
    record_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(64), default="awaiting_source")
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ScientificModel(ScientificRecord, Base):
    __tablename__ = "models"
    name: Mapped[str] = mapped_column(String(200))
    family: Mapped[str] = mapped_column(String(200))
    supported_properties: Mapped[list] = mapped_column(JSON, default=list)
    service: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(64), default="AWAITING SCIENTIFIC VALIDATION")
    description: Mapped[str] = mapped_column(Text, default="")


class ModelVersion(ScientificRecord, Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("model_id", "version"),)
    model_id: Mapped[str] = mapped_column(ForeignKey("models.id"), index=True)
    version: Mapped[str] = mapped_column(String(64))
    dataset_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id"), nullable=True)
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    calibration: Mapped[dict] = mapped_column(JSON, default=dict)
    applicability: Mapped[dict] = mapped_column(JSON, default=dict)
    runtime_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    deployment_status: Mapped[str] = mapped_column(String(64), default="unavailable")
    artifact_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    drift: Mapped[dict] = mapped_column(JSON, default=dict)


class Prediction(ScientificRecord, Base):
    __tablename__ = "predictions"
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    molecule_version_id: Mapped[str] = mapped_column(ForeignKey("molecule_versions.id"))
    target_id: Mapped[str | None] = mapped_column(ForeignKey("targets.id"), nullable=True)
    model_version_id: Mapped[str | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"), nullable=True)
    property: Mapped[str] = mapped_column(String(100), index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(64), default="")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_method: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model_name: Mapped[str] = mapped_column(String(200))
    model_version: Mapped[str] = mapped_column(String(100))
    dataset_source: Mapped[str] = mapped_column(Text)
    dataset_version: Mapped[str] = mapped_column(String(100))
    ood_status: Mapped[str] = mapped_column(String(100), default="unassessed")
    calibration_status: Mapped[str] = mapped_column(String(100), default="unassessed")
    model_disagreement: Mapped[float | None] = mapped_column(Float, nullable=True)
    recommended_action: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(64), default="unavailable")


class Uncertainty(ScientificRecord, Base):
    __tablename__ = "uncertainty"
    prediction_id: Mapped[str] = mapped_column(ForeignKey("predictions.id"), index=True)
    method: Mapped[str] = mapped_column(String(200))
    epistemic: Mapped[float | None] = mapped_column(Float, nullable=True)
    aleatoric: Mapped[float | None] = mapped_column(Float, nullable=True)
    lower_bound: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_bound: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage: Mapped[float | None] = mapped_column(Float, nullable=True)


class RoutingDecision(ScientificRecord, Base):
    __tablename__ = "routing_decisions"
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    target_id: Mapped[str | None] = mapped_column(ForeignKey("targets.id"), nullable=True)
    property: Mapped[str] = mapped_column(String(100))
    selected_model_version_id: Mapped[str | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    evidence: Mapped[dict] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(Text)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    overridden_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Assay(ScientificRecord, Base):
    __tablename__ = "assays"
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    molecule_version_id: Mapped[str] = mapped_column(ForeignKey("molecule_versions.id"))
    target_id: Mapped[str | None] = mapped_column(ForeignKey("targets.id"), nullable=True)
    assay_type: Mapped[str] = mapped_column(String(200))
    property: Mapped[str] = mapped_column(String(100))
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(64))
    relation: Mapped[str] = mapped_column(String(16), default="=")
    source_id: Mapped[str] = mapped_column(String(200))
    conditions: Mapped[dict] = mapped_column(JSON, default=dict)


class ADMETResult(ScientificRecord, Base):
    __tablename__ = "admet_results"
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.id"), nullable=True)
    property: Mapped[str] = mapped_column(String(100))
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(64))
    evidence_kind: Mapped[str] = mapped_column(String(64))


class ToxicityResult(ScientificRecord, Base):
    __tablename__ = "toxicity_results"
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.id"), nullable=True)
    endpoint: Mapped[str] = mapped_column(String(200))
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(64))
    evidence_kind: Mapped[str] = mapped_column(String(64))


class Reaction(ScientificRecord, Base):
    __tablename__ = "reactions"
    name: Mapped[str] = mapped_column(String(200))
    reactants: Mapped[list] = mapped_column(JSON)
    products: Mapped[list] = mapped_column(JSON, default=list)
    catalysts: Mapped[list] = mapped_column(JSON, default=list)
    solvent: Mapped[str | None] = mapped_column(String(200), nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    pressure_bar: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    conditions: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(64), default="draft")
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class RetrosyntheticRoute(ScientificRecord, Base):
    __tablename__ = "retrosynthetic_routes"
    reaction_id: Mapped[str | None] = mapped_column(ForeignKey("reactions.id"), nullable=True)
    molecule_id: Mapped[str | None] = mapped_column(ForeignKey("molecules.id"), nullable=True)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    starting_materials: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(64), default="awaiting_engine")


class Candidate(ScientificRecord, Base):
    __tablename__ = "candidates"
    __table_args__ = (UniqueConstraint("project_id", "molecule_id", "molecule_version_id"),)
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"), index=True)
    molecule_version_id: Mapped[str] = mapped_column(ForeignKey("molecule_versions.id"))
    category: Mapped[str] = mapped_column(String(64), default="review")
    status: Mapped[str] = mapped_column(String(64), default="review")
    scientific_reason: Mapped[str] = mapped_column(Text, default="")
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Experiment(ScientificRecord, Base):
    __tablename__ = "experiments"
    __table_args__ = (UniqueConstraint("organisation_id", "experiment_id"),)
    experiment_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    molecule_id: Mapped[str] = mapped_column(ForeignKey("molecules.id"))
    molecule_version_id: Mapped[str] = mapped_column(ForeignKey("molecule_versions.id"))
    target_id: Mapped[str | None] = mapped_column(ForeignKey("targets.id"), nullable=True)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.id"), nullable=True)
    candidate_id: Mapped[str | None] = mapped_column(ForeignKey("candidates.id"), nullable=True)
    property: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(64))
    scientific_reason: Mapped[str] = mapped_column(Text)
    expected_information_gain: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk: Mapped[str] = mapped_column(Text, default="Requires protocol review")
    protocol: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(64), default="proposed")
    proposed_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class ExperimentResult(ScientificRecord, Base):
    __tablename__ = "experiment_results"
    __table_args__ = (UniqueConstraint("experiment_id", "replicate"),)
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id"), index=True)
    replicate: Mapped[int] = mapped_column(Integer, default=1)
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(64))
    quality_status: Mapped[str] = mapped_column(String(64), default="pending_review")
    instrument_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    submitted_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class Approval(ScientificRecord, Base):
    __tablename__ = "approvals"
    resource_type: Mapped[str] = mapped_column(String(64), index=True)
    resource_id: Mapped[str] = mapped_column(String(64), index=True)
    decision: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    signature: Mapped[str] = mapped_column(String(64))


class FeedbackEvent(ScientificRecord, Base):
    __tablename__ = "feedback_events"
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id"))
    result_id: Mapped[str] = mapped_column(ForeignKey("experiment_results.id"), unique=True)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.id"), nullable=True)
    error: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(64), default="review_required")
    action: Mapped[str] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Report(ScientificRecord, Base):
    __tablename__ = "reports"
    name: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(16), default="html")
    snapshot: Mapped[dict] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    object_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class AuditEvent(TenantRecord, Base):
    __tablename__ = "audit_events"
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    resource_type: Mapped[str] = mapped_column(String(100))
    resource_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    previous_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64))


class Notification(TenantRecord, Base):
    __tablename__ = "notifications"
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    href: Mapped[str] = mapped_column(String(200))
    read: Mapped[bool] = mapped_column(Boolean, default=False)


class Job(ScientificRecord, Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("organisation_id", "idempotency_key"),)
    kind: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(64), default="queued", index=True)
    input: Mapped[dict] = mapped_column(JSON)
    output: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class IntegrationSecret(TenantRecord, Base):
    __tablename__ = "integration_secrets"
    __table_args__ = (UniqueConstraint("organisation_id", "service"),)
    service: Mapped[str] = mapped_column(String(100))
    encrypted_value: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class StoredObject(TenantRecord, Base):
    __tablename__ = "stored_objects"
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    filename: Mapped[str] = mapped_column(String(200))
    media_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class TargetSequence(ScientificRecord, Base):
    __tablename__ = "target_sequences"
    __table_args__ = (UniqueConstraint("target_id", "content_hash"),)
    target_id: Mapped[str] = mapped_column(ForeignKey("targets.id"), index=True)
    accession: Mapped[str | None] = mapped_column(String(32), nullable=True)
    label: Mapped[str] = mapped_column(String(200))
    length: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    object_key: Mapped[str] = mapped_column(String(200))


class DatasetArtifact(ScientificRecord, Base):
    __tablename__ = "dataset_artifacts"
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), unique=True)
    raw_key: Mapped[str] = mapped_column(String(200))
    records_key: Mapped[str] = mapped_column(String(200))
    quality: Mapped[dict] = mapped_column(JSON)
    split: Mapped[dict] = mapped_column(JSON)
    processing: Mapped[dict] = mapped_column(JSON)


class ResearchWorkspace(TenantRecord, Base):
    __tablename__ = "research_workspaces"
    __table_args__ = (UniqueConstraint("user_id", "project_id"),)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    selection: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1)


class ResearchThread(TenantRecord, Base):
    __tablename__ = "research_threads"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))


class ResearchTurn(TenantRecord, Base):
    __tablename__ = "research_turns"
    thread_id: Mapped[str] = mapped_column(ForeignKey("research_threads.id"), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    reply: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(100))
    context: Mapped[dict] = mapped_column(JSON)
    proposal: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    job_ids: Mapped[list] = mapped_column(JSON, default=list)
