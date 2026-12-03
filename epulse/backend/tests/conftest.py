import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="epulse_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ.update({"EPULSE_ENV": "dev", "AUTH_MODE": "dev", "CLAUDE_GATEWAY_KEY": "", "CLAUDE_GATEWAY_URL": ""})

from datetime import date  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import demo, seed  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

END = date(2026, 11, 30)


@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed.users(db)
        demo.generate(db, days=120, end=END)
        db.commit()
    yield


@pytest.fixture
def login():
    def _login(username: str) -> TestClient:
        c = TestClient(app, headers={"X-EPulse": "1"})
        r = c.post("/api/auth/dev-login", json={"username": username})
        assert r.status_code == 200, r.text
        return c
    return _login


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s
