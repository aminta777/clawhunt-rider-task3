"""Pytest fixtures for the ClawHunt 1806 task 3/5 MVP contract tests.

Fresh temp SQLite DB per session, seeded deterministically by
scripts/generate_leads.py (seed 42: 100 lead rows -> 85 unique leads,
30 candidates, a few bookings). Serves the REAL backend app with its DB
dependency overridden to the test DB.

Staff auth: ``Authorization: Bearer demo-staff-token``.
"""
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "backend"), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

STAFF_TOKEN = "demo-staff-token"
AUTH_HEADERS = {"Authorization": f"Bearer {STAFF_TOKEN}"}


@pytest.fixture(scope="session")
def test_db(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("clawhunt-test-db") / "test.db"
    db_url = f"sqlite:///{db_path}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["STAFF_TOKEN"] = STAFF_TOKEN
    # Keep the mock-vault file out of the repo during tests.
    os.environ["VAULT_MOCK_FILE"] = str(tmp_path_factory.mktemp("vault") / "vault-mock.json")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session, sessionmaker

    from backend.app.main import app
    from backend.app.database import get_db
    from backend.app.models import Base

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    from generate_leads import seed

    with Session(engine) as session:
        summary = seed(session, count=100, seed=42)
        session.commit()

    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _test_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _test_get_db
    yield {"engine": engine, "app": app, "summary": summary, "db_url": db_url}


@pytest.fixture(scope="session")
def client(test_db):
    from fastapi.testclient import TestClient

    with TestClient(test_db["app"], headers=AUTH_HEADERS) as c:
        yield c


@pytest.fixture(scope="session")
def anon_client(test_db):
    from fastapi.testclient import TestClient

    with TestClient(test_db["app"]) as c:
        yield c


@pytest.fixture(scope="session")
def seed_summary(test_db):
    return test_db["summary"]
