"""Shared pytest fixtures using mongomock for isolated API and DB testing."""

from collections.abc import Generator
import mongomock
import pytest
from fastapi.testclient import TestClient
from pymongo.database import Database

from app.api.dependencies import get_gemini_service
from app.core.config import Settings
from app.db.indexes import ensure_collections, ensure_indexes
from app.db.mongodb import get_db, mongo_manager
from app.main import app
from app.services.gemini_service import GeminiService


@pytest.fixture()
def mock_db() -> Generator[Database, None, None]:
    """Provide a fresh mongomock database with RetainIQ collections and indexes."""
    client = mongomock.MongoClient()
    db = client["retainiq_test"]
    ensure_collections(db)
    ensure_indexes(db)
    yield db
    client.close()


@pytest.fixture()
def api_client(mock_db: Database, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Provide an isolated FastAPI TestClient using mongomock and offline Gemini default."""
    monkeypatch.setattr(mongo_manager, "connect", lambda *_args, **_kwargs: mock_db)
    monkeypatch.setattr(mongo_manager, "close", lambda: None)
    offline_gemini = GeminiService(settings=Settings(_env_file=None, gemini_api_key=None))
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_gemini_service] = lambda: offline_gemini
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
