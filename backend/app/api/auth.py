import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import get_settings
from ..database import get_db
from ..models import AuthSession, User
from ..repository import serialize
from ..schemas import Login, Preferences
from ..security import ROLE_PERMISSIONS, audit, current_user, digest, password_hash, password_matches


router = APIRouter(prefix="/auth", tags=["Authentication"])
DUMMY_PASSWORD_HASH = password_hash(secrets.token_urlsafe(32))


@router.post("/login")
def login(body: Login, response: Response, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    origin = request.headers.get("origin")
    if origin and origin not in settings.origins:
        raise HTTPException(403, "This request origin is not allowed.")
    user = db.scalar(select(User).where(User.email == body.email.lower(), User.active.is_(True)))
    valid_password = password_matches(body.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if user is None or not valid_password:
        raise HTTPException(401, "The email or password is incorrect.")
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    db.add(AuthSession(organisation_id=user.organisation_id, user_id=user.id, token_hash=digest(token), csrf_hash=digest(csrf), expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.session_hours)))
    audit(db, user, "auth.login", "user", user.id)
    db.commit()
    response.set_cookie("nexus_session", token, httponly=True, secure=settings.production, samesite="strict", max_age=settings.session_hours * 3600, path="/")
    response.set_cookie("nexus_csrf", csrf, httponly=False, secure=settings.production, samesite="strict", max_age=settings.session_hours * 3600, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"user": serialize(user), "permissions": sorted(ROLE_PERMISSIONS[user.role])}


@router.get("/me")
def me(response: Response, user: User = Depends(current_user)):
    response.headers["Cache-Control"] = "no-store"
    return {"user": serialize(user), "permissions": sorted(ROLE_PERMISSIONS[user.role])}


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    token = request.cookies.get("nexus_session", "")
    auth = db.scalar(select(AuthSession).where(AuthSession.token_hash == digest(token)))
    if auth:
        auth.revoked = True
    audit(db, user, "auth.logout", "user", user.id)
    db.commit()
    response.delete_cookie("nexus_session", path="/")
    response.delete_cookie("nexus_csrf", path="/")
    return {"status": "success", "message": "Signed out."}


@router.patch("/preferences")
def preferences(body: Preferences, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.default_project_id:
        from ..security import project_access
        project_access(db, user, body.default_project_id)
    user = db.get(User, user.id)
    user.preferences = body.model_dump()
    audit(db, user, "user.preferences_updated", "user", user.id)
    db.commit()
    return serialize(user)
