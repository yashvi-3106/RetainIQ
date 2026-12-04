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


def test_health_check() -> None:
    """GET /health should return ok status and service metadata."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "RetainIQ API"
    assert data["version"] == "0.1.0"
    assert "environment" in data
    assert "timestamp" in data


def test_api_v1_health_check() -> None:
    """GET /api/v1/health should return the same healthy status."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
