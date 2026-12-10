"""Unit tests for GeminiService using mocked google-genai responses and errors."""

from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from google.genai import errors

from app.core.config import Settings
from app.core.exceptions import (
    AIInvalidResponseError,
    AIRateLimitError,
    AIServiceConfigurationError,
    AIServiceError,
)
from app.schemas.analysis import MessageAnalysisResult
from app.services.gemini_service import GeminiService


def _make_settings(**overrides) -> Settings:
    defaults = {
        "gemini_api_key": "test-api-key",
        "gemini_model": "gemini-3.8-flash",
        "gemini_timeout_ms": 15000,
        "gemini_max_retries": 2,
        "gemini_retry_base_delay": 0.5,
        "gemini_temperature": 0.1,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _sample_result() -> MessageAnalysisResult:
    return MessageAnalysisResult(
        sentiment="negative",
        intent="cancellation_request",
        main_issue="Repeated billing failures and slow support response",
        churn_indicators=["mentions switching to competitor", "frustrated with billing"],
        urgency="high",
        recommended_actions=["Escalate to billing specialist", "Offer proactive account review"],
        summary="Customer is frustrated by recurring billing errors and considering cancellation.",
    )


def test_missing_or_placeholder_api_key_raises_config_error() -> None:
    """Missing or placeholder GEMINI_API_KEY should raise AIServiceConfigurationError."""
    for key in (None, "", "   ", "your_gemini_api_key_here"):
        service = GeminiService(settings=_make_settings(gemini_api_key=key))
        with pytest.raises(AIServiceConfigurationError):
            service.generate_structured("Hello", MessageAnalysisResult)


def test_generate_structured_uses_parsed_response() -> None:
    """generate_structured should return validated Pydantic object from response.parsed."""
    expected = _sample_result()
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=expected,
        text=None,
    )

    service = GeminiService(settings=_make_settings(), client=mock_client)
    result = service.generate_structured(
        "Analyze this message",
        MessageAnalysisResult,
        system_instruction="Be concise.",
    )

    assert result == expected
    call_kwargs = mock_client.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-3.8-flash"
    assert call_kwargs["config"].response_mime_type == "application/json"
    assert call_kwargs["config"].response_schema is MessageAnalysisResult
    assert call_kwargs["config"].http_options.timeout == 15000


def test_generate_structured_falls_back_to_json_text_with_fences() -> None:
    """If response.parsed is None, JSON text (even fenced) should be parsed and validated."""
    expected = _sample_result()
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=None,
        text=f"```json\n{expected.model_dump_json()}\n```",
    )

    service = GeminiService(settings=_make_settings(), client=mock_client)
    result = service.generate_structured("Analyze", MessageAnalysisResult)
    assert result.sentiment == "negative"
    assert result.urgency == "high"


def test_invalid_or_empty_response_raises_invalid_response_error() -> None:
    """Malformed JSON, schema mismatches, or empty output should raise AIInvalidResponseError."""
    mock_client = MagicMock()
    service = GeminiService(settings=_make_settings(), client=mock_client)

    mock_client.models.generate_content.return_value = SimpleNamespace(parsed=None, text="   ")
    with pytest.raises(AIInvalidResponseError):
        service.generate_structured("Analyze", MessageAnalysisResult)

    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=None,
        text='{"sentiment": "unknown_value"}',
    )
    with pytest.raises(AIInvalidResponseError):
        service.generate_structured("Analyze", MessageAnalysisResult)


def test_rate_limit_retries_then_succeeds() -> None:
    """HTTP 429 ClientError should retry with backoff and succeed if later attempt works."""
    expected = _sample_result()
    rate_limit_exc = errors.ClientError(429, {"error": {"message": "Rate limit", "status": "RESOURCE_EXHAUSTED"}})
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        rate_limit_exc,
        SimpleNamespace(parsed=expected, text=None),
    ]
    sleep_calls: list[float] = []

    service = GeminiService(
        settings=_make_settings(gemini_max_retries=2, gemini_retry_base_delay=0.5),
        client=mock_client,
        sleep_fn=sleep_calls.append,
    )
    result = service.generate_structured("Analyze", MessageAnalysisResult)

    assert result == expected
    assert mock_client.models.generate_content.call_count == 2
    assert len(sleep_calls) == 1
    assert sleep_calls[0] >= 0.5


def test_rate_limit_exhausted_raises_ai_rate_limit_error() -> None:
    """Exhausting retries on 429 should raise AIRateLimitError."""
    rate_limit_exc = errors.ClientError(429, {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}})
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = rate_limit_exc
    sleep_calls: list[float] = []

    service = GeminiService(
        settings=_make_settings(gemini_max_retries=2),
        client=mock_client,
        sleep_fn=sleep_calls.append,
    )
    with pytest.raises(AIRateLimitError):
        service.generate_structured("Analyze", MessageAnalysisResult)

    assert mock_client.models.generate_content.call_count == 3
    assert len(sleep_calls) == 2


def test_server_error_retries_and_maps_to_ai_service_error() -> None:
    """5xx ServerError should retry and raise AIServiceError when retries are exhausted."""
    server_exc = errors.ServerError(503, {"error": {"message": "Unavailable", "status": "UNAVAILABLE"}})
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = server_exc
    sleep_calls: list[float] = []

    service = GeminiService(
        settings=_make_settings(gemini_max_retries=1),
        client=mock_client,
        sleep_fn=sleep_calls.append,
    )
    with pytest.raises(AIServiceError):
        service.generate_structured("Analyze", MessageAnalysisResult)

    assert mock_client.models.generate_content.call_count == 2
    assert len(sleep_calls) == 1


def test_non_retryable_client_errors_fail_immediately() -> None:
    """400 and 401 ClientErrors should not retry."""
    mock_client = MagicMock()
    sleep_calls: list[float] = []
    service = GeminiService(
        settings=_make_settings(gemini_max_retries=3),
        client=mock_client,
        sleep_fn=sleep_calls.append,
    )

    mock_client.models.generate_content.side_effect = errors.ClientError(
        400, {"error": {"message": "Bad request", "status": "INVALID_ARGUMENT"}}
    )
    with pytest.raises(AIServiceError):
        service.generate_structured("Analyze", MessageAnalysisResult)
    assert mock_client.models.generate_content.call_count == 1
    assert sleep_calls == []

    mock_client.models.generate_content.reset_mock()
    mock_client.models.generate_content.side_effect = errors.ClientError(
        401, {"error": {"message": "Invalid key", "status": "UNAUTHENTICATED"}}
    )
    with pytest.raises(AIServiceConfigurationError):
        service.generate_structured("Analyze", MessageAnalysisResult)
    assert mock_client.models.generate_content.call_count == 1
