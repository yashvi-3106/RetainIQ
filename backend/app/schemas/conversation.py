"""Pydantic schemas for the `conversations` MongoDB collection."""

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId

ConversationChannel = Literal["email", "chat", "support_ticket", "call_transcript", "other"]
ConversationStatus = Literal["open", "pending", "resolved", "closed"]
MessageSender = Literal["customer", "agent", "system"]


class ConversationMessage(BaseModel):
    """Individual message turn inside a customer conversation."""

    sender: MessageSender
    content: str = Field(..., min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationCreate(BaseModel):
    """Payload to record a new customer conversation."""

    customer_id: PyObjectId
    channel: ConversationChannel = "chat"
    subject: str = Field(..., min_length=1, max_length=300)
    messages: list[ConversationMessage] = Field(..., min_length=1)
    status: ConversationStatus = "open"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationResponse(MongoDocumentSchema):
    """Serialized conversation document returned by the API."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    customer_id: PyObjectId
    channel: ConversationChannel
    subject: str
    messages: list[ConversationMessage]
    status: ConversationStatus
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """Paginated list of conversations."""

    items: list[ConversationResponse]
    total: int
    skip: int
    limit: int
