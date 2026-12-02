from datetime import datetime
from sqlalchemy import inspect, or_, select
from sqlalchemy.orm import Session
from .database import utc_iso
from .models import Molecule, MoleculeVersion, ProjectMember, Provenance, User
from .security import accessible_projects


def serialize(record, exclude: set[str] | None = None) -> dict:
    excluded = (exclude or set()) | {"password_hash", "token_hash", "csrf_hash", "encrypted_value"}
    output = {}
    for column in inspect(record).mapper.column_attrs:
        if column.key in excluded:
            continue
        value = getattr(record, column.key)
        output[column.key] = utc_iso(value) if isinstance(value, datetime) else value
    return output


def scoped_query(db: Session, cls, user: User, project_id: str | None = None):
    query = select(cls).where(cls.organisation_id == user.organisation_id)
    if hasattr(cls, "project_id"):
        projects = accessible_projects(db, user)
        query = query.where(or_(cls.project_id.is_(None), cls.project_id.in_(projects)))
        if project_id:
            query = query.where(cls.project_id == project_id)
    return query


def provenance(db: Session, user: User, project_id: str | None, source: str, source_identifier: str = "", validation_status: str = "unvalidated", **versions) -> Provenance:
    record = Provenance(organisation_id=user.organisation_id, user_id=user.id, project_id=project_id,
                        source=source, source_identifier=source_identifier, validation_status=validation_status, **versions)
    db.add(record)
    db.flush()
    return record


def current_molecule_version(db: Session, molecule: Molecule) -> MoleculeVersion:
    from fastapi import HTTPException
    version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == molecule.current_version))
    if version is None:
        raise HTTPException(409, "The molecule version is unavailable. Repair version integrity before proceeding.")
    return version
