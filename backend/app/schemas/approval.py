"""Pydantic schemas for the `approvals` MongoDB collection."""

from datetime import datetime
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId

ApprovalActionType = Literal[
    "create_ticket",
    "send_response",
    "offer_retention_credit",
    "escalate",
]
ApprovalStatus = Literal["pending", "approved", "rejected"]


class ApprovalBase(BaseModel):
    """Shared fields for human-in-the-loop action approvals."""

    customer_id: PyObjectId
    conversation_id: PyObjectId | None = None
    ticket_id: PyObjectId | None = None
    action_type: ApprovalActionType
    proposed_payload: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(..., min_length=1)


class ApprovalCreate(ApprovalBase):
    """Payload to request human approval for a sensitive action."""


class ApprovalDecision(BaseModel):
    """Payload for approving or rejecting a pending approval request."""

    status: Literal["approved", "rejected"]
    reviewed_by: str = Field(..., min_length=1, max_length=150)
    review_notes: str | None = Field(default=None, max_length=500)


class ApprovalResponse(ApprovalBase, MongoDocumentSchema):
    """Serialized approval document from MongoDB."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    status: ApprovalStatus = "pending"
    reviewed_by: str | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
