"""Create the first administrator, or a local account, from the server's command line.

    python -m app.users add <windows user name> "<full name>" <e-mail> --roles admin,approver
    python -m app.users add <user name> "<full name>" <e-mail> --roles admin --local     (asks for a password)
    python -m app.users password <user name>                                             (new password for a local account)

A local account's password is stored only as a scrypt hash. Until Active Directory is set up (AD_ENABLED=0) every
account is local: create the first administrator here with --local, the rest from the Users screen.
With AD_ENABLED=1 a person added without --local signs in with their Windows password, which eSocial never stores.
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from . import audit, rules
from .auth import hash_password
from .config import settings
from .db import SessionLocal
from .models import User, UserRole


def _ask() -> str:
    a, b = getpass.getpass(f"Password ({settings.password_min} characters or more): "), getpass.getpass("Again: ")
    if a != b or len(a) < settings.password_min:
        sys.exit(f"The passwords differ or are shorter than {settings.password_min} characters.")
    return a


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.users")
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    add.add_argument("username"), add.add_argument("name"), add.add_argument("email")
    add.add_argument("--roles", default="editor")
    add.add_argument("--local", action="store_true")
    pw = sub.add_parser("password")
    pw.add_argument("username")
    a = ap.parse_args()
    with SessionLocal() as db:
        from . import runtime

        runtime.refresh(db, force=True)  # the shortest password may have been changed on the Settings screen
        if a.cmd == "add":
            roles = [r.strip() for r in a.roles.split(",") if r.strip()]
            if any(r not in rules.RKEYS or r == "contrib" for r in roles):
                sys.exit("Roles: admin, approver, editor, inbox, viewer (a hospital contributor is added in the application).")
            if db.scalar(select(User.id).where((User.username == a.username.lower()) | (User.email == a.email.lower()))):
                sys.exit("A user with this user name or e-mail already exists.")
            u = User(username=a.username.lower(), name=a.name, email=a.email.lower(), password_hash=hash_password(_ask()) if a.local else None,
                     roles=[UserRole(role=r, granted_by="server command line") for r in roles])
            db.add(u)
            db.flush()
            audit.log(db, None, "user.create", "user", u.id, None, {"username": u.username, "roles": roles, "local": a.local}, actor="server command line")
            print(f"Added {u.username} ({', '.join(roles)})" + (" as a local account." if a.local else ". Signs in with the Windows password."))
        else:
            u = db.scalar(select(User).where(User.username == a.username.lower()))
            if not u:
                sys.exit("No user with this user name.")
            u.password_hash, u.failed_logins, u.locked_until, u.must_change_password = hash_password(_ask()), 0, None, False
            audit.log(db, None, "user.password", "user", u.id, actor="server command line")
            print("Password changed.")
        db.commit()


if __name__ == "__main__":
    main()
