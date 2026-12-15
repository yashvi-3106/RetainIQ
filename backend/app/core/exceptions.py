"""Custom application exceptions and FastAPI exception handlers."""

import logging
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)


class RetainIQError(Exception):
    """Base exception for RetainIQ domain and infrastructure errors."""

    def __init__(self, message: str, status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class InvalidObjectIdError(RetainIQError):
    """Raised when a provided string is not a valid MongoDB ObjectId."""

    def __init__(self, value: str, field_name: str = "id") -> None:
        super().__init__(
            message=f"Invalid ObjectId for '{field_name}': '{value}'",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class ResourceNotFoundError(RetainIQError):
    """Raised when a requested database entity does not exist."""

    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} with id '{identifier}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class DuplicateResourceError(RetainIQError):
    """Raised when a unique constraint (such as customer email) is violated."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class DatabaseUnavailableError(RetainIQError):
    """Raised when MongoDB cannot be reached or fails unexpectedly."""

    def __init__(self, message: str = "Database service is currently unavailable.") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class AIServiceConfigurationError(RetainIQError):
    """Raised when Gemini AI credentials or configuration are missing or invalid."""

    def __init__(self, message: str = "Gemini AI service is not properly configured.") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class AIRateLimitError(RetainIQError):
    """Raised when Gemini API rate limits are exceeded after retries."""

    def __init__(self, message: str = "AI service rate limit exceeded. Please retry shortly.") -> None:
        super().__init__(message=message, status_code=status.HTTP_429_TOO_MANY_REQUESTS)


class AIInvalidResponseError(RetainIQError):
    """Raised when the Gemini API returns empty, malformed, or invalid structured output."""

    def __init__(self, message: str = "AI service returned an invalid structured response.") -> None:
        super().__init__(message=message, status_code=status.HTTP_502_BAD_GATEWAY)


class AIServiceError(RetainIQError):
    """Raised when the Gemini API fails due to upstream or client errors."""

    def __init__(
        self,
        message: str = "AI service request failed.",
        status_code: int = status.HTTP_502_BAD_GATEWAY,
    ) -> None:
        super().__init__(message=message, status_code=status_code)


class InvalidDocumentError(RetainIQError):
    """Raised when an uploaded knowledge document is invalid, unsupported, or empty."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class VectorStoreError(RetainIQError):
    """Raised when ChromaDB storage or similarity retrieval fails."""

    def __init__(self, message: str = "Knowledge vector store operation failed.") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class UnauthorizedError(RetainIQError):
    """Raised when employee authentication fails or token is missing/invalid."""

    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message=message, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenActionError(RetainIQError):
    """Raised when an authenticated caller lacks permission for an action."""

    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(message=message, status_code=status.HTTP_403_FORBIDDEN)


class ActionExecutionError(RetainIQError):
    """Raised when an approved ticket action fails during execution."""

    def __init__(self, message: str = "Approved action execution failed.") -> None:
        super().__init__(message=message, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized JSON error handlers to the FastAPI application."""

    @app.exception_handler(RetainIQError)
    async def handle_retainiq_error(_request: Request, exc: RetainIQError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )

    @app.exception_handler(PyMongoError)
    async def handle_pymongo_error(_request: Request, exc: PyMongoError) -> JSONResponse:
        logger.exception("Unhandled MongoDB error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database operation failed. Please verify MongoDB connectivity."},
        )
