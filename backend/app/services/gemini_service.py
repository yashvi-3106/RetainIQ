"""Reusable Google Gemini client wrapper using the official google-genai SDK."""

from collections.abc import Callable
import logging
import random
import re
import time
from typing import Any, TypeVar
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AIInvalidResponseError,
    AIRateLimitError,
    AIServiceConfigurationError,
    AIServiceError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_PLACEHOLDER_KEYS = {"", "your_gemini_api_key_here", "changeme"}
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class GeminiService:
    """Wrapper around `google.genai.Client` with retries, validation, and error mapping."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: genai.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._sleep = sleep_fn

    @property
    def model_name(self) -> str:
        """Return the configured Gemini model identifier."""
        return self.settings.gemini_model

    @property
    def embedding_model_name(self) -> str:
        """Return the configured Gemini embedding model identifier."""
        return self.settings.gemini_embedding_model

    def _get_client(self) -> genai.Client:
        """Lazily initialize and return the Google GenAI client."""
        if self._client is not None:
            return self._client

        api_key = (self.settings.gemini_api_key or "").strip()
        if api_key.lower() in _PLACEHOLDER_KEYS:
            raise AIServiceConfigurationError(
                "GEMINI_API_KEY is not configured. Set a valid key in your environment."
            )

        self._client = genai.Client(api_key=api_key)
        return self._client

    def _build_config(
        self,
        *,
        response_schema: type[BaseModel] | None = None,
        system_instruction: str | None = None,
        temperature: float | None = None,
    ) -> types.GenerateContentConfig:
        """Build a model-agnostic GenerateContentConfig."""
        config_kwargs: dict[str, Any] = {
            "temperature": (
                self.settings.gemini_temperature if temperature is None else temperature
            ),
            "http_options": types.HttpOptions(timeout=self.settings.gemini_timeout_ms),
        }
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if response_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = response_schema

        return types.GenerateContentConfig(**config_kwargs)

    @staticmethod
    def _is_retryable_error(exc: Exception) -> bool:
        """Identify transient errors safe to retry with backoff."""
        if isinstance(exc, errors.ClientError):
            return exc.code == 429
        if isinstance(exc, errors.ServerError):
            return True
        return isinstance(exc, (TimeoutError, ConnectionError))

    def _call_with_retry(self, operation: str, fn: Callable[[], Any]) -> Any:
        """Execute a Gemini SDK call with exponential backoff on rate limits and 5xx errors."""
        max_attempts = max(1, self.settings.gemini_max_retries + 1)
        last_error: Exception | None = None

        for attempt in range(max_attempts):
            try:
                return fn()
            except Exception as exc:
                last_error = exc
                if not self._is_retryable_error(exc):
                    self._raise_mapped_error(operation, exc)

                if attempt >= max_attempts - 1:
                    break

                delay = self.settings.gemini_retry_base_delay * (2**attempt)
                jitter = random.uniform(0.0, 0.25)
                sleep_seconds = delay + jitter
                logger.warning(
                    "Transient Gemini error during %s (attempt %d/%d, type=%s). Retrying in %.2fs",
                    operation,
                    attempt + 1,
                    max_attempts,
                    exc.__class__.__name__,
                    sleep_seconds,
                )
                self._sleep(sleep_seconds)

        assert last_error is not None
        self._raise_mapped_error(operation, last_error)

    @staticmethod
    def _raise_mapped_error(operation: str, exc: Exception) -> None:
        """Map SDK or network exceptions into clean RetainIQ domain exceptions."""
        if isinstance(exc, errors.ClientError):
            if exc.code == 429:
                logger.error("Gemini rate limit exhausted during %s", operation)
                raise AIRateLimitError() from exc
            if exc.code in (401, 403):
                logger.error("Gemini authentication/authorization error during %s (code=%s)", operation, exc.code)
                raise AIServiceConfigurationError(
                    "Gemini API key was rejected or lacks permission."
                ) from exc
            logger.error("Gemini client error during %s (code=%s)", operation, exc.code)
            raise AIServiceError(
                f"Gemini API rejected the request (status {exc.code})."
            ) from exc

        if isinstance(exc, errors.ServerError):
            logger.error("Gemini server error during %s (code=%s)", operation, exc.code)
            raise AIServiceError(
                f"Gemini API encountered a temporary server error (status {exc.code})."
            ) from exc

        if isinstance(exc, errors.APIError):
            logger.error("Gemini API error during %s (code=%s)", operation, exc.code)
            raise AIServiceError("Gemini API request failed unexpectedly.") from exc

        if isinstance(exc, (TimeoutError, ConnectionError)):
            logger.error("Network timeout/connection error during %s", operation)
            raise AIServiceError("Timed out while communicating with Gemini API.") from exc

        logger.exception("Unexpected error during %s", operation)
        raise AIServiceError("Unexpected AI service failure.") from exc

    @staticmethod
    def _parse_structured_response(response: Any, response_schema: type[T]) -> T:
        """Extract and validate a Pydantic model from a Gemini response."""
        parsed = getattr(response, "parsed", None)
        if parsed is not None:
            try:
                if isinstance(parsed, response_schema):
                    return parsed
                return response_schema.model_validate(parsed)
            except ValidationError as exc:
                raise AIInvalidResponseError(
                    "Gemini parsed output failed schema validation."
                ) from exc

        raw_text = getattr(response, "text", None)
        if not raw_text or not str(raw_text).strip():
            raise AIInvalidResponseError("Gemini returned an empty response.")

        cleaned = _CODE_FENCE_RE.sub("", str(raw_text).strip()).strip()
        try:
            return response_schema.model_validate_json(cleaned)
        except (ValidationError, ValueError) as exc:
            logger.warning("Failed to parse Gemini JSON output into %s", response_schema.__name__)
            raise AIInvalidResponseError(
                f"Gemini returned invalid JSON for {response_schema.__name__}."
            ) from exc

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float | None = None,
        model: str | None = None,
    ) -> T:
        """Generate a structured response validated against a Pydantic model."""
        client = self._get_client()
        target_model = model or self.model_name
        config = self._build_config(
            response_schema=response_schema,
            system_instruction=system_instruction,
            temperature=temperature,
        )

        logger.info("Calling Gemini structured generation with model='%s'", target_model)
        response = self._call_with_retry(
            "generate_structured",
            lambda: client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            ),
        )
        return self._parse_structured_response(response, response_schema)

    def generate_text(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
        temperature: float | None = None,
        model: str | None = None,
    ) -> str:
        """Generate a plain-text response using Gemini."""
        client = self._get_client()
        target_model = model or self.model_name
        config = self._build_config(
            system_instruction=system_instruction,
            temperature=temperature,
        )

        logger.info("Calling Gemini text generation with model='%s'", target_model)
        response = self._call_with_retry(
            "generate_text",
            lambda: client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            ),
        )
        text = getattr(response, "text", None)
        if not text or not str(text).strip():
            raise AIInvalidResponseError("Gemini returned an empty text response.")
        return str(text).strip()

    def generate_content_step(
        self,
        contents: Any,
        *,
        tools: list[types.Tool] | None = None,
        system_instruction: str | None = None,
        temperature: float | None = None,
        model: str | None = None,
        disable_automatic_function_calling: bool = True,
    ) -> Any:
        """Execute a single model turn supporting manual function/tool calling."""
        client = self._get_client()
        target_model = model or self.model_name
        config_kwargs: dict[str, Any] = {
            "temperature": (
                self.settings.gemini_temperature if temperature is None else temperature
            ),
            "http_options": types.HttpOptions(timeout=self.settings.gemini_timeout_ms),
        }
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if tools:
            config_kwargs["tools"] = tools
            if disable_automatic_function_calling:
                config_kwargs["automatic_function_calling"] = (
                    types.AutomaticFunctionCallingConfig(disable=True)
                )

        config = types.GenerateContentConfig(**config_kwargs)
        logger.info(
            "Calling Gemini agent step with model='%s' (tools=%d)",
            target_model,
            len(tools) if tools else 0,
        )
        return self._call_with_retry(
            "generate_content_step",
            lambda: client.models.generate_content(
                model=target_model,
                contents=contents,
                config=config,
            ),
        )

    def embed_texts(
        self,
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
        model: str | None = None,
        batch_size: int = 50,
    ) -> list[list[float]]:
        """Generate vector embeddings for a list of texts using the Gemini embedding API."""
        if not texts:
            return []

        client = self._get_client()
        target_model = model or self.embedding_model_name
        config = types.EmbedContentConfig(
            task_type=task_type,
            http_options=types.HttpOptions(timeout=self.settings.gemini_timeout_ms),
        )

        vectors: list[list[float]] = []
        step = max(1, batch_size)
        for start in range(0, len(texts), step):
            batch = texts[start : start + step]
            logger.info(
                "Generating embeddings for %d text(s) using model='%s' task_type='%s'",
                len(batch),
                target_model,
                task_type,
            )
            response = self._call_with_retry(
                "embed_texts",
                lambda b=batch: client.models.embed_content(
                    model=target_model,
                    contents=b,
                    config=config,
                ),
            )
            embeddings = getattr(response, "embeddings", None) or []
            if len(embeddings) != len(batch):
                raise AIInvalidResponseError(
                    f"Expected {len(batch)} embedding(s) from Gemini, got {len(embeddings)}."
                )
            for item in embeddings:
                values = list(getattr(item, "values", None) or [])
                if not values:
                    raise AIInvalidResponseError("Gemini returned an empty embedding vector.")
                vectors.append(values)

        return vectors
