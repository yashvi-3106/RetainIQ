"""Support ticket proposal, listing, retrieval, and guarded update endpoints."""

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_approval_service, get_ticket_service
from app.core.auth import AuthenticatedEmployee, get_current_employee
from app.schemas.ticket import (
    TicketFromRecommendationRequest,
    TicketListResponse,
    TicketPriority,
    TicketProposalResponse,
    TicketResponse,
    TicketStatus,
    TicketUpdate,
)
from app.services.approval_service import ApprovalService
from app.services.ticket_service import TicketService

router = APIRouter(prefix="/tickets", tags=["Support Tickets"])


@router.post(
    "/from-recommendation",
    response_model=TicketProposalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a pending-approval support ticket from an AI recommendation",
)
def create_ticket_from_recommendation(
    payload: TicketFromRecommendationRequest,
    approval_service: ApprovalService = Depends(get_approval_service),
) -> TicketProposalResponse:
    """Create a ticket in pending_approval state and queue a pending approval request."""
    return approval_service.propose_ticket(
        customer_id=payload.customer_id,
        conversation_id=payload.conversation_id,
        run_id=payload.run_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        category=payload.category,
        assigned_to=payload.assigned_to,
        reason=payload.reason,
        source="ai_recommendation",
        actor_type="ai_agent",
        actor_id="ai-recommendation",
        actor_name="RetainIQ AI Recommendation",
    )


@router.get(
    "",
    response_model=TicketListResponse,
    summary="List support tickets",
)
def list_tickets(
    customer_id: str | None = Query(default=None),
    ticket_status: TicketStatus | None = Query(default=None, alias="status"),
    priority: TicketPriority | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    ticket_service: TicketService = Depends(get_ticket_service),
) -> TicketListResponse:
    """List support tickets with optional customer, status, and priority filters."""
    return ticket_service.list_tickets(
        customer_id=customer_id,
        status=ticket_status,
        priority=priority,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{ticket_id}",
    response_model=TicketResponse,
    summary="Get support ticket by ID",
)
def get_ticket(
    ticket_id: str,
    ticket_service: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Retrieve a single ticket and its full audit trail."""
    return ticket_service.get_ticket(ticket_id)


@router.patch(
    "/{ticket_id}",
    response_model=TicketResponse,
    summary="Update an approved support ticket",
)
def update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    employee: AuthenticatedEmployee = Depends(get_current_employee),
    ticket_service: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Update an active ticket (blocks direct modification of pending_approval/rejected tickets)."""
    return ticket_service.update_ticket(ticket_id, payload, employee=employee)
