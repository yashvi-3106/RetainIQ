"""Agent tool schemas and backend-controlled registry for RetainIQ."""

from app.tools.registry import RetainIQToolRegistry, ToolDefinition, ToolExecutionStatus
from app.tools.schemas import (
    CalculateChurnRiskArgs,
    CreateSupportTicketArgs,
    GetCustomerDetailsArgs,
    GetCustomerHistoryArgs,
    SearchKnowledgeBaseArgs,
)

__all__ = [
    "CalculateChurnRiskArgs",
    "CreateSupportTicketArgs",
    "GetCustomerDetailsArgs",
    "GetCustomerHistoryArgs",
    "RetainIQToolRegistry",
    "SearchKnowledgeBaseArgs",
    "ToolDefinition",
    "ToolExecutionStatus",
]
