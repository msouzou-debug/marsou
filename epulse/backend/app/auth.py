"""Sign-in and rights, the eSocial / eFinance way.

AUTH_MODE=ldap: user name and password. A local account (password kept only as a scrypt hash) is checked first;
with AD_ENABLED=1 a person without a local password is checked by Active Directory (direct bind, certificate checked).
AUTH_MODE=dev: a user picker for development. Refused in production.
"""
import hashlib
import os
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, catalog
from .config import settings
from .db import get_db, now
from .models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid, ts = request.session.get("uid"), request.session.get("ts", 0)
    if not uid or now().timestamp() - ts > settings.session_hours * 3600:
        raise HTTPException(401, "Not signed in")
    user = db.get(User, uid)
    if not user or not user.active:
        raise HTTPException(401, "Not signed in")
    if user.must_change_password and not request.url.path.startswith("/api/auth/"):
        raise HTTPException(403, "PASSWORD_CHANGE")
    return user


def can(user: User, perm: str) -> bool:
    return bool({r.role for r in user.roles} & catalog.PERMS[perm])


def require(perm: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not can(user, perm):
            raise HTTPException(403, f"Missing permission: {perm}")
        return user
    return dep


def user_out(user: User) -> dict:
    return {"id": user.id, "name": user.name, "username": user.username, "email": user.email, "lang": user.lang,
            "local": bool(user.password_hash), "must_change": user.must_change_password, "roles": [r.role for r in user.roles],
            "perms": {p: can(user, p) for p in catalog.PERMS}}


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
    out = {"mode": settings.auth_mode, "pw_min": settings.password_min, "ad": settings.ad_enabled}
    if settings.auth_mode == "dev":
        out["users"] = [{"username": u.username, "name": u.name, "roles": [r.role for r in u.roles]}
                        for u in db.scalars(select(User).where(User.active).order_by(User.id))]
    return out


class DevLogin(BaseModel):
    username: str


@router.post("/dev-login")
def dev_login(body: DevLogin, request: Request, db: Session = Depends(get_db)):
    if settings.auth_mode != "dev":
        raise HTTPException(404)
    user = db.scalar(select(User).where(User.username == body.username, User.active))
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


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return "scrypt$" + salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        return secrets.compare_digest(hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32).hex(), digest)
    except Exception:
        return False


def ad_bind(username: str, password: str) -> bool:
    """True when Active Directory accepts the user name and password: a direct simple bind as <user>@<domain>,
    certificate always checked, StartTLS before the bind on port 389. NOT TESTED against the SHSO directory."""
    import ssl

    import ldap3

    tls = ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=settings.ad_ca_file or None)
    server = ldap3.Server(settings.ad_server, port=settings.ad_port, use_ssl=settings.ad_use_ssl, tls=tls, get_info=ldap3.NONE, connect_timeout=5)
    conn = ldap3.Connection(server, user=f"{username}@{settings.ad_domain}", password=password, authentication=ldap3.SIMPLE, receive_timeout=10)
    try:
        if not settings.ad_use_ssl:
            conn.open()
            if not conn.start_tls():
                raise OSError("StartTLS failed")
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
    """Only people the administrator has added get in. The answer is the same for a wrong password, an unknown
    user and a locked account, so nothing can be probed."""
    if settings.auth_mode != "ldap":
        raise HTTPException(404)
    bad = HTTPException(401, "Wrong user name or password, or the account is locked for a few minutes")
    name = body.username.strip().lower().split("\\")[-1].split("@")[0]
    if not name or not body.password or len(body.password) > 256 or not all(c.isalnum() or c in "._-" for c in name):
        raise bad
    user = db.scalar(select(User).where(User.username == name))
    if not user or not user.active or (user.locked_until and user.locked_until > now()):
        raise bad
    try:
        ok = bool(user.password_hash) and check_password(body.password, user.password_hash)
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


class NewPassword(BaseModel):
    current: str
    new: str


@router.post("/password")
def change_password(body: NewPassword, user: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if not u.password_hash or not check_password(body.current, u.password_hash):
        raise HTTPException(400, "The current password is not right")
    if len(body.new) < settings.password_min or body.new == body.current:
        raise HTTPException(422, f"The new password needs {settings.password_min} characters or more and must differ from the old one")
    u.password_hash, u.must_change_password = hash_password(body.new), False
    audit.log(db, u, "user.password", "user", u.id)
    return user_out(u)
