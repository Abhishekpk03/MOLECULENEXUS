from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .intelligence import enqueue
from .workspace import state
from ..database import get_db
from ..models import Dataset, Experiment, FeedbackEvent, Molecule, MoleculeVersion, Pocket, Prediction, ResearchThread, ResearchTurn, RoutingDecision, Target, User
from ..repository import scoped_query, serialize
from ..schemas import JobCreate, StrictSchema
from ..science.assistant import plan
from ..science.services import capabilities
from ..security import audit, current_user, project_access, require, resource


router = APIRouter(tags=["Research assistant"])


class TurnCreate(StrictSchema):
    project_id: str
    thread_id: str | None = None
    message: str = Field(min_length=1, max_length=2000)


class Confirm(StrictSchema):
    confirmed: bool


def owned_thread(db, user, thread_id):
    thread = db.scalar(select(ResearchThread).where(ResearchThread.id == thread_id, ResearchThread.user_id == user.id,
                                                   ResearchThread.organisation_id == user.organisation_id))
    if not thread:
        raise HTTPException(404, "This conversation was not found.")
    project_access(db, user, thread.project_id)
    return thread


def context_for(db, user, project_id):
    workspace = state(db, user, project_id)
    selection = workspace.selection if workspace else {}
    target = db.get(Target, selection["target_id"]) if selection.get("target_id") else None
    molecule = db.get(Molecule, selection["molecule_id"]) if selection.get("molecule_id") else None
    pocket = db.get(Pocket, selection["pocket_id"]) if selection.get("pocket_id") else None
    version = db.scalar(select(MoleculeVersion).where(MoleculeVersion.molecule_id == molecule.id,
        MoleculeVersion.version == selection["molecule_version"])) if molecule and selection.get("molecule_version") else None
    context = {
        "stage": selection.get("stage", "target"),
        "target": {"id": target.id, "symbol": target.symbol, "version": target.version} if target else None,
        "molecule": {"id": molecule.id, "name": molecule.name, "version": version.version, "has_structure": bool(version.smiles)} if version else None,
        "pocket": {"id": pocket.id, "name": pocket.name, "method": pocket.method} if pocket else None,
        "available_services": [cap.service for cap in capabilities(db, user) if cap.status.value == "CONNECTED"],
        "datasets": [{"name": dataset.name, "version": dataset.version, "status": dataset.status}
                     for dataset in db.scalars(scoped_query(db, Dataset, user, project_id).limit(10))],
    }
    if version:
        target_id = target.id if target else None
        route = next((decision for decision in db.scalars(scoped_query(db, RoutingDecision, user, project_id).where(
            RoutingDecision.molecule_id == molecule.id, RoutingDecision.target_id == target_id).order_by(RoutingDecision.created_at.desc()).limit(20))
            if decision.evidence.get("molecule_version") == version.version), None)
        context["routing"] = {"id": route.id, "explanation": route.explanation} if route else None
        context["predictions"] = [{"property": item.property, "value": item.value, "unit": item.unit, "validation": item.validation_status,
                                   "uncertainty": item.uncertainty, "model": item.model_name}
                                  for item in db.scalars(scoped_query(db, Prediction, user, project_id).where(
                                      Prediction.molecule_version_id == version.id, Prediction.target_id == target_id).order_by(Prediction.created_at.desc()).limit(10))]
        experiments = list(db.scalars(scoped_query(db, Experiment, user, project_id).where(
            Experiment.molecule_version_id == version.id, Experiment.target_id == target_id).order_by(Experiment.created_at.desc()).limit(4)))
        context["experiments"] = [{"name": experiment.name, "status": experiment.status, "property": experiment.property} for experiment in experiments]
        context["feedback"] = [{"error": item.error, "unit": item.unit, "status": item.status, "evidence_kind": item.validation_status}
                               for item in db.scalars(scoped_query(db, FeedbackEvent, user, project_id).where(
                                   FeedbackEvent.experiment_id.in_([experiment.id for experiment in experiments])).limit(6))]
    return context


@router.get("/assistant/threads")
def threads(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, user, project_id)
    return {"items": [serialize(thread) for thread in db.scalars(select(ResearchThread).where(
        ResearchThread.user_id == user.id, ResearchThread.project_id == project_id).order_by(ResearchThread.updated_at.desc()).limit(30))]}


@router.get("/assistant/threads/{thread_id}")
def thread_detail(thread_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    thread = owned_thread(db, user, thread_id)
    turns = list(db.scalars(select(ResearchTurn).where(ResearchTurn.thread_id == thread.id).order_by(ResearchTurn.created_at.desc()).limit(50)))
    return {"thread": serialize(thread), "turns": [serialize(turn) for turn in reversed(turns)]}


@router.post("/assistant/turns", status_code=201)
def new_turn(body: TurnCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id)
    thread = owned_thread(db, user, body.thread_id) if body.thread_id else None
    if thread and thread.project_id != body.project_id:
        raise HTTPException(422, "The conversation belongs to another project.")
    context = context_for(db, user, body.project_id)
    saved = list(db.scalars(select(ResearchTurn).where(ResearchTurn.thread_id == thread.id).order_by(ResearchTurn.created_at.desc()).limit(4))) if thread else []
    previous = [{"prompt": turn.prompt, "reply": turn.reply} for turn in reversed(saved)]
    # Release the read transaction while waiting for a configured provider.
    db.rollback()
    result, provider = plan(body.message, context, previous)
    services = list(dict.fromkeys(result.services)) if context.get("molecule") and context["molecule"]["has_structure"] else []
    if "docking" in services and (not context.get("target") or not context.get("pocket")):
        services.remove("docking")
    if thread is None:
        thread = ResearchThread(organisation_id=user.organisation_id, project_id=body.project_id, user_id=user.id, title=body.message[:120])
        db.add(thread)
        db.flush()
    turn = ResearchTurn(organisation_id=user.organisation_id, thread_id=thread.id, prompt=body.message, reply=result.reply,
                        provider=provider, context=context,
                        proposal={"services": services, "next_page": result.next_page})
    db.add(turn)
    db.commit()
    return {"thread": serialize(thread), "turn": serialize(turn)}


@router.post("/assistant/threads/{thread_id}/turns/{turn_id}/execute", status_code=202)
def execute_turn(thread_id: str, turn_id: str, body: Confirm, user: User = Depends(require("jobs")), db: Session = Depends(get_db)):
    thread = owned_thread(db, user, thread_id)
    turn = resource(db, ResearchTurn, turn_id, user)
    if turn.thread_id != thread.id:
        raise HTTPException(404, "This proposal was not found.")
    if not body.confirmed or not turn.proposal or not turn.proposal["services"]:
        raise HTTPException(422, "Confirm a proposal containing executable operations.")
    db.refresh(turn, with_for_update=True)
    if turn.job_ids:
        return {"job_ids": turn.job_ids}
    molecule = turn.context["molecule"]
    target = turn.context["target"]
    pocket = turn.context["pocket"]
    jobs = [enqueue(JobCreate(kind=service, project_id=thread.project_id, molecule_id=molecule["id"],
                              molecule_version=molecule["version"], target_id=target["id"] if target else None,
                              pocket_id=pocket["id"] if pocket and service == "docking" else None,
                              idempotency_key=f"assistant:{turn.id}:{service}"), user, db) for service in turn.proposal["services"]]
    turn.job_ids = [job.id for job in jobs]
    audit(db, user, "assistant.plan_executed", "research_turn", turn.id, {"services": turn.proposal["services"], "jobs": turn.job_ids}, thread.project_id)
    db.commit()
    return {"job_ids": turn.job_ids}
