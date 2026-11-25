import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def prepare_tables():
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture(autouse=True)
def disable_llm_in_tests(monkeypatch):
    """Unit tests assert rule-engine labels; keep real DashScope key for manual/API use only."""
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "llm_fallback_to_rules", True)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def unique_email():
    return f"test_{uuid.uuid4().hex[:10]}@example.com"


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
