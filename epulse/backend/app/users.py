"""Accounts from the server's command line.

    python -m app.users add <user name> "<full name>" <e-mail> --roles admin        (asks for a password)
    python -m app.users password <user name>
    python -m app.users import-esocial "<eSocial DATABASE_URL>"

import-esocial copies user name, full name, e-mail and role from eSocial's users table (same server). It copies
no password: each person gets a temporary one, printed once, and must set their own at first sign-in.
eSocial roles map to ePulse roles: admin -> admin, everything else -> analyst (Marketing).
"""
import argparse
import getpass
import secrets
import sys

from sqlalchemy import create_engine, select, text

from . import audit, catalog
from .auth import hash_password
from .config import settings
from .db import SessionLocal
from .models import User, UserRole


def _ask() -> str:
    a, b = getpass.getpass(f"Password ({settings.password_min} characters or more): "), getpass.getpass("Again: ")
    if a != b or len(a) < settings.password_min:
        sys.exit(f"The passwords differ or are shorter than {settings.password_min} characters.")
    return a


def temp_password() -> str:
    return secrets.token_urlsafe(9)


def import_esocial(db, url: str) -> list[tuple[str, str, str]]:
    src = create_engine(url.replace("postgresql://", "postgresql+psycopg://") if url.startswith("postgresql://") else url)
    with src.connect() as c:
        rows = c.execute(text("SELECT u.username, u.name, u.email, u.active, (SELECT string_agg(r.role, ',') FROM user_roles r WHERE r.user_id = u.id) "
                              "FROM users u WHERE u.username IS NOT NULL") if not url.startswith("sqlite") else
                         text("SELECT u.username, u.name, u.email, u.active, (SELECT group_concat(r.role) FROM user_roles r WHERE r.user_id = u.id) "
                              "FROM users u WHERE u.username IS NOT NULL")).all()
    made = []
    for username, name, email, active, roles in rows:
        if not active or db.scalar(select(User.id).where((User.username == username) | (User.email == email))):
            continue
        role = "admin" if "admin" in (roles or "").split(",") else "analyst"
        pw = temp_password()
        u = User(username=username, name=name, email=email, password_hash=hash_password(pw), must_change_password=True,
                 roles=[UserRole(role=role, granted_by="import from eSocial")])
        db.add(u)
        db.flush()
        audit.log(db, None, "user.create", "user", u.id, {"username": username, "role": role, "from": "eSocial"}, actor="server command line")
        made.append((username, role, pw))
    return made


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.users")
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    add.add_argument("username"), add.add_argument("name"), add.add_argument("email")
    add.add_argument("--roles", default="analyst")
    pw = sub.add_parser("password")
    pw.add_argument("username")
    imp = sub.add_parser("import-esocial")
    imp.add_argument("url")
    a = ap.parse_args()
    with SessionLocal() as db:
        if a.cmd == "add":
            roles = [r.strip() for r in a.roles.split(",") if r.strip()]
            if any(r not in catalog.ROLES for r in roles):
                sys.exit("Roles: " + ", ".join(catalog.ROLES))
            if db.scalar(select(User.id).where((User.username == a.username.lower()) | (User.email == a.email.lower()))):
                sys.exit("A user with this user name or e-mail already exists.")
            u = User(username=a.username.lower(), name=a.name, email=a.email.lower(), password_hash=hash_password(_ask()),
                     roles=[UserRole(role=r, granted_by="server command line") for r in roles])
            db.add(u)
            db.flush()
            audit.log(db, None, "user.create", "user", u.id, {"username": u.username, "roles": roles}, actor="server command line")
            print(f"Added {u.username} ({', '.join(roles)}).")
        elif a.cmd == "password":
            u = db.scalar(select(User).where(User.username == a.username.lower()))
            if not u:
                sys.exit("No user with this user name.")
            u.password_hash, u.failed_logins, u.locked_until, u.must_change_password = hash_password(_ask()), 0, None, False
            audit.log(db, None, "user.password", "user", u.id, actor="server command line")
            print("Password changed.")
        else:
            made = import_esocial(db, a.url)
            if not made:
                print("No new users to copy.")
            for username, role, pw in made:
                print(f"  {username:<24} {role:<8} temporary password: {pw}")
            if made:
                print("Give each person their temporary password. They must set their own at first sign-in. This list is not stored.")
        db.commit()


if __name__ == "__main__":
    main()
