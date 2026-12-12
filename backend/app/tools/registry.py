"""Backend-controlled tool registry and safe executors for Gemini function calling."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from typing import Any, Literal
from bson import ObjectId
from google.genai import types
from pydantic import BaseModel, ValidationError
from pymongo import DESCENDING
from pymongo.database import Database

from app.core.exceptions import ResourceNotFoundError, RetainIQError
from app.db.collections import (
    ANALYSES_COLLECTION,
    APPROVALS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
    TICKETS_COLLECTION,
)
from app.schemas.conversation import ConversationResponse
from app.schemas.customer import CustomerResponse
from app.schemas.knowledge import KnowledgeSearchRequest
from app.services.churn_risk_service import ChurnRiskService
from app.services.rag_service import RAGService
from app.tools.schemas import (
    CalculateChurnRiskArgs,
    CreateSupportTicketArgs,
    GetCustomerDetailsArgs,
    GetCustomerHistoryArgs,
    SearchKnowledgeBaseArgs,
)

logger = logging.getLogger(__name__)

ToolExecutionStatus = Literal["success", "validation_error", "execution_error", "rejected"]


@dataclass(frozen=True)
class ToolDefinition:
    """Registered backend tool metadata, schema, and executor function."""

    name: str
    description: str
    args_schema: type[BaseModel]
    handler: Callable[[Any], dict[str, Any]]


class RetainIQToolRegistry:
    """Allow-listed backend tool executor exposed to the Gemini AI agent."""

    def __init__(
        self,
        *,
        db: Database,
        churn_risk_service: ChurnRiskService,
        rag_service: RAGService,
    ) -> None:
        self.db = db
        self.churn_risk_service = churn_risk_service
        self.rag_service = rag_service
        self._tools: dict[str, ToolDefinition] = self._build_registry()

    def _build_registry(self) -> dict[str, ToolDefinition]:
        definitions = [
            ToolDefinition(
                name="get_customer_details",
                description=(
                    "Retrieve a customer's profile from MongoDB including name, email, "
                    "company, plan tier, account status, MRR, tags, and current churn risk."
                ),
                args_schema=GetCustomerDetailsArgs,
                handler=self._get_customer_details,
            ),
            ToolDefinition(
                name="get_customer_history",
                description=(
                    "Retrieve a customer's recent conversations, prior AI analyses, "
                    "and existing support tickets from MongoDB."
                ),
                args_schema=GetCustomerHistoryArgs,
                handler=self._get_customer_history,
            ),
            ToolDefinition(
                name="search_knowledge_base",
                description=(
                    "Search uploaded company playbooks, policies, and SLA documents in "
                    "ChromaDB using semantic similarity to ground responses in verified policy."
                ),
                args_schema=SearchKnowledgeBaseArgs,
                handler=self._search_knowledge_base,
            ),
            ToolDefinition(
                name="calculate_churn_risk",
                description=(
                    "Calculate or recalculate a customer's explainable rule-based churn "
                    "risk score (0-100) and contributing factors from their conversations."
                ),
                args_schema=CalculateChurnRiskArgs,
                handler=self._calculate_churn_risk,
            ),
            ToolDefinition(
                name="create_support_ticket",
                description=(
                    "Draft a support ticket in pending_approval status and queue a human "
                    "approval request. Never executes refunds, credits, or cancellations."
                ),
                args_schema=CreateSupportTicketArgs,
                handler=self._create_support_ticket,
            ),
        ]
        return {tool.name: tool for tool in definitions}

    def get_gemini_tools(self) -> list[types.Tool]:
        """Build google-genai FunctionDeclaration list from registered tools."""
        declarations = [
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description,
                parameters_json_schema=tool.args_schema.model_json_schema(),
            )
            for tool in self._tools.values()
        ]
        return [types.Tool(function_declarations=declarations)]

    def list_tool_metadata(self) -> list[dict[str, Any]]:
        """Return public metadata and JSON schemas for all allowed tools."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters_schema": tool.args_schema.model_json_schema(),
            }
            for tool in self._tools.values()
        ]

    def execute(self, tool_name: str, raw_args: Any) -> tuple[ToolExecutionStatus, dict[str, Any]]:
        """Validate arguments and execute only allow-listed backend tool functions."""
        tool = self._tools.get(tool_name)
        if tool is None:
            logger.warning("Rejected unpermitted or unknown tool call '%s'", tool_name)
            return (
                "rejected",
                {
                    "ok": False,
                    "error": (
                        f"Tool '{tool_name}' is not permitted. Only approved read/ticket-draft "
                        "tools are allowed; sensitive actions such as refunds or cancellations "
                        "cannot be executed automatically."
                    ),
                },
            )

        if raw_args is None:
            raw_args = {}
        if not isinstance(raw_args, dict):
            return (
                "validation_error",
                {"ok": False, "error": "Tool arguments must be a JSON object."},
            )

        try:
            validated_args = tool.args_schema.model_validate(raw_args)
        except ValidationError as exc:
            logger.warning("Tool '%s' argument validation failed: %s", tool_name, exc)
            return (
                "validation_error",
                {"ok": False, "error": f"Invalid arguments for '{tool_name}': {exc.errors()}"},
            )

        try:
            data = tool.handler(validated_args)
            return ("success", {"ok": True, "data": data})
        except RetainIQError as exc:
            logger.warning("Tool '%s' raised RetainIQError: %s", tool_name, exc.message)
            return ("execution_error", {"ok": False, "error": exc.message})
        except Exception as exc:
            logger.exception("Tool '%s' failed unexpectedly", tool_name)
            return ("execution_error", {"ok": False, "error": f"Tool execution failed: {exc}"})

    # --- Backend-controlled tool implementations ---

    def _get_customer_details(self, args: GetCustomerDetailsArgs) -> dict[str, Any]:
        oid = ObjectId(args.customer_id)
        doc = self.db[CUSTOMERS_COLLECTION].find_one({"_id": oid})
        if doc is None:
            raise ResourceNotFoundError("Customer", args.customer_id)
        return CustomerResponse.model_validate(doc).model_dump(mode="json")

    def _get_customer_history(self, args: GetCustomerHistoryArgs) -> dict[str, Any]:
        cust_oid = ObjectId(args.customer_id)
        if self.db[CUSTOMERS_COLLECTION].find_one({"_id": cust_oid}, {"_id": 1}) is None:
            raise ResourceNotFoundError("Customer", args.customer_id)

        conv_docs = list(
            self.db[CONVERSATIONS_COLLECTION]
            .find({"customer_id": cust_oid})
            .sort("created_at", DESCENDING)
            .limit(args.limit)
        )
        conversations = [
            ConversationResponse.model_validate(doc).model_dump(mode="json")
            for doc in conv_docs
        ]

        analysis_docs = list(
            self.db[ANALYSES_COLLECTION]
            .find({"customer_id": cust_oid})
            .sort("created_at", DESCENDING)
            .limit(args.limit)
        )
        analyses = [
            {
                "conversation_id": str(doc["conversation_id"]),
                "sentiment": doc.get("sentiment"),
                "intent": doc.get("intent"),
                "urgency": doc.get("urgency"),
                "main_issue": doc.get("main_issue"),
                "churn_risk_score": doc.get("churn_risk_score"),
                "churn_risk_level": doc.get("churn_risk_level"),
                "recommended_actions": doc.get("recommended_actions", []),
            }
            for doc in analysis_docs
        ]

        ticket_docs = list(
            self.db[TICKETS_COLLECTION]
            .find({"customer_id": cust_oid})
            .sort("created_at", DESCENDING)
            .limit(args.limit)
        )
        tickets = [
            {
                "ticket_id": str(doc["_id"]),
                "title": doc.get("title"),
                "priority": doc.get("priority"),
                "status": doc.get("status"),
                "category": doc.get("category"),
            }
            for doc in ticket_docs
        ]

        return {
            "customer_id": args.customer_id,
            "conversation_count": len(conversations),
            "conversations": conversations,
            "analyses": analyses,
            "tickets": tickets,
        }

    def _search_knowledge_base(self, args: SearchKnowledgeBaseArgs) -> dict[str, Any]:
        search_result = self.rag_service.search(
            KnowledgeSearchRequest(query=args.query, top_k=args.top_k)
        )
        return search_result.model_dump(mode="json")

    def _calculate_churn_risk(self, args: CalculateChurnRiskArgs) -> dict[str, Any]:
        if args.reanalyze_pending:
            assessment = self.churn_risk_service.recalculate_with_pending_conversations(
                args.customer_id
            )
        else:
            assessment = self.churn_risk_service.get_customer_risk(args.customer_id)
        return assessment.model_dump(mode="json")

    def _create_support_ticket(self, args: CreateSupportTicketArgs) -> dict[str, Any]:
        cust_oid = ObjectId(args.customer_id)
        if self.db[CUSTOMERS_COLLECTION].find_one({"_id": cust_oid}, {"_id": 1}) is None:
            raise ResourceNotFoundError("Customer", args.customer_id)

        conv_oid: ObjectId | None = None
        if args.conversation_id:
            conv_oid = ObjectId(args.conversation_id)
            if self.db[CONVERSATIONS_COLLECTION].find_one({"_id": conv_oid}, {"_id": 1}) is None:
                raise ResourceNotFoundError("Conversation", args.conversation_id)

        now = datetime.now(timezone.utc)
        ticket_doc = {
            "customer_id": cust_oid,
            "conversation_id": conv_oid,
            "title": args.title,
            "description": args.description,
            "priority": args.priority,
            "status": "pending_approval",
            "category": args.category,
            "assigned_to": None,
            "created_at": now,
            "updated_at": now,
        }
        ticket_result = self.db[TICKETS_COLLECTION].insert_one(ticket_doc)
        ticket_oid = ticket_result.inserted_id

        approval_doc = {
            "customer_id": cust_oid,
            "conversation_id": conv_oid,
            "ticket_id": ticket_oid,
            "action_type": "create_ticket",
            "proposed_payload": {
                "title": args.title,
                "description": args.description,
                "priority": args.priority,
                "category": args.category,
            },
            "reason": args.reason,
            "status": "pending",
            "reviewed_by": None,
            "review_notes": None,
            "reviewed_at": None,
            "created_at": now,
            "updated_at": now,
        }
        approval_result = self.db[APPROVALS_COLLECTION].insert_one(approval_doc)

        logger.info(
            "Queued pending_approval ticket_id=%s and approval_id=%s for customer_id=%s",
            ticket_oid,
            approval_result.inserted_id,
            args.customer_id,
        )
        return {
            "ticket_id": str(ticket_oid),
            "approval_id": str(approval_result.inserted_id),
            "status": "pending_approval",
            "requires_human_approval": True,
            "message": (
                "Support ticket created in 'pending_approval' state and queued for human review. "
                "Sensitive actions such as refunds or cancellations require human approval."
            ),
        }
