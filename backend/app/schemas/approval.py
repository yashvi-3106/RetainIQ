"""Pydantic schemas for the `approvals` MongoDB collection."""

from datetime import datetime
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId
from app.schemas.ticket import AuditTrailEntry, EmployeeActorSummary

ApprovalActionType = Literal[
    "create_ticket",
    "update_ticket",
    "escalate",
    "send_response",
    "offer_retention_credit",
]
ApprovalStatus = Literal["pending", "approved", "rejected"]
ExecutionStatus = Literal["not_executed", "executed", "failed", "skipped_rejected"]


class ApprovalBase(BaseModel):
    """Shared fields for human-in-the-loop action approvals."""

    customer_id: PyObjectId
    conversation_id: PyObjectId | None = None
    ticket_id: PyObjectId | None = None
    action_type: ApprovalActionType
    proposed_payload: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(..., min_length=1)


class ApprovalCreate(ApprovalBase):
    """Payload to propose an action requiring human approval."""


class ApprovalDecisionRequest(BaseModel):
    """Payload supplied by an authenticated employee when approving or rejecting."""

    review_notes: str | None = Field(default=None, max_length=500)


class ApprovalDecision(BaseModel):
    """Legacy/internal decision payload."""

    status: Literal["approved", "rejected"]
    reviewed_by: str = Field(..., min_length=1, max_length=150)
    review_notes: str | None = Field(default=None, max_length=500)


class ApprovalResponse(ApprovalBase, MongoDocumentSchema):
    """Serialized approval document from MongoDB."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    status: ApprovalStatus = "pending"
    execution_status: ExecutionStatus = "not_executed"
    execution_result: dict[str, Any] | None = None
    execution_error: str | None = None
    proposed_by: str = "ai_agent"
    reviewed_by: EmployeeActorSummary | str | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    executed_at: datetime | None = None
    audit_trail: list[AuditTrailEntry] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ApprovalListResponse(BaseModel):
    """Paginated list of human approval requests."""

    items: list[ApprovalResponse]
    total: int
    skip: int
    limit: int
