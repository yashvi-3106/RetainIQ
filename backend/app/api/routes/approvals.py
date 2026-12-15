"""Human-in-the-loop approval queue, approve, and reject API endpoints."""

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_approval_service
from app.core.auth import (
    AuthenticatedEmployee,
    get_current_employee,
    require_approver_employee,
)
from app.schemas.approval import (
    ApprovalActionType,
    ApprovalCreate,
    ApprovalDecisionRequest,
    ApprovalListResponse,
    ApprovalResponse,
    ApprovalStatus,
)
from app.services.approval_service import ApprovalService

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.post(
    "",
    response_model=ApprovalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Propose an action for human approval",
)
def propose_approval(
    payload: ApprovalCreate,
    employee: AuthenticatedEmployee = Depends(get_current_employee),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalResponse:
    """Save a proposed action as a pending approval awaiting authorized review."""
    return service.propose_action(
        payload,
        proposed_by=employee.employee_id,
        actor_type="employee",
        actor_name=employee.name,
    )


@router.get(
    "",
    response_model=ApprovalListResponse,
    summary="List human approval requests",
)
def list_approvals(
    approval_status: ApprovalStatus | None = Query(default=None, alias="status"),
    customer_id: str | None = Query(default=None),
    action_type: ApprovalActionType | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalListResponse:
    """List approval requests with optional status, customer, and action filters."""
    return service.list_approvals(
        status=approval_status,
        customer_id=customer_id,
        action_type=action_type,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{approval_id}",
    response_model=ApprovalResponse,
    summary="Get approval request and audit trail",
)
def get_approval(
    approval_id: str,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalResponse:
    """Retrieve a single approval record and its immutable audit trail."""
    return service.get_approval(approval_id)


@router.post(
    "/{approval_id}/approve",
    response_model=ApprovalResponse,
    summary="Approve a pending action (authenticated approver required)",
)
def approve_action(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    employee: AuthenticatedEmployee = Depends(require_approver_employee),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalResponse:
    """Record authenticated employee approval, execute permitted ticket action, and log audit trail."""
    notes = payload.review_notes if payload else None
    return service.approve_action(approval_id, employee=employee, review_notes=notes)


@router.post(
    "/{approval_id}/reject",
    response_model=ApprovalResponse,
    summary="Reject a pending action (authenticated approver required)",
)
def reject_action(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    employee: AuthenticatedEmployee = Depends(require_approver_employee),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalResponse:
    """Record authenticated employee rejection, mark draft ticket rejected, and log audit trail."""
    notes = payload.review_notes if payload else None
    return service.reject_action(approval_id, employee=employee, review_notes=notes)
