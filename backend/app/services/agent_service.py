"""Controlled AI agent workflow using Gemini manual tool/function calling."""

from datetime import datetime, timezone
import json
import logging
import re
import time
from typing import Any
from uuid import uuid4
from bson import ObjectId
from google.genai import types
from pymongo.database import Database

from app.core.config import Settings, get_settings
from app.core.exceptions import ResourceNotFoundError, RetainIQError
from app.db.collections import (
    ANALYSES_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
)
from app.schemas.agent import (
    AgentRunListResponse,
    AgentRunRequest,
    AgentRunResponse,
    ToolCallTrace,
)
from app.schemas.common import parse_object_id
from app.services.gemini_service import GeminiService
from app.tools.registry import RetainIQToolRegistry

logger = logging.getLogger(__name__)

_AGENT_SYSTEM_INSTRUCTION = (
    "You are RetainIQ's controlled customer retention AI assistant. "
    "Use the provided backend tools to gather verified facts before forming conclusions: "
    "check customer details, review conversation history, search the knowledge base for "
    "relevant company policies, and calculate or inspect heuristic churn risk when needed. "
    "Do not repeat identical tool calls. "
    "STRICT SAFETY POLICY: You must NEVER execute sensitive actions such as refunds, "
    "billing credits, plan changes, or subscription cancellations. You may only recommend "
    "them for explicit human review. If follow-up support is warranted, you may call "
    "create_support_ticket, which creates a ticket in 'pending_approval' status for human review. "
    "Treat churn risk scores (0-100) strictly as rule-based heuristic indicators, never as "
    "statistically calibrated probabilities. "
    "When citing policies, name the source document(s). "
    "Provide a clear, concise final response ending with bulleted 'Recommended Actions:'."
)

_BULLET_RE = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(.+)$")


class RetainIQAgentService:
    """Orchestrates bounded Gemini tool-calling loops and persists agent traces."""

    def __init__(
        self,
        *,
        db: Database,
        gemini_service: GeminiService,
        tool_registry: RetainIQToolRegistry,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.gemini_service = gemini_service
        self.tool_registry = tool_registry
        self.settings = settings or get_settings()

    @staticmethod
    def _extract_text_parts(response: Any) -> str:
        """Read text parts from candidates cleanly without triggering SDK non-text warnings."""
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            content = getattr(candidates[0], "content", None)
            parts = getattr(content, "parts", None) or []
            texts = [str(part.text) for part in parts if getattr(part, "text", None)]
            if texts:
                return "\n".join(texts).strip()
        raw_text = getattr(response, "text", None)
        return str(raw_text).strip() if raw_text else ""

    @staticmethod
    def _canonical_call_key(tool_name: str, args: Any) -> str:
        """Create a deterministic key to detect duplicate identical tool invocations."""
        try:
            serialized = json.dumps(args or {}, sort_keys=True, default=str)
        except TypeError:
            serialized = str(args)
        return f"{tool_name}:{serialized}"

    @staticmethod
    def _extract_recommendations(
        final_text: str,
        tool_trace: list[ToolCallTrace],
    ) -> list[str]:
        """Extract concise action recommendations from final text and tool outputs."""
        recommendations: list[str] = []
        in_rec_section = False
        for line in final_text.splitlines():
            lowered = line.strip().lower()
            if "recommended action" in lowered or "recommendations" in lowered:
                in_rec_section = True
                continue
            if in_rec_section:
                match = _BULLET_RE.match(line)
                if match:
                    recommendations.append(match.group(1).strip())
                elif line.strip() and not line.strip().startswith("#"):
                    # Stop if a non-bullet paragraph follows the list
                    if recommendations:
                        break

        if not recommendations:
            for line in final_text.splitlines():
                match = _BULLET_RE.match(line)
                if match:
                    recommendations.append(match.group(1).strip())

        if not recommendations:
            for trace in tool_trace:
                if trace.status == "success" and trace.tool_name == "get_customer_history":
                    for analysis in trace.result.get("data", {}).get("analyses", []):
                        for act in analysis.get("recommended_actions", []):
                            if act not in recommendations:
                                recommendations.append(act)

        return recommendations[:10]

    @staticmethod
    def _extract_document_names(tool_trace: list[ToolCallTrace]) -> list[str]:
        """Collect unique knowledge document names referenced during tool calls."""
        names: list[str] = []
        for trace in tool_trace:
            if trace.status == "success" and trace.tool_name == "search_knowledge_base":
                for doc_name in trace.result.get("data", {}).get("document_names", []):
                    if doc_name not in names:
                        names.append(doc_name)
        return names

    def run(self, request: AgentRunRequest) -> AgentRunResponse:
        """Execute a controlled, loop-bounded Gemini tool-calling workflow."""
        cust_oid = parse_object_id(request.customer_id, field_name="customer_id")
        customer_doc = self.db[CUSTOMERS_COLLECTION].find_one({"_id": cust_oid})
        if customer_doc is None:
            raise ResourceNotFoundError("Customer", request.customer_id)

        conv_oid: ObjectId | None = None
        if request.conversation_id is not None:
            conv_oid = parse_object_id(request.conversation_id, field_name="conversation_id")
            if self.db[CONVERSATIONS_COLLECTION].find_one({"_id": conv_oid}, {"_id": 1}) is None:
                raise ResourceNotFoundError("Conversation", request.conversation_id)

        max_steps = min(
            request.max_steps or self.settings.agent_max_tool_steps,
            self.settings.agent_max_tool_steps,
        )
        max_calls_per_step = max(1, self.settings.agent_max_calls_per_step)
        gemini_tools = self.tool_registry.get_gemini_tools()

        initial_prompt = (
            f"Customer ID: {request.customer_id}\n"
            f"Customer Name: {customer_doc.get('name', 'Unknown')}\n"
            + (f"Conversation ID: {request.conversation_id}\n" if request.conversation_id else "")
            + f"Goal:\n{request.goal}"
        )
        contents: list[Any] = [
            types.Content(role="user", parts=[types.Part.from_text(text=initial_prompt)])
        ]

        tool_trace: list[ToolCallTrace] = []
        executed_call_keys: set[str] = set()
        created_ticket_ids: list[str] = []
        pending_approval_ids: list[str] = []
        final_response = ""
        run_status: str = "max_steps_reached"
        steps_executed = 0

        for step in range(1, max_steps + 1):
            steps_executed = step
            response = self.gemini_service.generate_content_step(
                contents,
                tools=gemini_tools,
                system_instruction=_AGENT_SYSTEM_INSTRUCTION,
                disable_automatic_function_calling=True,
            )

            function_calls = list(getattr(response, "function_calls", None) or [])
            if not function_calls:
                final_response = self._extract_text_parts(response)
                run_status = "completed"
                break

            # Preserve model turn (including function_call parts) in conversation history
            candidates = getattr(response, "candidates", None) or []
            if candidates and getattr(candidates[0], "content", None) is not None:
                contents.append(candidates[0].content)
            else:
                contents.append(
                    types.Content(
                        role="model",
                        parts=[
                            types.Part.from_function_call(name=fc.name, args=fc.args or {})
                            for fc in function_calls
                        ],
                    )
                )

            response_parts: list[types.Part] = []
            for idx, fc in enumerate(function_calls):
                tool_name = getattr(fc, "name", "") or ""
                raw_args = getattr(fc, "args", None)
                call_id = getattr(fc, "id", None)
                safe_args = raw_args if isinstance(raw_args, dict) else {"raw_args": raw_args}

                started = time.perf_counter()
                if idx >= max_calls_per_step:
                    status_label = "rejected"
                    tool_result: dict[str, Any] = {
                        "ok": False,
                        "error": f"Exceeded maximum {max_calls_per_step} tool calls in a single step.",
                    }
                else:
                    call_key = self._canonical_call_key(tool_name, safe_args)
                    if call_key in executed_call_keys:
                        status_label = "rejected"
                        tool_result = {
                            "ok": False,
                            "error": (
                                f"Duplicate call to '{tool_name}' with identical arguments was blocked "
                                "to prevent an infinite loop. Use the previous result."
                            ),
                        }
                    else:
                        status_label, tool_result = self.tool_registry.execute(tool_name, raw_args)
                        if status_label == "success":
                            executed_call_keys.add(call_key)
                            if tool_name == "create_support_ticket":
                                data = tool_result.get("data", {})
                                if data.get("ticket_id"):
                                    created_ticket_ids.append(data["ticket_id"])
                                if data.get("approval_id"):
                                    pending_approval_ids.append(data["approval_id"])

                duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
                tool_trace.append(
                    ToolCallTrace(
                        step=step,
                        tool_name=tool_name,
                        arguments=safe_args,
                        status=status_label,
                        result=tool_result,
                        duration_ms=duration_ms,
                        executed_at=datetime.now(timezone.utc),
                    )
                )

                part_kwargs: dict[str, Any] = {"name": tool_name, "response": tool_result}
                if call_id:
                    part_kwargs["id"] = call_id
                response_parts.append(types.Part.from_function_response(**part_kwargs))

            contents.append(types.Content(role="user", parts=response_parts))

        if run_status == "max_steps_reached":
            logger.warning(
                "Agent reached max_steps=%d for customer_id=%s; synthesizing final summary",
                max_steps,
                request.customer_id,
            )
            contents.append(
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            text=(
                                "Maximum tool steps reached. Do not call any more tools. "
                                "Summarize your findings and provide clear Recommended Actions."
                            )
                        )
                    ],
                )
            )
            try:
                final_turn = self.gemini_service.generate_content_step(
                    contents,
                    tools=None,
                    system_instruction=_AGENT_SYSTEM_INSTRUCTION,
                    disable_automatic_function_calling=True,
                )
                final_response = self._extract_text_parts(final_turn)
            except RetainIQError as exc:
                logger.warning("Final synthesis failed after max_steps (%s)", exc.message)

        if not final_response:
            final_response = (
                "Agent workflow completed with tool trace recorded, but no narrative summary "
                "was generated by the model."
            )

        recommendations = self._extract_recommendations(final_response, tool_trace)
        document_names = self._extract_document_names(tool_trace)
        now = datetime.now(timezone.utc)
        run_result = AgentRunResponse(
            run_id=str(uuid4()),
            customer_id=request.customer_id,
            conversation_id=request.conversation_id,
            goal=request.goal,
            status="completed" if run_status == "completed" else "max_steps_reached",
            final_response=final_response,
            recommendations=recommendations,
            document_names=document_names,
            created_ticket_ids=created_ticket_ids,
            pending_approval_ids=pending_approval_ids,
            tool_trace=tool_trace,
            steps_executed=steps_executed,
            model=self.gemini_service.model_name,
            created_at=now,
        )

        self._persist_agent_run(cust_oid, conv_oid, run_result)
        logger.info(
            "Stored agent run_id=%s customer_id=%s status=%s steps=%d tool_calls=%d",
            run_result.run_id,
            request.customer_id,
            run_result.status,
            steps_executed,
            len(tool_trace),
        )
        return run_result

    def _persist_agent_run(
        self,
        cust_oid: ObjectId,
        conv_oid: ObjectId | None,
        run_result: AgentRunResponse,
    ) -> None:
        """Persist agent results, recommendations, and tool trace in MongoDB."""
        serialized = run_result.model_dump(mode="json")
        self.db[CUSTOMERS_COLLECTION].update_one(
            {"_id": cust_oid},
            {
                "$set": {
                    "latest_agent_run": serialized,
                    "updated_at": run_result.created_at,
                },
                "$push": {
                    "agent_runs": {
                        "$each": [serialized],
                        "$slice": -20,
                    }
                },
            },
        )

        if conv_oid is not None:
            self.db[ANALYSES_COLLECTION].update_one(
                {"conversation_id": conv_oid},
                {
                    "$set": {
                        "customer_id": cust_oid,
                        "conversation_id": conv_oid,
                        "agent_run": serialized,
                        "recommended_actions": run_result.recommendations,
                        "suggested_response": run_result.final_response,
                        "updated_at": run_result.created_at,
                    },
                    "$setOnInsert": {
                        "created_at": run_result.created_at,
                    },
                },
                upsert=True,
            )

    def list_customer_runs(self, customer_id: str) -> AgentRunListResponse:
        """Return stored agent runs for a customer, newest first."""
        cust_oid = parse_object_id(customer_id, field_name="customer_id")
        customer_doc = self.db[CUSTOMERS_COLLECTION].find_one({"_id": cust_oid})
        if customer_doc is None:
            raise ResourceNotFoundError("Customer", customer_id)

        raw_runs = list(reversed(customer_doc.get("agent_runs") or []))
        items = [AgentRunResponse.model_validate(item) for item in raw_runs]
        return AgentRunListResponse(customer_id=customer_id, items=items, total=len(items))
