"""Employee authentication endpoints for issuing and verifying Bearer tokens."""

from datetime import datetime
import hmac
from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field

from app.core.auth import (
    AuthenticatedEmployee,
    EmployeeRole,
    create_employee_token,
    get_current_employee,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AIServiceConfigurationError, UnauthorizedError

router = APIRouter(prefix="/auth", tags=["Authentication"])


class EmployeeLoginRequest(BaseModel):
    """Credentials payload to obtain an authenticated employee Bearer token."""

    employee_id: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    name: str = Field(..., min_length=1, max_length=150)
    role: EmployeeRole = "retention_manager"
    passcode: str = Field(..., min_length=1, max_length=200)


class EmployeeTokenResponse(BaseModel):
    """Signed Bearer token and authenticated employee summary."""

    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    employee: AuthenticatedEmployee


@router.post(
    "/login",
    response_model=EmployeeTokenResponse,
    summary="Authenticate an employee and issue a signed Bearer token",
)
def login_employee(
    payload: EmployeeLoginRequest,
    settings: Settings = Depends(get_settings),
) -> EmployeeTokenResponse:
    """Verify configured team passcode and return a signed employee token."""
    configured = (settings.auth_access_passcode or "").strip()
    if configured and "replace_with" not in configured:
        if not hmac.compare_digest(payload.passcode, configured):
            raise UnauthorizedError("Invalid employee access passcode.")
    elif settings.environment.lower() != "development":
        raise AIServiceConfigurationError(
            "AUTH_ACCESS_PASSCODE must be configured outside development."
        )

    employee = AuthenticatedEmployee(
        employee_id=payload.employee_id,
        email=payload.email,
        name=payload.name,
        role=payload.role,
    )
    token, expires_at = create_employee_token(employee, settings=settings)
    return EmployeeTokenResponse(
        access_token=token,
        expires_at=expires_at,
        employee=employee,
    )


@router.get(
    "/me",
    response_model=AuthenticatedEmployee,
    summary="Inspect current authenticated employee",
)
def read_current_employee(
    employee: AuthenticatedEmployee = Depends(get_current_employee),
) -> AuthenticatedEmployee:
    """Return the verified identity of the current Bearer token."""
    return employee
