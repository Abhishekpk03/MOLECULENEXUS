from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import AuditEvent, Candidate, Experiment, Job, Molecule, Project, ProjectMember, Target, User
from ..repository import scoped_query, serialize
from ..schemas import MemberCreate, ProjectCreate, ProjectUpdate
from ..security import accessible_projects, audit, current_user, project_access, require, resource


router = APIRouter(prefix="/projects", tags=["Projects"])


def project_summary(db: Session, project: Project) -> dict:
    result = serialize(project)
    for key, cls in (("molecule_count", Molecule), ("target_count", Target), ("experiment_count", Experiment), ("candidate_count", Candidate)):
        result[key] = db.scalar(select(func.count()).select_from(cls).where(cls.project_id == project.id))
    result["members"] = [serialize(member) for member in db.scalars(select(ProjectMember).where(ProjectMember.project_id == project.id))]
    return result


@router.get("")
def projects(q: str = "", page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Project).where(Project.organisation_id == user.organisation_id, Project.id.in_(accessible_projects(db, user)))
    if q:
        query = query.where(Project.name.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = [project_summary(db, project) for project in db.scalars(query.order_by(Project.updated_at.desc()).offset((page - 1) * limit).limit(limit))]
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.post("", status_code=201)
def create_project(body: ProjectCreate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project = Project(**body.model_dump(), organisation_id=user.organisation_id, owner_id=user.id)
    db.add(project)
    db.flush()
    db.add(ProjectMember(organisation_id=user.organisation_id, project_id=project.id, user_id=user.id, role="lead"))
    audit(db, user, "project.created", "project", project.id, {"name": project.name}, project.id)
    db.commit()
    return project_summary(db, project)


@router.get("/{project_id}")
def get_project(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = project_access(db, user, project_id)
    result = project_summary(db, project)
    result["molecules"] = [serialize(item) for item in db.scalars(scoped_query(db, Molecule, user, project_id).limit(50))]
    result["targets"] = [serialize(item) for item in db.scalars(scoped_query(db, Target, user, project_id))]
    result["experiments"] = [serialize(item) for item in db.scalars(scoped_query(db, Experiment, user, project_id).limit(50))]
    result["jobs"] = [serialize(item) for item in db.scalars(scoped_query(db, Job, user, project_id).order_by(Job.created_at.desc()).limit(20))]
    result["timeline"] = [serialize(item) for item in db.scalars(scoped_query(db, AuditEvent, user, project_id).order_by(AuditEvent.created_at.desc()).limit(30))]
    return result


@router.patch("/{project_id}")
def update_project(project_id: str, body: ProjectUpdate, user: User = Depends(require("write")), db: Session = Depends(get_db)):
    project = project_access(db, user, project_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(project, key, value)
    audit(db, user, "project.updated", "project", project.id, body.model_dump(exclude_none=True), project.id)
    db.commit()
    return project_summary(db, project)


@router.post("/{project_id}/members", status_code=201)
def add_member(project_id: str, body: MemberCreate, user: User = Depends(require("members")), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    member_user = resource(db, User, body.user_id, user)
    member = db.scalar(select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == member_user.id))
    if member:
        member.role = body.role
    else:
        member = ProjectMember(organisation_id=user.organisation_id, project_id=project_id, user_id=member_user.id, role=body.role)
        db.add(member)
    db.flush()
    audit(db, user, "project.member_added", "project_member", member.id, {"user_id": member_user.id, "role": body.role}, project_id)
    db.commit()
    return serialize(member)
