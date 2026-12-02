from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditEvent, Molecule, MoleculeVersion, Pocket, Protein, ResearchWorkspace, Target, User
from ..repository import current_molecule_version, serialize
from ..schemas import StrictSchema
from ..security import audit, current_user, project_access, resource


router = APIRouter(tags=["Research workspace"])
Stage = Literal["target", "molecule", "chemistry", "evaluate", "decide", "validate", "learn"]


class WorkspaceChange(StrictSchema):
    revision: int = Field(ge=0)
    stage: Stage | None = None
    target_id: str | None = None
    pocket_id: str | None = None
    molecule_id: str | None = None
    molecule_version: int | None = Field(None, ge=1)


def state(db: Session, user: User, project_id: str, lock: bool = False) -> ResearchWorkspace | None:
    query = select(ResearchWorkspace).where(ResearchWorkspace.project_id == project_id, ResearchWorkspace.user_id == user.id)
    return db.scalar(query.with_for_update() if lock else query)


def response(workspace: ResearchWorkspace | None) -> dict:
    return {"selection": {"stage": "target", **(workspace.selection if workspace else {})}, "revision": workspace.revision if workspace else 0}


@router.get("/workspace/{project_id}")
def workspace_detail(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    workspace = state(db, user, project_id)
    history = list(db.scalars(select(AuditEvent).where(
        AuditEvent.organisation_id == user.organisation_id, AuditEvent.user_id == user.id,
        AuditEvent.project_id == project_id, AuditEvent.action == "workspace.context_changed",
    ).order_by(AuditEvent.created_at.desc()).limit(30)))
    return {**response(workspace), "history": [serialize(event) for event in history]}


@router.patch("/workspace/{project_id}")
def change_context(project_id: str, body: WorkspaceChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    workspace = state(db, user, project_id, lock=True)
    current = response(workspace)
    if body.revision != current["revision"]:
        raise HTTPException(409, "The workspace changed in another tab. Refresh the selection and try again.")
    previous = current["selection"]
    updates = body.model_dump(exclude_unset=True, exclude={"revision"}, mode="json")
    selection = {**previous, **updates}
    selection["stage"] = selection.get("stage") or "target"
    if "target_id" in updates and updates["target_id"] != previous.get("target_id") and "pocket_id" not in updates:
        selection["pocket_id"] = None
    if "molecule_id" in updates and updates["molecule_id"] != previous.get("molecule_id") and "molecule_version" not in updates:
        selection["molecule_version"] = None
    if selection.get("target_id"):
        target = resource(db, Target, selection["target_id"], user)
        if target.project_id != project_id:
            raise HTTPException(422, "Select a target from this project.")
    if selection.get("pocket_id"):
        pocket = resource(db, Pocket, selection["pocket_id"], user)
        protein = resource(db, Protein, pocket.protein_id, user)
        if pocket.project_id != project_id or protein.target_id != selection.get("target_id"):
            raise HTTPException(422, "Select a pocket from the active target.")
    if selection.get("molecule_id"):
        molecule = resource(db, Molecule, selection["molecule_id"], user)
        if molecule.project_id != project_id:
            raise HTTPException(422, "Select a molecule from this project.")
        number = selection.get("molecule_version")
        version = current_molecule_version(db, molecule) if number is None else db.scalar(select(MoleculeVersion).where(
            MoleculeVersion.molecule_id == molecule.id, MoleculeVersion.version == number))
        if version is None:
            raise HTTPException(422, "Select a version of the active molecule.")
        selection["molecule_version"] = version.version
    else:
        selection["molecule_version"] = None
    if selection == previous:
        return current
    if workspace is None:
        workspace = ResearchWorkspace(organisation_id=user.organisation_id, user_id=user.id, project_id=project_id)
        db.add(workspace)
        workspace.selection = selection
        workspace.revision = 1
    else:
        written = db.execute(update(ResearchWorkspace).where(ResearchWorkspace.id == workspace.id,
            ResearchWorkspace.revision == current["revision"]).values(selection=selection, revision=current["revision"] + 1))
        if written.rowcount != 1:
            raise HTTPException(409, "The workspace changed in another tab. Refresh the selection and try again.")
    db.flush()
    audit(db, user, "workspace.context_changed", "research_workspace", workspace.id,
          {"previous": previous, "selection": selection, "revision": workspace.revision}, project_id)
    db.commit()
    return response(workspace)
