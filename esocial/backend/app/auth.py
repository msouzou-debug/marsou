"""Sign-in and the rights layer.

AUTH_MODE=entra: Microsoft Entra ID (OpenID Connect, authorization code flow). Roles come
from the user's Entra groups on every sign-in.
AUTH_MODE=dev: a user picker for development and UAT rehearsal. Refused in production.
"""
import secrets
from datetime import timedelta

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, rules
from .config import settings
from .db import get_db, now
from .models import User, UserRole

router = APIRouter(prefix="/api/auth", tags=["auth"])


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid, ts = request.session.get("uid"), request.session.get("ts", 0)
    if not uid or now().timestamp() - ts > settings.session_hours * 3600:
        raise HTTPException(401, "Not signed in")
    user = db.get(User, uid)
    if not user or not user.active:
        raise HTTPException(401, "Not signed in")
    return user


def role_pairs(user: User) -> list[tuple[str, str | None]]:
    return [(r.role, r.unit_key) for r in user.roles]


def grant(user: User, perm: str) -> rules.Grant:
    return rules.grant(perm, role_pairs(user))


def require(perm: str):
    """Dependency: 403 unless the user holds the permission in some form (full, unit or own)."""

    def dep(user: User = Depends(current_user)) -> User:
        if not grant(user, perm):
            raise HTTPException(403, f"Missing permission: {perm}")
        return user

    return dep


def check(user: User, perm: str, unit_keys=(), is_owner=False) -> None:
    if not grant(user, perm).allows(unit_keys, is_owner):
        raise HTTPException(403, f"Missing permission: {perm}")


def user_out(user: User) -> dict:
    perms = {}
    for p in rules.PMAP:
        g = grant(user, p)
        perms[p] = {"full": g.full, "units": sorted(g.units), "own": g.own} if g else None
    return {"id": user.id, "name": user.name, "email": user.email, "lang": user.lang,
            "roles": [{"role": r.role, "unit": r.unit_key} for r in user.roles], "perms": perms}


def _login(request: Request, db: Session, user: User) -> None:
    user.last_login = now()
    request.session.clear()
    request.session.update({"uid": user.id, "ts": now().timestamp()})
    audit.log(db, user, "login", "user", user.id)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.get("/mode")
def mode(db: Session = Depends(get_db)):
    out = {"mode": settings.auth_mode}
    if settings.auth_mode == "dev":
        users = db.scalars(select(User).where(User.active).order_by(User.id)).all()
        out["users"] = [{"email": u.email, "name": u.name, "roles": [r.role for r in u.roles]} for u in users]
    return out


class DevLogin(BaseModel):
    email: str


@router.post("/dev-login")
def dev_login(body: DevLogin, request: Request, db: Session = Depends(get_db)):
    if settings.auth_mode != "dev":
        raise HTTPException(404)
    user = db.scalar(select(User).where(User.email == body.email, User.active))
    if not user:
        raise HTTPException(401, "Unknown user")
    _login(request, db, user)
    return user_out(user)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


class Lang(BaseModel):
    lang: str


@router.put("/lang")
def set_lang(body: Lang, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.lang not in ("el", "en"):
        raise HTTPException(422, "lang must be el or en")
    db.get(User, user.id).lang = body.lang
    return {"lang": body.lang}


# ---------------- Entra ID ----------------
def _authority() -> str:
    return f"https://login.microsoftonline.com/{settings.entra_tenant}"


def roles_from_groups(groups: list[str]) -> list[tuple[str, str | None]]:
    """Map Entra groups to roles. Accepts group names (ESOCIAL-EDITOR, ESOCIAL-CONTRIB-LCA)
    or, through ENTRA_GROUP_MAP, group object ids. Entra sends ids unless IT configures names."""
    out: list[tuple[str, str | None]] = []
    for g in groups:
        spec = settings.entra_group_map.get(g)
        if not spec and g.upper().startswith("ESOCIAL-"):
            rest = g.upper()[len("ESOCIAL-"):]
            spec = "contrib:" + rest[len("CONTRIB-"):].lower() if rest.startswith("CONTRIB-") else rest.lower()
        if not spec:
            continue
        role, _, unit = spec.partition(":")
        if role in rules.RKEYS and (role != "contrib" or unit) and (role, unit or None) not in out:
            out.append((role, unit or None))
    return out


@router.get("/login")
def entra_login(request: Request):
    if settings.auth_mode != "entra":
        raise HTTPException(404)
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    request.session.update({"oidc_state": state, "oidc_nonce": nonce})
    q = httpx.QueryParams({"client_id": settings.entra_client_id, "response_type": "code",
                           "redirect_uri": settings.public_url + "/api/auth/callback", "response_mode": "query",
                           "scope": "openid profile email" + (" offline_access Files.Read.All" if settings.cloud_files else ""),
                           "state": state, "nonce": nonce})
    return RedirectResponse(f"{_authority()}/oauth2/v2.0/authorize?{q}")


@router.get("/callback")
def entra_callback(request: Request, code: str = "", state: str = "", db: Session = Depends(get_db)):
    if settings.auth_mode != "entra":
        raise HTTPException(404)
    if not code or not state or not secrets.compare_digest(state, request.session.get("oidc_state", "")):
        raise HTTPException(400, "Sign-in failed (state)")
    tok = httpx.post(f"{_authority()}/oauth2/v2.0/token", timeout=15, data={
        "client_id": settings.entra_client_id, "client_secret": settings.entra_client_secret,
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": settings.public_url + "/api/auth/callback"})
    if tok.status_code != 200:
        raise HTTPException(400, "Sign-in failed (token)")
    id_token = tok.json()["id_token"]
    key = jwt.PyJWKClient(f"{_authority()}/discovery/v2.0/keys").get_signing_key_from_jwt(id_token)
    claims = jwt.decode(id_token, key.key, algorithms=["RS256"], audience=settings.entra_client_id,
                        issuer=f"{_authority()}/v2.0")
    if claims.get("nonce") != request.session.get("oidc_nonce"):
        raise HTTPException(400, "Sign-in failed (nonce)")
    roles = roles_from_groups(claims.get("groups", []))
    if not roles:
        raise HTTPException(403, "No eSocial role. Ask the administrator for access.")
    email = (claims.get("email") or claims.get("preferred_username") or "").lower()
    user = db.scalar(select(User).where(User.entra_oid == claims["oid"])) or db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, name=claims.get("name") or email)
        db.add(user)
    user.entra_oid, user.name, user.active = claims["oid"], claims.get("name") or user.name, True
    before = sorted(role_pairs(user), key=str) if user.id else []
    if sorted(roles, key=str) != before:
        user.roles = [UserRole(role=r, unit_key=u, granted_by="Entra ID") for r, u in roles]
        db.flush()
        audit.log(db, None, "roles.sync", "user", user.id, {"roles": before}, {"roles": roles}, actor="Entra ID")
    db.flush()
    if settings.cloud_files:
        from . import graph

        graph.save_user_tokens(db, user, tok.json())
    _login(request, db, user)
    return RedirectResponse(settings.public_url + "/")
