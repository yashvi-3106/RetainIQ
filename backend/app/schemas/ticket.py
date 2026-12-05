"""Pydantic schemas for the `tickets` MongoDB collection."""

from datetime import datetime
from typing import Literal
from pydantic import AliasChoices, BaseModel, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId

TicketPriority = Literal["low", "medium", "high", "urgent"]
TicketStatus = Literal["pending_approval", "open", "in_progress", "resolved", "closed", "rejected"]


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


class TicketUpdate(BaseModel):
    """Payload to update ticket status, priority, or assignment."""

    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = Field(default=None, min_length=1)
    priority: TicketPriority | None = None
    status: TicketStatus | None = None
    category: str | None = Field(default=None, min_length=1, max_length=100)
    assigned_to: str | None = Field(default=None, max_length=150)


class TicketResponse(TicketBase, MongoDocumentSchema):
    """Serialized ticket document from MongoDB."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    created_at: datetime
    updated_at: datetime
