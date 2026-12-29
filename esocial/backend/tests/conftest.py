import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="esocial_test_")
os.environ.setdefault("LISTEN_TV_SITES", "0")   # older tests count the searches; the TV search has its own test
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.update({"ESOCIAL_ENV": "dev", "AUTH_MODE": "dev", "STORAGE": "local", "STORAGE_DIR": _tmp + "/media",
                   "SMTP_HOST": "", "CLAUDE_GATEWAY_URL": ""})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

EDITOR, APPROVER, ADMIN = "editor1@shso.org.cy", "approver@shso.org.cy", "admin@shso.org.cy"
LCA, LIM, VIEWER, INBOX = "contributor.lca@shso.org.cy", "contributor.lim@shso.org.cy", "viewer@shso.org.cy", "patient.rights@shso.org.cy"
EDITOR2 = "editor2@shso.org.cy"


@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed.reference(db, samples=True)
        seed.sample(db)
        db.commit()
    yield


@pytest.fixture
def login():
    def _login(email: str) -> TestClient:
        c = TestClient(app, headers={"X-ESocial": "1"})
        r = c.post("/api/auth/dev-login", json={"email": email})
        assert r.status_code == 200, r.text
        return c

    return _login


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s
