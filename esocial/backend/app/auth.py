"""Sign-in and the rights layer.

AUTH_MODE=ldap: user name and password. A local account (password kept only as a scrypt hash) is checked first;
with AD_ENABLED=1 a person without a local password is checked by Active Directory.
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
    if user.must_change_password and not request.url.path.startswith("/api/auth/"):
        raise HTTPException(403, "PASSWORD_CHANGE")  # a temporary password opens nothing but the change-password screen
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
    return {"id": user.id, "name": user.name, "email": user.email, "lang": user.lang, "local": bool(user.password_hash), "must_change": user.must_change_password,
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
    if settings.auth_mode == "ldap":
        out["ad"], out["pw_min"] = settings.ad_enabled, settings.password_min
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


# ---------------- Windows user name and password (Active Directory), plus local accounts ----------------
def hash_password(password: str) -> str:
    import hashlib
    import os

    salt = os.urandom(16)
    return "scrypt$" + salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()


def check_password(password: str, stored: str) -> bool:
    import hashlib

    try:
        _, salt, digest = stored.split("$")
        return secrets.compare_digest(hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32).hex(), digest)
    except Exception:
        return False


def ad_bind(username: str, password: str) -> bool:
    """True when Active Directory accepts the user name and password. Built the way eFinance does it: a direct simple
    bind as <user>@<domain>, the certificate always checked, and on port 389 StartTLS before the bind so the password
    never travels in clear. NOT TESTED against the SHSO directory."""
    import ssl

    import ldap3

    tls = ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=settings.ad_ca_file or None)
    server = ldap3.Server(settings.ad_server, port=settings.ad_port, use_ssl=settings.ad_use_ssl, tls=tls, get_info=ldap3.NONE, connect_timeout=5)
    conn = ldap3.Connection(server, user=f"{username}@{settings.ad_domain}", password=password, authentication=ldap3.SIMPLE, receive_timeout=10)
    try:
        if not settings.ad_use_ssl:
            conn.open()
            if not conn.start_tls():
                raise OSError("StartTLS failed")  # stop: never bind without encryption
        return bool(conn.bind())
    finally:
        try:
            conn.unbind()
        except Exception:
            pass


class PasswordLogin(BaseModel):
    username: str
    password: str


@router.post("/login")
def password_login(body: PasswordLogin, request: Request, db: Session = Depends(get_db)):
    """A person gets in only if the administrator has added them to eSocial; the directory only checks the password.
    The answer is the same for a wrong password, an unknown user and a locked account, so nothing can be probed."""
    if settings.auth_mode != "ldap":
        raise HTTPException(404)
    bad = HTTPException(401, "Wrong user name or password, or the account is locked for a few minutes")
    name = body.username.strip().lower().split("\\")[-1].split("@")[0]
    if not name or not body.password or len(body.password) > 256 or not all(c.isalnum() or c in "._-" for c in name):
        raise bad
    user = db.scalar(select(User).where(User.username == name))
    if not user or not user.active:
        raise bad
    if user.locked_until and user.locked_until > now():
        raise bad
    try:
        ok = bool(user.password_hash) and check_password(body.password, user.password_hash)  # a local account wins, as in eFinance
        if not ok and not user.password_hash and settings.ad_enabled:
            ok = ad_bind(name, body.password)
    except Exception:
        raise HTTPException(503, "The directory is not answering. Try again in a moment")
    if not ok:
        user.failed_logins += 1
        if user.failed_logins >= settings.login_max_fails:
            user.locked_until, user.failed_logins = now() + timedelta(minutes=settings.login_lock_minutes), 0
            audit.log(db, user, "login.locked", "user", user.id)
        db.commit()
        raise bad
    user.failed_logins, user.locked_until = 0, None
    _login(request, db, user)
    return user_out(user)


def password_ok(p: str) -> bool:
    return settings.password_min <= len(p) <= 256


class PasswordChange(BaseModel):
    current: str
    new: str


@router.post("/password")
def change_password(body: PasswordChange, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A person with a local account changes their own password. Needed after the administrator sets a temporary one."""
    u = db.get(User, user.id)
    if not u.password_hash:
        raise HTTPException(409, "This account has no eSocial password")
    if len(body.current) > 256 or not check_password(body.current, u.password_hash):
        raise HTTPException(403, "The current password is wrong")
    if not password_ok(body.new) or body.new == body.current or body.new.lower() in (u.username or "", u.email):
        raise HTTPException(422, f"The new password needs {settings.password_min} characters or more and must differ from the current one")
    u.password_hash, u.must_change_password = hash_password(body.new), False
    audit.log(db, u, "user.password", "user", u.id)
    return user_out(u)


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
