"""Controlled AI agent execution and trace retrieval endpoints."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_agent_service, get_tool_registry
from app.schemas.agent import (
    AgentRunListResponse,
    AgentRunRequest,
    AgentRunResponse,
    AgentToolInfo,
)
from app.services.agent_service import RetainIQAgentService
from app.tools.registry import RetainIQToolRegistry

router = APIRouter(prefix="/agent", tags=["AI Agent"])


@router.get(
    "/tools",
    response_model=list[AgentToolInfo],
    summary="List allow-listed AI agent tools",
)
def list_agent_tools(
    registry: RetainIQToolRegistry = Depends(get_tool_registry),
) -> list[AgentToolInfo]:
    """Return schemas and descriptions of backend-controlled tools available to the agent."""
    return [AgentToolInfo.model_validate(item) for item in registry.list_tool_metadata()]


@router.post(
    "/run",
    response_model=AgentRunResponse,
    summary="Run the controlled RetainIQ AI agent",
)
def run_retention_agent(
    payload: AgentRunRequest,
    agent_service: RetainIQAgentService = Depends(get_agent_service),
) -> AgentRunResponse:
    """Execute a bounded Gemini tool-calling workflow and store trace & recommendations."""
    return agent_service.run(payload)


@router.get(
    "/customers/{customer_id}/runs",
    response_model=AgentRunListResponse,
    summary="List stored AI agent runs for a customer",
)
def list_customer_agent_runs(
    customer_id: str,
    agent_service: RetainIQAgentService = Depends(get_agent_service),
) -> AgentRunListResponse:
    """Retrieve stored AI agent results, recommendations, and tool traces for a customer."""
    return agent_service.list_customer_runs(customer_id)
