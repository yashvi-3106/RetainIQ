"""API tests for the customer message analysis endpoint with mocked Gemini."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from app.api.routes.analyses import get_gemini_service
from app.core.config import Settings
from app.core.exceptions import (
    AIInvalidResponseError,
    AIRateLimitError,
    AIServiceConfigurationError,
)
from app.main import app
from app.schemas.analysis import MessageAnalysisResult
from app.services.gemini_service import GeminiService


def _override_gemini(service: GeminiService) -> None:
    app.dependency_overrides[get_gemini_service] = lambda: service


def test_analyze_message_returns_structured_json(api_client: TestClient) -> None:
    """POST /api/v1/analyses/message should return validated analysis fields."""
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=MessageAnalysisResult(
            sentiment="negative",
            intent="cancellation_risk",
            main_issue="Invoice overcharge and unresponsive billing team",
            churn_indicators=["threatening to cancel before renewal", "comparing competitors"],
            urgency="critical",
            recommended_actions=[
                "Assign senior retention specialist immediately",
                "Audit and refund duplicate charge",
            ],
            summary="Enterprise customer reports an overcharge and threatens cancellation.",
        ),
        text=None,
    )
    settings = Settings(gemini_api_key="test-key", gemini_model="gemini-3.8-flash")
    _override_gemini(GeminiService(settings=settings, client=mock_client))

    response = api_client.post(
        "/api/v1/analyses/message",
        json={
            "message": "We were billed twice again and nobody replied. We will cancel if this isn't fixed today.",
            "customer_name": "Elena Rostova",
            "channel": "email",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["sentiment"] == "negative"
    assert data["intent"] == "cancellation_risk"
    assert data["urgency"] == "critical"
    assert len(data["churn_indicators"]) == 2
    assert len(data["recommended_actions"]) == 2
    assert data["model"] == "gemini-3.8-flash"
    assert "analyzed_at" in data


def test_analyze_message_rejects_blank_message(api_client: TestClient) -> None:
    """Whitespace-only message should fail Pydantic validation with 422."""
    response = api_client.post("/api/v1/analyses/message", json={"message": "   "})
    assert response.status_code == 422


def test_analyze_message_maps_ai_errors_to_http_status(api_client: TestClient) -> None:
    """AI configuration, rate limit, and invalid response errors should map cleanly."""
    failing_service = MagicMock(spec=GeminiService)
    failing_service.model_name = "gemini-3.8-flash"
    _override_gemini(failing_service)

    failing_service.generate_structured.side_effect = AIServiceConfigurationError()
    resp_cfg = api_client.post("/api/v1/analyses/message", json={"message": "Help please"})
    assert resp_cfg.status_code == 503

    failing_service.generate_structured.side_effect = AIRateLimitError()
    resp_rate = api_client.post("/api/v1/analyses/message", json={"message": "Help please"})
    assert resp_rate.status_code == 429

    failing_service.generate_structured.side_effect = AIInvalidResponseError()
    resp_invalid = api_client.post("/api/v1/analyses/message", json={"message": "Help please"})
    assert resp_invalid.status_code == 502
