"""Pydantic schemas for the `analyses` MongoDB collection."""

from datetime import datetime
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId

SentimentLabel = Literal["positive", "neutral", "negative", "mixed"]
ChurnRiskLevel = Literal["low", "medium", "high", "critical"]


class AnalysisBase(BaseModel):
    """Shared fields for conversation AI/heuristic retention analyses."""

    conversation_id: PyObjectId
    customer_id: PyObjectId
    sentiment: SentimentLabel
    intent: str = Field(..., min_length=1, max_length=150)
    issues: list[str] = Field(default_factory=list)
    churn_risk_score: float = Field(..., ge=0.0, le=1.0)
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
