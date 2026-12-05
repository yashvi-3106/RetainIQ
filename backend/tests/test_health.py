"""Tests for the RetainIQ health-check endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    """Root endpoint should return basic API metadata."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "RetainIQ API"
    assert data["health"] == "/health"


def test_health_check_connected(monkeypatch) -> None:
    """GET /health should report connected database when ping succeeds."""
    monkeypatch.setattr("app.api.routes.health.mongo_manager.ping", lambda: True)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "RetainIQ API"
    assert data["version"] == "0.1.0"
    assert data["database"] == "connected"
    assert "environment" in data
    assert "timestamp" in data


def test_api_v1_health_check_disconnected(monkeypatch) -> None:
    """GET /api/v1/health should report disconnected database when ping fails."""
    monkeypatch.setattr("app.api.routes.health.mongo_manager.ping", lambda: False)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "disconnected"
