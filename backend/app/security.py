import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import get_settings
from .database import get_db
from .models import AuditEvent, AuthSession, Project, ProjectMember, User


ROLE_PERMISSIONS = {
    "researcher": {"read", "write", "jobs", "propose", "reports"},
    "computational_chemist": {"read", "write", "jobs", "propose", "reports", "models"},
    "medicinal_chemist": {"read", "write", "jobs", "propose", "reports", "chemistry"},
    "laboratory_operator": {"read", "write", "jobs", "results", "reports"},
    "reviewer": {"read", "write", "jobs", "approve", "reports", "qc"},
    "project_manager": {"read", "write", "jobs", "propose", "approve", "reports", "members", "qc"},
    "administrator": {"read", "write", "jobs", "propose", "approve", "reports", "models", "chemistry", "results", "members", "qc", "admin"},
}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${derived.hex()}"


def password_matches(password: str, encoded: str) -> bool:
    try:
        _, salt, expected = encoded.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get("nexus_session")
    if not token:
        raise HTTPException(401, "Sign in to your research workspace.")
    auth = db.scalar(select(AuthSession).where(AuthSession.token_hash == digest(token), AuthSession.revoked.is_(False)))
    if auth is None:
        raise HTTPException(401, "Your session has expired. Sign in again.")
    expiry = auth.expires_at.replace(tzinfo=timezone.utc)
    if expiry <= datetime.now(timezone.utc):
        raise HTTPException(401, "Your session has expired. Sign in again.")
    user = db.get(User, auth.user_id)
    if user is None or not user.active or user.organisation_id != auth.organisation_id:
        raise HTTPException(401, "This account is unavailable.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin not in get_settings().origins:
            raise HTTPException(403, "This request origin is not allowed.")
        csrf = request.headers.get("x-nexus-csrf", "")
        if not csrf or not hmac.compare_digest(digest(csrf), auth.csrf_hash):
            raise HTTPException(403, "Refresh your session before making changes.")
    request.state.user_id = user.id
    return user


def require(permission: str):
    def dependency(user: User = Depends(current_user)) -> User:
        authorize(user, permission)
        return user
    return dependency


def authorize(user: User, permission: str) -> None:
    if permission not in ROLE_PERMISSIONS.get(user.role, set()):
        raise HTTPException(403, f"Your role does not grant the {permission} operation.")


def project_access(db: Session, user: User, project_id: str) -> Project:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.organisation_id == user.organisation_id))
    if project is None:
        raise HTTPException(404, "Project not found.")
    membership = db.scalar(select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == user.id))
    if user.role != "administrator" and membership is None:
        raise HTTPException(403, "Project membership is required.")
    return project


def accessible_projects(db: Session, user: User) -> list[str]:
    if user.role == "administrator":
        return list(db.scalars(select(Project.id).where(Project.organisation_id == user.organisation_id)))
    return list(db.scalars(select(ProjectMember.project_id).where(ProjectMember.user_id == user.id, ProjectMember.organisation_id == user.organisation_id)))


def resource(db: Session, cls, resource_id: str, user: User):
    item = db.scalar(select(cls).where(cls.id == resource_id, cls.organisation_id == user.organisation_id))
    if item is None:
        raise HTTPException(404, "Record not found.")
    if getattr(item, "project_id", None):
        project_access(db, user, item.project_id)
    return item


def audit(db: Session, user: User, action: str, resource_type: str, resource_id: str, details: dict | None = None, project_id: str | None = None) -> AuditEvent:
    # Serialize the per-organisation hash chain under a row lock in PostgreSQL.
    from .models import Organisation
    db.scalar(select(Organisation).where(Organisation.id == user.organisation_id).with_for_update())
    previous = db.scalar(select(AuditEvent).where(AuditEvent.organisation_id == user.organisation_id).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(1))
    payload = {
        "user_id": user.id, "action": action, "resource_type": resource_type,
        "resource_id": resource_id, "details": details or {}, "project_id": project_id,
        "previous_hash": previous.event_hash if previous else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    event = AuditEvent(
        organisation_id=user.organisation_id, user_id=user.id, project_id=project_id,
        action=action, resource_type=resource_type, resource_id=resource_id,
        details={**(details or {}), "timestamp": payload["timestamp"]},
        previous_hash=payload["previous_hash"], event_hash=digest(json.dumps(payload, sort_keys=True)),
    )
    db.add(event)
    db.flush()
    return event
