"""Employee authentication and role-based authorization for approval workflows."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Literal
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AIServiceConfigurationError,
    ForbiddenActionError,
    UnauthorizedError,
)

EmployeeRole = Literal["viewer", "support_agent", "support_lead", "retention_manager", "admin"]
APPROVER_ROLES: frozenset[str] = frozenset({"support_lead", "retention_manager", "admin"})

_bearer_scheme = HTTPBearer(auto_error=False)
_DEFAULT_DEV_SECRET = "dev-only-retainiq-secret-change-in-production"


class AuthenticatedEmployee(BaseModel):
    """Verified employee identity extracted from a signed Bearer token."""

    employee_id: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    name: str = Field(..., min_length=1, max_length=150)
    role: EmployeeRole


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def _get_signing_secret(settings: Settings) -> bytes:
    secret = (settings.auth_secret_key or "").strip()
    if settings.environment.lower() == "production" and (
        not secret or secret == _DEFAULT_DEV_SECRET or "replace_with" in secret
    ):
        raise AIServiceConfigurationError(
            "AUTH_SECRET_KEY must be configured with a strong secret in production."
        )
    if not secret:
        raise UnauthorizedError("Authentication signing secret is not configured.")
    return secret.encode("utf-8")


def create_employee_token(
    employee: AuthenticatedEmployee,
    *,
    settings: Settings | None = None,
    expires_minutes: int | None = None,
) -> tuple[str, datetime]:
    """Create an HMAC-SHA256 signed token containing the verified employee claims."""
    cfg = settings or get_settings()
    secret = _get_signing_secret(cfg)
    ttl = expires_minutes if expires_minutes is not None else cfg.auth_token_expire_minutes
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=ttl)

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": employee.employee_id,
        "email": str(employee.email),
        "name": employee.name,
        "role": employee.role,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
    token = f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"
    return token, expires_at


def verify_employee_token(
    token: str,
    *,
    settings: Settings | None = None,
) -> AuthenticatedEmployee:
    """Verify signature and expiration of an employee Bearer token."""
    cfg = settings or get_settings()
    secret = _get_signing_secret(cfg)

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise UnauthorizedError("Invalid authentication token format.")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()

    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise UnauthorizedError("Malformed authentication token signature.") from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise UnauthorizedError("Invalid authentication token signature.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise UnauthorizedError("Malformed authentication token payload.") from exc

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or datetime.now(timezone.utc).timestamp() >= exp:
        raise UnauthorizedError("Authentication token has expired.")

    try:
        return AuthenticatedEmployee(
            employee_id=payload["sub"],
            email=payload["email"],
            name=payload["name"],
            role=payload["role"],
        )
    except Exception as exc:
        raise UnauthorizedError("Incomplete employee claims in token.") from exc


def get_current_employee(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedEmployee:
    """FastAPI dependency returning the authenticated employee from Bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid Bearer authentication token.")
    return verify_employee_token(credentials.credentials, settings=settings)


def require_approver_employee(
    employee: AuthenticatedEmployee = Depends(get_current_employee),
) -> AuthenticatedEmployee:
    """Enforce that only authorized employee roles can approve or reject actions."""
    if employee.role not in APPROVER_ROLES:
        raise ForbiddenActionError(
            f"Employee role '{employee.role}' is not authorized to approve or reject actions."
        )
    return employee
