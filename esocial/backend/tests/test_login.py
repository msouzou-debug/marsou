"""Sign-in the eFinance way: Windows user name and password checked by Active Directory, plus local accounts."""
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import auth
from app.config import settings
from app.main import app
from app.models import AuditLog, User

from .conftest import ADMIN


def client():
    return TestClient(app, headers={"X-ESocial": "1"})


def test_off_unless_ldap_mode():
    assert client().post("/api/auth/login", json={"username": "editor1", "password": "x"}).status_code == 404


def test_windows_password_and_lockout(monkeypatch, db):
    monkeypatch.setattr(settings, "auth_mode", "ldap")
    seen = []
    monkeypatch.setattr(auth, "ad_bind", lambda u, p: seen.append((u, p)) or p == "Right-Password-1")
    c = client()
    bad = c.post("/api/auth/login", json={"username": "editor1", "password": "nope"})
    unknown = c.post("/api/auth/login", json={"username": "nobody", "password": "Right-Password-1"})
    assert bad.status_code == unknown.status_code == 401 and bad.json() == unknown.json()          # same answer: nothing to probe
    assert seen == [("editor1", "nope")]                                                           # an unknown user never reaches the directory
    ok = c.post("/api/auth/login", json={"username": "IHCIS\\\\Editor1", "password": "Right-Password-1"})   # DOMAIN\\user and capitals are accepted
    assert ok.status_code == 200 and ok.json()["email"] == "editor1@shso.org.cy" and c.get("/api/posts").status_code == 200
    u = db.scalar(select(User).where(User.username == "editor1"))
    assert u.password_hash is None                                                                 # the Windows password is never stored
    # five wrong passwords lock the account, even for the right password, until the time passes
    c2 = client()
    for _ in range(5):
        assert c2.post("/api/auth/login", json={"username": "viewer", "password": "wrong"}).status_code == 401
    assert c2.post("/api/auth/login", json={"username": "viewer", "password": "Right-Password-1"}).status_code == 401
    db.expire_all()
    v = db.scalar(select(User).where(User.username == "viewer"))
    assert v.locked_until is not None and db.scalar(select(AuditLog).where(AuditLog.action == "login.locked", AuditLog.entity_id == str(v.id)))
    v.locked_until = None
    db.commit()
    assert c2.post("/api/auth/login", json={"username": "viewer", "password": "Right-Password-1"}).status_code == 200
    assert c2.post("/api/auth/login", json={"username": "former.user", "password": "Right-Password-1"}).status_code == 401   # switched-off user
    assert c2.post("/api/auth/login", json={"username": "a b;--", "password": "x"}).status_code == 401
    monkeypatch.setattr(auth, "ad_bind", lambda u, p: (_ for _ in ()).throw(OSError("no route")))
    assert client().post("/api/auth/login", json={"username": "editor2", "password": "x"}).status_code == 503              # directory down


def test_local_account_and_admin_adds_people(monkeypatch, db, login):
    monkeypatch.setattr(settings, "auth_mode", "ldap")
    monkeypatch.setattr(auth, "ad_bind", lambda u, p: False)                                       # the directory would say no
    u = db.scalar(select(User).where(User.username == "approver"))
    u.password_hash = auth.hash_password("A-long-local-password")
    db.commit()
    assert "A-long-local-password" not in u.password_hash and u.password_hash.startswith("scrypt$")
    c = client()
    assert c.post("/api/auth/login", json={"username": "approver", "password": "wrong"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "approver", "password": "A-long-local-password"}).status_code == 200
    u.password_hash, u.failed_logins = None, 0
    db.commit()
    monkeypatch.setattr(settings, "auth_mode", "dev")
    admin = login(ADMIN)
    monkeypatch.setattr(settings, "auth_mode", "ldap")
    new = admin.post("/api/admin/users", json={"username": "M.Pavlou", "name": "Μέλος ομάδας Μάρκετινγκ", "email": "m.pavlou@shso.org.cy"})
    assert new.status_code == 201 and new.json()["username"] == "m.pavlou" and new.json()["roles"] == [] and new.json()["local"] is False
    assert admin.post("/api/admin/users", json={"username": "m.pavlou", "name": "Διπλός", "email": "other@shso.org.cy"}).status_code == 409
    assert admin.put(f"/api/admin/users/{new.json()['id']}", json={"roles": [{"role": "editor"}]}).json()["roles"][0]["role"] == "editor"
    assert client().get("/api/auth/mode").json() == {"mode": "ldap"}                               # no user list is shown outside dev


def test_production_accepts_ldap(monkeypatch):
    import importlib
    import os

    from app import config
    monkeypatch.setenv("ESOCIAL_ENV", "prod")
    monkeypatch.setenv("AUTH_MODE", "ldap")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    assert config.Settings().auth_mode == "ldap"
    monkeypatch.setenv("AUTH_MODE", "dev")
    try:
        config.Settings()
        assert False, "dev sign-in must be refused in production"
    except RuntimeError:
        pass
