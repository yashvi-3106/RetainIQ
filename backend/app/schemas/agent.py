"""Pydantic schemas for controlled RetainIQ AI agent runs and tool call traces."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

from app.schemas.common import PyObjectId
from app.tools.registry import ToolExecutionStatus


class ToolCallTrace(BaseModel):
    """Audit record of a single tool invocation requested during an agent run."""

    step: int = Field(..., ge=1)
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: ToolExecutionStatus
    result: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = Field(..., ge=0.0)
    executed_at: datetime


class AgentRunRequest(BaseModel):
    """Request payload to run the controlled RetainIQ retention agent."""

    customer_id: PyObjectId
    goal: str = Field(..., min_length=3, max_length=4000)
    conversation_id: PyObjectId | None = None
    max_steps: int | None = Field(default=None, ge=1, le=10)

    @field_validator("goal")
    @classmethod
    def validate_non_blank_goal(cls, value: str) -> str:
        """Reject whitespace-only agent goals."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Agent goal must not be blank.")
        return cleaned


class AgentRunResponse(BaseModel):
    """Stored and returned output of a controlled AI agent workflow."""

    run_id: str
    customer_id: PyObjectId
    conversation_id: PyObjectId | None = None
    goal: str
    status: Literal["completed", "max_steps_reached"]
    final_response: str
    recommendations: list[str] = Field(default_factory=list)
    document_names: list[str] = Field(default_factory=list)
    created_ticket_ids: list[str] = Field(default_factory=list)
    pending_approval_ids: list[str] = Field(default_factory=list)
    tool_trace: list[ToolCallTrace] = Field(default_factory=list)
    steps_executed: int = Field(..., ge=0)
    model: str
    created_at: datetime


class AgentRunListResponse(BaseModel):
    """Stored agent runs for a customer."""

    customer_id: PyObjectId
    items: list[AgentRunResponse]
    total: int


class AgentToolInfo(BaseModel):
    """Metadata describing an allow-listed agent tool."""

    name: str
    description: str
    parameters_schema: dict[str, Any]
