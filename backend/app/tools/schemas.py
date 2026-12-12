"""Strict Pydantic argument schemas for RetainIQ AI agent tools."""

from typing import Literal
from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ToolArgsBase(BaseModel):
    """Base model forbidding unexpected arguments from LLM tool calls."""

    model_config = ConfigDict(extra="forbid")


def _validate_oid(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not ObjectId.is_valid(cleaned):
        raise ValueError(f"'{field_name}' must be a valid 24-character MongoDB ObjectId.")
    return cleaned


class GetCustomerDetailsArgs(ToolArgsBase):
    """Arguments for get_customer_details()."""

    customer_id: str = Field(..., description="MongoDB ObjectId string of the customer.")

    @field_validator("customer_id")
    @classmethod
    def check_customer_id(cls, value: str) -> str:
        return _validate_oid(value, "customer_id")


class GetCustomerHistoryArgs(ToolArgsBase):
    """Arguments for get_customer_history()."""

    customer_id: str = Field(..., description="MongoDB ObjectId string of the customer.")
    limit: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of recent conversations, analyses, and tickets to return.",
    )

    @field_validator("customer_id")
    @classmethod
    def check_customer_id(cls, value: str) -> str:
        return _validate_oid(value, "customer_id")


class SearchKnowledgeBaseArgs(ToolArgsBase):
    """Arguments for search_knowledge_base()."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Natural-language search query for company retention policies, SLAs, or playbooks.",
    )
    top_k: int = Field(
        default=4,
        ge=1,
        le=10,
        description="Number of most relevant knowledge excerpts to retrieve.",
    )

    @field_validator("query")
    @classmethod
    def check_non_blank_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query must not be blank.")
        return cleaned


class CalculateChurnRiskArgs(ToolArgsBase):
    """Arguments for calculate_churn_risk()."""

    customer_id: str = Field(..., description="MongoDB ObjectId string of the customer.")
    reanalyze_pending: bool = Field(
        default=True,
        description="Whether to analyze any unanalyzed conversations before recalculating risk.",
    )

    @field_validator("customer_id")
    @classmethod
    def check_customer_id(cls, value: str) -> str:
        return _validate_oid(value, "customer_id")


class CreateSupportTicketArgs(ToolArgsBase):
    """Arguments for create_support_ticket() (queued pending human approval)."""

    customer_id: str = Field(..., description="MongoDB ObjectId string of the customer.")
    title: str = Field(..., min_length=3, max_length=250, description="Short ticket title.")
    description: str = Field(
        ...,
        min_length=5,
        max_length=4000,
        description="Detailed issue summary and recommended follow-up for the support team.",
    )
    priority: Literal["low", "medium", "high", "urgent"] = Field(
        default="medium",
        description="Recommended ticket priority.",
    )
    category: str = Field(
        default="retention",
        min_length=1,
        max_length=100,
        description="Ticket category such as retention, billing, or technical_support.",
    )
    conversation_id: str | None = Field(
        default=None,
        description="Optional MongoDB ObjectId of the related conversation.",
    )
    reason: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Justification explaining why human approval is requested for this ticket.",
    )

    @field_validator("customer_id")
    @classmethod
    def check_customer_id(cls, value: str) -> str:
        return _validate_oid(value, "customer_id")

    @field_validator("conversation_id")
    @classmethod
    def check_conversation_id(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_oid(value, "conversation_id")
