import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.rate_limit import rate_limiter
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import app
from app.ml.pipeline import ensure_models_ready
from app.ml.synthetic_data import seed_database


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, seed=42)
        ensure_models_ready(db)
    finally:
        db.close()
    yield


@pytest.fixture(autouse=True)
def clear_rate_limits():
    rate_limiter.reset()
    yield


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


def login_token(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]
