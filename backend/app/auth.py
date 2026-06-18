"""Session auth: GitHub OAuth web flow or zero-setup dev mode.

The session is a signed JWT in an httpOnly cookie. In dev mode every request is
served as an auto-provisioned local user, so the rest of the stack (and the
frontend) is identical in both modes.
"""
from datetime import datetime, timedelta, timezone

import httpx
import jwt
from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

COOKIE_NAME = "atlas_session"
SESSION_DAYS = 14


def make_session_token(user_id: int) -> str:
    payload = {
        "uid": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def github_login_url(state: str) -> str:
    return (
        "https://github.com/login/oauth/authorize"
        f"?client_id={settings.github_client_id}&state={state}&scope=repo%20read:user"
    )


def exchange_code_for_token(code: str) -> str:
    resp = httpx.post(
        "https://github.com/login/oauth/access_token",
        data={
            "client_id": settings.github_client_id,
            "client_secret": settings.github_client_secret,
            "code": code,
        },
        headers={"Accept": "application/json"},
        timeout=20,
    )
    resp.raise_for_status()
    token = resp.json().get("access_token")
    if not token:
        raise HTTPException(401, "GitHub OAuth exchange failed")
    return token


def fetch_github_user(token: str) -> dict:
    resp = httpx.get(
        "https://api.github.com/user",
        headers={"Authorization": f"Bearer {token}"},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def upsert_github_user(db: Session, gh: dict, token: str) -> User:
    user = db.query(User).filter(User.github_id == gh["id"]).first()
    if not user:
        user = User(github_id=gh["id"], login=gh["login"])
        db.add(user)
    user.login = gh["login"]
    user.name = gh.get("name")
    user.avatar_url = gh.get("avatar_url")
    user.access_token = token
    db.commit()
    return user


def get_dev_user(db: Session) -> User:
    user = db.query(User).filter(User.login == "dev").first()
    if not user:
        user = User(login="dev", name="Local Developer")
        db.add(user)
        db.commit()
    return user


def get_current_user(
    db: Session = Depends(get_db),
    atlas_session: str | None = Cookie(default=None, alias=COOKIE_NAME),
) -> User:
    if settings.auth_mode == "dev":
        return get_dev_user(db)
    if not atlas_session:
        raise HTTPException(401, "not authenticated")
    try:
        payload = jwt.decode(atlas_session, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "invalid session")
    user = db.get(User, payload.get("uid"))
    if not user:
        raise HTTPException(401, "unknown user")
    return user
