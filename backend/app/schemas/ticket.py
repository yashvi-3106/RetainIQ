"""Pydantic schemas for the `tickets` MongoDB collection."""

from datetime import datetime
from typing import Literal
from pydantic import AliasChoices, BaseModel, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId

TicketPriority = Literal["low", "medium", "high", "urgent"]
TicketStatus = Literal["pending_approval", "open", "in_progress", "resolved", "closed", "rejected"]


class EmployeeActorSummary(BaseModel):
    """Authenticated employee identity recorded on approvals and tickets."""

    employee_id: str
    email: str
    name: str
    role: str


class AuditTrailEntry(BaseModel):
    """Immutable audit event recorded across ticket and approval lifecycles."""

    event: str = Field(..., min_length=1, max_length=100)
    actor_type: Literal["ai_agent", "employee", "system"]
    actor_id: str
    actor_name: str
    actor_role: str | None = None
    details: str = Field(..., min_length=1, max_length=1000)
    timestamp: datetime


class TicketBase(BaseModel):
    """Shared fields for support and retention tickets."""

    customer_id: PyObjectId
    conversation_id: PyObjectId | None = None
    title: str = Field(..., min_length=1, max_length=250)
    description: str = Field(..., min_length=1)
    priority: TicketPriority = "medium"
    status: TicketStatus = "pending_approval"
    category: str = Field(default="retention", min_length=1, max_length=100)
    assigned_to: str | None = Field(default=None, max_length=150)


class TicketCreate(TicketBase):
    """Payload to create a ticket."""


class TicketFromRecommendationRequest(BaseModel):
    """Payload to propose a support ticket from an AI recommendation."""

    customer_id: PyObjectId
    conversation_id: PyObjectId | None = None
    run_id: str | None = Field(default=None, max_length=100)
    title: str = Field(..., min_length=3, max_length=250)
    description: str = Field(..., min_length=5, max_length=4000)
    priority: TicketPriority = "medium"
    category: str = Field(default="retention", min_length=1, max_length=100)
    assigned_to: str | None = Field(default=None, max_length=150)
    reason: str = Field(..., min_length=3, max_length=500)


class TicketUpdate(BaseModel):
    """Payload to update an already-approved ticket."""

    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = Field(default=None, min_length=1)
    priority: TicketPriority | None = None
    status: Literal["open", "in_progress", "resolved", "closed"] | None = None
    category: str | None = Field(default=None, min_length=1, max_length=100)
    assigned_to: str | None = Field(default=None, max_length=150)


class TicketResponse(TicketBase, MongoDocumentSchema):
    """Serialized ticket document from MongoDB."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    approval_id: PyObjectId | None = None
    source: str = "manual"
    run_id: str | None = None
    approved_by: EmployeeActorSummary | None = None
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    audit_trail: list[AuditTrailEntry] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TicketListResponse(BaseModel):
    """Paginated list of support tickets."""

    items: list[TicketResponse]
    total: int
    skip: int
    limit: int


class TicketProposalResponse(BaseModel):
    """Combined ticket and pending approval created from an AI recommendation."""

    ticket: TicketResponse
    approval_id: PyObjectId
    approval_status: Literal["pending"] = "pending"
    message: str
