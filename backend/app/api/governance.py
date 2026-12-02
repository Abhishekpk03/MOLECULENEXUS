import csv
import hashlib
import html
import importlib.util
import io
import json
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..config import get_settings
from ..database import get_db
from ..models import ADMETResult, Approval, Assay, AuditEvent, Candidate, Conformer, Dataset, Experiment, ExperimentResult, FeedbackEvent, IntegrationSecret, Job, ModelVersion, Molecule, MoleculeVersion, Organisation, Pocket, Prediction, Project, Protein, Provenance, Reaction, Report, RetrosyntheticRoute, RoutingDecision, ScientificModel, StoredObject, Target, ToxicityResult, Uncertainty, User
from ..repository import provenance, scoped_query, serialize
from ..schemas import PolicyUpdate, ReportCreate, SecretCreate, UserCreate
from ..security import ROLE_PERMISSIONS, audit, current_user, digest, password_hash, project_access, require, resource
from ..storage import storage
from ..models import DatasetArtifact, TargetSequence


router = APIRouter(tags=["Reports, provenance and governance"])


def report_snapshot(db: Session, user: User, project_id: str) -> dict:
    project = project_access(db, user, project_id)
    snapshot = {"schema_version": "nexus-report-1.0", "project": serialize(project), "notice": "Computational prediction. Experimental validation required.", "workflow_version": project.workflow_version}
    for key, cls in (("targets", Target), ("molecules", Molecule), ("molecule_versions", MoleculeVersion), ("predictions", Prediction), ("candidates", Candidate),
                     ("experiments", Experiment), ("results", ExperimentResult), ("approvals", Approval), ("provenance", Provenance), ("models", ScientificModel), ("model_versions", ModelVersion), ("datasets", Dataset),
                     ("proteins", Protein), ("target_sequences", TargetSequence), ("pockets", Pocket), ("conformers", Conformer), ("assays", Assay),
                     ("dataset_artifacts", DatasetArtifact), ("admet_results", ADMETResult), ("toxicity_results", ToxicityResult),
                     ("routing_decisions", RoutingDecision), ("reactions", Reaction), ("retrosynthetic_routes", RetrosyntheticRoute), ("files", StoredObject),
                     ("jobs", Job), ("uncertainty", Uncertainty), ("feedback", FeedbackEvent), ("audit_events", AuditEvent)):
        snapshot[key] = [serialize(item) for item in db.scalars(scoped_query(db, cls, user, project_id).order_by(cls.created_at))]
    return snapshot


def safe_cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if isinstance(value, str) and text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def render_report(snapshot: dict, format: str, checksum: str) -> bytes:
    if format == "json":
        return json.dumps({"snapshot": snapshot, "sha256": checksum}, indent=2, ensure_ascii=False).encode()
    if format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        columns = ("molecule_id", "molecule_version_id", "target_id", "property", "value", "unit", "validation_status", "confidence", "uncertainty", "uncertainty_method",
                   "model_name", "model_version", "dataset_source", "dataset_version", "ood_status", "calibration_status", "model_disagreement", "created_at", "recommended_action", "explanation", "provenance_id")
        writer.writerow([*columns, "snapshot_sha256"])
        for prediction in snapshot["predictions"]:
            writer.writerow([safe_cell(prediction.get(name)) for name in columns] + [checksum])
        return output.getvalue().encode("utf-8-sig")
    title = html.escape(snapshot["project"]["name"])
    rows = "".join(f"<tr><td>{html.escape(molecule['registry_id'])}</td><td>{html.escape(molecule['name'])}</td><td>{html.escape(molecule['validation_status'])}</td><td>{html.escape(molecule.get('smiles') or 'Structure unavailable')}</td></tr>" for molecule in snapshot["molecules"])
    def display(value):
        return html.escape(str(value)) if value is not None else "Unavailable"
    evidence_records = []
    for prediction in snapshot["predictions"]:
        fields = [("Confidence", f"{prediction['confidence'] * 100:g}%" if prediction.get("confidence") is not None else None),
                  ("Uncertainty", f"± {prediction['uncertainty']} {prediction['unit']}" if prediction.get("uncertainty") is not None else None),
                  ("Uncertainty method", prediction.get("uncertainty_method")), ("Model name", prediction["model_name"]), ("Model version", prediction["model_version"]),
                  ("Dataset source", prediction["dataset_source"]), ("Dataset version", prediction["dataset_version"]), ("Applicability / OOD", prediction["ood_status"]),
                  ("Calibration", prediction["calibration_status"]), ("Model disagreement", prediction.get("model_disagreement")), ("Timestamp", prediction["created_at"]),
                  ("Next recommended action", prediction["recommended_action"]), ("Molecular version", prediction["molecule_version_id"]),
                  ("Target", prediction.get("target_id")), ("Provenance", prediction.get("provenance_id")), ("Validation status", prediction["validation_status"])]
        details = "".join(f"<div><dt>{label}</dt><dd>{display(value)}</dd></div>" for label, value in fields)
        evidence_records.append(f"<article><h3>{display(prediction['property'])}: {display(prediction['value'])} {display(prediction['unit'])}</h3><dl>{details}</dl><p>{display(prediction.get('explanation'))}</p><p class='notice'>Computational prediction. Experimental validation required.</p></article>")
    evidence = "".join(evidence_records) or "<p>No computational predictions are available.</p>"
    observation_rows = "".join(f"<tr><td>{display(result['experiment_id'])}</td><td>{display(result['value'])}</td><td>{display(result['unit'])}</td><td>{display(result['quality_status'])}</td><td>{display(result['validation_status'])}</td><td>{display(result.get('provenance_id'))}</td></tr>" for result in snapshot["results"])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{title} · MolecuLens Nexus</title>
<style>body{{font:16px system-ui,sans-serif;color:#172033;background:#F4F1EA;max-width:1100px;margin:48px auto;padding:24px}}h1{{font-size:36px}}table{{width:100%;border-collapse:collapse;background:white;margin:24px 0}}th,td{{text-align:left;padding:12px;border:1px solid #DDE2EA;overflow-wrap:anywhere}}code{{font:13px monospace}}.notice{{border-left:4px solid #7C5CFF;padding:16px;background:#fff}}@media print{{body{{margin:0}}}}</style>
<h1>{title}</h1><p>MolecuLens Nexus scientific evidence snapshot</p><p class="notice">Computational prediction. Experimental validation required.</p>
<p>Workflow {html.escape(snapshot['workflow_version'])} · {len(snapshot['molecules'])} molecular records · {len(snapshot['experiments'])} experiments</p>
<h2>Molecular registry</h2><table><thead><tr><th>ID</th><th>Molecule</th><th>Validation</th><th>SMILES</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Computational evidence</h2>{evidence}
<h2>Uploaded observations</h2><table><thead><tr><th>Experiment</th><th>Value</th><th>Unit</th><th>Quality control</th><th>Evidence origin</th><th>Provenance</th></tr></thead><tbody>{observation_rows or '<tr><td colspan="6">No observations have been uploaded.</td></tr>'}</tbody></table>
<h2>Reproducibility</h2><p>SHA-256 <code>{checksum}</code></p><p>Source retrieval and scientific validation states are preserved. Unavailable measurements remain null.</p></html>""".encode()


@router.get("/reports")
def reports(project_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [serialize(report, {"snapshot"}) for report in db.scalars(scoped_query(db, Report, user, project_id).order_by(Report.created_at.desc()).limit(100))]}


@router.post("/reports", status_code=201)
def create_report(body: ReportCreate, user: User = Depends(require("reports")), db: Session = Depends(get_db)):
    snapshot = report_snapshot(db, user, body.project_id)
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    checksum = hashlib.sha256(canonical.encode()).hexdigest()
    prov = provenance(db, user, body.project_id, "Version-pinned scientific report", checksum, "reproducibility_snapshot", content_hash=checksum,
                      workflow_version=snapshot["workflow_version"])
    report = Report(organisation_id=user.organisation_id, project_id=body.project_id, name=body.name, format=body.format, snapshot=snapshot,
                    content_hash=checksum, created_by=user.id, provenance_id=prov.id, validation_status="reproducibility_snapshot")
    db.add(report)
    db.flush()
    content = render_report(snapshot, body.format, checksum)
    media_type = {"html": "text/html", "json": "application/json", "csv": "text/csv"}[body.format]
    report.object_key = storage.put(db, user, content, f"nexus-report-{report.id}.{body.format}", body.project_id, media_type).key
    audit(db, user, "report.created", "report", report.id, {"sha256": checksum, "format": body.format}, body.project_id)
    db.commit()
    return serialize(report, {"snapshot"})


@router.get("/reports/{report_id}/download")
def download_report(report_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = resource(db, Report, report_id, user)
    content = storage.read(report.object_key) if report.object_key else render_report(report.snapshot, report.format, report.content_hash)
    media_type = {"html": "text/html", "json": "application/json", "csv": "text/csv"}[report.format]
    audit(db, user, "report.exported", "report", report.id, {"sha256": report.content_hash}, report.project_id)
    db.commit()
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="nexus-report-{report.id}.{report.format}"', "X-Snapshot-SHA256": report.content_hash, "Cache-Control": "private, no-store"})


@router.get("/reports/{report_id}/snapshot")
def get_snapshot(report_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = resource(db, Report, report_id, user)
    return {"snapshot": report.snapshot, "sha256": report.content_hash}


@router.get("/files/{object_key:path}")
def get_file(object_key: str, download: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    record = db.scalar(select(StoredObject).where(StoredObject.key == object_key, StoredObject.organisation_id == user.organisation_id))
    if record is None:
        raise HTTPException(404, "File not found.")
    if record.project_id:
        project_access(db, user, record.project_id)
    content = storage.read(record.key)
    if download:
        audit(db, user, "file.exported", "stored_object", record.id, {"sha256": record.sha256, "filename": record.filename}, record.project_id)
        db.commit()
    disposition = "attachment" if download or record.media_type != "image/svg+xml" else "inline"
    return Response(content, media_type=record.media_type, headers={"Content-Disposition": f'{disposition}; filename="{record.filename}"', "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.get("/governance")
def governance(user: User = Depends(current_user), db: Session = Depends(get_db)):
    organisation = db.get(Organisation, user.organisation_id)
    events = [serialize(event) for event in db.scalars(scoped_query(db, AuditEvent, user).order_by(AuditEvent.created_at.desc()).limit(100))]
    settings = get_settings()
    return {"organisation": serialize(organisation), "roles": {name: sorted(permissions) for name, permissions in ROLE_PERMISSIONS.items()}, "audit_events": events,
            "approvals": [serialize(approval) for approval in db.scalars(scoped_query(db, Approval, user).order_by(Approval.created_at.desc()).limit(50))],
            "policies": {"tenant_isolation": "Organisation filters and project membership", "authentication": "Expiring HttpOnly opaque sessions", "csrf": "Same-origin checks and per-session CSRF token",
                         "secrets": "Fernet authenticated encryption", "uploads": "Content-addressed storage, size limits and molecular parsing", "retention_days": organisation.retention_days,
                         "backups": "Deployment backup script with database and object-store snapshots", "model_release": "Versioned evidence and human review"},
            "infrastructure": {"database": "PostgreSQL" if settings.database_url.startswith("postgresql") else "SQLite development adapter", "storage": settings.storage_backend,
                               "worker": "Durable database queue", "redis": "configured" if settings.redis_url else "unavailable in local development", "environment": settings.environment}}


@router.get("/governance/audit/verify")
def verify_audit(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    events = list(db.scalars(select(AuditEvent).where(AuditEvent.organisation_id == user.organisation_id).order_by(AuditEvent.created_at, AuditEvent.id)))
    previous_hash, invalid = None, []
    for event in events:
        details = {key: value for key, value in event.details.items() if key != "timestamp"}
        payload = {"user_id": event.user_id, "action": event.action, "resource_type": event.resource_type, "resource_id": event.resource_id,
                   "details": details, "project_id": event.project_id, "previous_hash": previous_hash, "timestamp": event.details.get("timestamp")}
        if event.previous_hash != previous_hash or digest(json.dumps(payload, sort_keys=True)) != event.event_hash:
            invalid.append(event.id)
        previous_hash = event.event_hash
    return {"valid": not invalid, "events_checked": len(events), "invalid_event_ids": invalid, "limitation": "Hash chaining detects application-record tampering. Off-host signed anchors are required against a privileged database administrator."}


@router.patch("/governance/policies")
def update_policies(body: PolicyUpdate, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    organisation = db.get(Organisation, user.organisation_id)
    organisation.retention_days = body.retention_days
    audit(db, user, "organisation.retention_updated", "organisation", organisation.id, body.model_dump())
    db.commit()
    return serialize(organisation)


@router.get("/users")
def users(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [serialize(member) for member in db.scalars(select(User).where(User.organisation_id == user.organisation_id).order_by(User.name))]}


@router.post("/users", status_code=201)
def create_user(body: UserCreate, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    member = User(organisation_id=user.organisation_id, email=body.email.lower(), name=body.name, password_hash=password_hash(body.password), role=body.role)
    db.add(member)
    db.flush()
    audit(db, user, "user.created", "user", member.id, {"role": body.role})
    db.commit()
    return serialize(member)


@router.post("/settings/secrets", status_code=201)
def save_secret(body: SecretCreate, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    key = get_settings().secrets_key
    if not key:
        raise HTTPException(503, "Set NEXUS_SECRETS_KEY to a Fernet key before storing integration credentials.")
    from cryptography.fernet import Fernet
    try:
        encrypted = Fernet(key.encode()).encrypt(body.value.encode()).decode()
    except (ValueError, TypeError):
        raise HTTPException(503, "The secrets encryption key is invalid.")
    secret = db.scalar(select(IntegrationSecret).where(IntegrationSecret.organisation_id == user.organisation_id, IntegrationSecret.service == body.service))
    if secret:
        secret.encrypted_value, secret.updated_by = encrypted, user.id
    else:
        secret = IntegrationSecret(organisation_id=user.organisation_id, service=body.service, encrypted_value=encrypted, updated_by=user.id)
        db.add(secret)
    db.flush()
    audit(db, user, "integration.secret_updated", "integration_secret", secret.id, {"service": body.service})
    db.commit()
    return {"service": body.service, "configured": True, "message": "Encrypted credential stored. Adapter connection and scientific validation require separate verification."}
