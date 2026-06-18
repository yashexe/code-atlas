import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..auth import (
    COOKIE_NAME,
    exchange_code_for_token,
    fetch_github_user,
    get_current_user,
    github_login_url,
    make_session_token,
    upsert_github_user,
)
from ..config import settings
from ..db import get_db
from ..models import User

router = APIRouter()


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {
        "id": user.id,
        "login": user.login,
        "name": user.name,
        "avatar_url": user.avatar_url,
        "auth_mode": settings.auth_mode,
    }


@router.get("/login")
def login() -> dict:
    if settings.auth_mode == "dev":
        return {"mode": "dev", "url": None}
    if not settings.github_client_id:
        raise HTTPException(500, "GITHUB_CLIENT_ID not configured")
    return {"mode": "github", "url": github_login_url(secrets.token_urlsafe(16))}


@router.get("/callback")
def callback(code: str, db: Session = Depends(get_db)) -> RedirectResponse:
    token = exchange_code_for_token(code)
    gh = fetch_github_user(token)
    user = upsert_github_user(db, gh, token)
    response = RedirectResponse(settings.frontend_origin)
    response.set_cookie(
        COOKIE_NAME,
        make_session_token(user.id),
        httponly=True,
        samesite="lax",
        max_age=14 * 86400,
    )
    return response


@router.post("/logout")
def logout() -> dict:
    response = RedirectResponse(settings.frontend_origin)
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}
