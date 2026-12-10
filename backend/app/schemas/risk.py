"""Pydantic schemas for the explainable rule-based churn risk engine."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

from app.schemas.common import PyObjectId

RiskCategoryLevel = Literal["low", "medium", "high"]
FactorCategory = Literal["churn_indicator", "sentiment", "urgency", "history_trend"]

HEURISTIC_METHODOLOGY_NOTE = (
    "Rule-based heuristic risk index (0-100) computed from configurable signal weights. "
    "This is not a statistically calibrated churn probability."
)


class ContributingFactor(BaseModel):
    """Single explainable rule contribution to a churn risk score."""

    factor_key: str = Field(..., min_length=1, max_length=100)
    category: FactorCategory
    label: str = Field(..., min_length=1, max_length=150)
    matched_signal: str = Field(..., min_length=1, max_length=300)
    weight: int = Field(..., ge=0)
    explanation: str = Field(..., min_length=1, max_length=500)


class ConversationRiskAssessment(BaseModel):
    """Rule-based risk breakdown for a single analyzed conversation."""

    conversation_id: PyObjectId
    score: int = Field(..., ge=0, le=100)
    risk_level: RiskCategoryLevel
    sentiment: Literal["positive", "neutral", "negative"]
    intent: str
    urgency: Literal["low", "medium", "high", "critical"]
    main_issue: str
    contributing_factors: list[ContributingFactor] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    explanation: str
    analyzed_at: datetime


class CustomerRiskSummary(BaseModel):
    """Embedded churn risk summary stored on each customer document."""

    score: int = Field(..., ge=0, le=100)
    risk_level: RiskCategoryLevel
    contributing_factors: list[ContributingFactor] = Field(default_factory=list)
    explanation: str
    methodology_note: str = HEURISTIC_METHODOLOGY_NOTE
    is_calibrated_probability: bool = False
    analyzed_conversations_count: int = Field(default=0, ge=0)
    last_conversation_id: PyObjectId | None = None
    updated_at: datetime


class CustomerRiskAssessmentResponse(BaseModel):
    """Detailed customer churn risk assessment returned by the API."""

    customer_id: PyObjectId
    customer_name: str
    customer_email: str
    company: str | None = None
    score: int = Field(..., ge=0, le=100)
    risk_level: RiskCategoryLevel
    contributing_factors: list[ContributingFactor] = Field(default_factory=list)
    explanation: str
    methodology_note: str = HEURISTIC_METHODOLOGY_NOTE
    is_calibrated_probability: bool = False
    analyzed_conversations_count: int = Field(default=0, ge=0)
    recent_conversations: list[ConversationRiskAssessment] = Field(default_factory=list)
    updated_at: datetime | None = None


class RiskAssessmentListResponse(BaseModel):
    """Paginated list of customer churn risk summaries."""

    items: list[CustomerRiskAssessmentResponse]
    total: int
    skip: int
    limit: int
