"""Development only: three role-named accounts for the user picker (AUTH_MODE=dev) and demo data.
    python -m app.seed
On the server, accounts come from eSocial (python -m app.users import-esocial) or `python -m app.users add`."""
from sqlalchemy import select

from . import demo
from .db import Base, SessionLocal, engine
from .models import User, UserRole

USERS = [("admin", "Διαχειριστής", "admin"), ("marketing", "Μάρκετινγκ", "analyst"), ("management", "Διοίκηση", "management")]


def users(db) -> None:
    for username, name, role in USERS:
        if not db.scalar(select(User.id).where(User.username == username)):
            db.add(User(username=username, name=name, email=f"{username}@example.invalid", roles=[UserRole(role=role, granted_by="seed")]))


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        users(s)
        print(demo.generate(s))
        s.commit()
