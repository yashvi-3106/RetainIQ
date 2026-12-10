"""Pydantic schemas for the `analyses` collection and message analysis."""

from datetime import datetime
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, Field, field_validator

from app.schemas.common import MongoDocumentSchema, PyObjectId

SentimentLabel = Literal["positive", "neutral", "negative", "mixed"]
MessageSentiment = Literal["positive", "neutral", "negative"]
ChurnRiskLevel = Literal["low", "medium", "high", "critical"]
UrgencyLevel = Literal["low", "medium", "high", "critical"]


class AnalysisBase(BaseModel):
    """Shared fields for conversation AI/heuristic retention analyses."""

    conversation_id: PyObjectId
    customer_id: PyObjectId
    sentiment: SentimentLabel
    intent: str = Field(..., min_length=1, max_length=150)
    issues: list[str] = Field(default_factory=list)
    churn_risk_score: float = Field(..., ge=0.0, le=100.0)
    churn_risk_level: ChurnRiskLevel
    risk_factors: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    suggested_response: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)


class AnalysisCreate(AnalysisBase):
    """Payload for storing a conversation analysis record."""


class AnalysisResponse(AnalysisBase, MongoDocumentSchema):
    """Serialized analysis document from MongoDB."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    created_at: datetime


class MessageAnalysisRequest(BaseModel):
    """Request payload for analyzing a single customer message."""

    message: str = Field(..., min_length=1, max_length=10000)
    customer_name: str | None = Field(default=None, max_length=150)
    channel: str | None = Field(default=None, max_length=50)
    context: str | None = Field(default=None, max_length=2000)

    @field_validator("message")
    @classmethod
    def validate_non_blank_message(cls, value: str) -> str:
        """Ensure the customer message is not purely whitespace."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be blank.")
        return cleaned


class MessageAnalysisResult(BaseModel):
    """Structured analysis extracted by Gemini from a customer message."""

    sentiment: MessageSentiment = Field(
        ...,
        description="Overall sentiment of the customer message: positive, neutral, or negative.",
    )
    intent: str = Field(
        ...,
        min_length=1,
        max_length=150,
        description=(
            "Primary customer intent, e.g. cancellation_request, billing_dispute, "
            "technical_support, feature_inquiry, renewal_negotiation, positive_feedback."
        ),
    )
    main_issue: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="Concise summary of the primary issue or concern raised in the message.",
    )
    churn_indicators: list[str] = Field(
        default_factory=list,
        description="Specific signals or phrases indicating churn risk; empty list if none.",
    )
    urgency: UrgencyLevel = Field(
        ...,
        description="Urgency level based on business impact, frustration, or cancellation threat.",
    )
    recommended_actions: list[str] = Field(
        ...,
        min_length=1,
        description="Concrete, actionable next steps for customer support or retention.",
    )
    summary: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Objective 1-2 sentence summary of the customer message.",
    )


class MessageAnalysisResponse(MessageAnalysisResult):
    """API response containing the validated analysis plus execution metadata."""

    model: str
    analyzed_at: datetime
