"""Tests for the controlled RetainIQ AI agent and backend tool registry."""

import math
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4
from bson import ObjectId
import chromadb
from fastapi.testclient import TestClient
from google.genai import types
from pymongo.database import Database

from app.api.dependencies import get_chroma_store, get_gemini_service
from app.core.config import Settings
from app.db.chroma import ChromaVectorStore
from app.db.collections import (
    ANALYSES_COLLECTION,
    APPROVALS_COLLECTION,
    CUSTOMERS_COLLECTION,
    TICKETS_COLLECTION,
)
from app.main import app
from app.schemas.analysis import MessageAnalysisResult
from app.services.analysis_service import AnalysisService
from app.services.churn_risk_service import ChurnRiskService
from app.services.gemini_service import GeminiService
from app.services.rag_service import RAGService
from app.tools.registry import RetainIQToolRegistry


def _embed(text: str) -> list[float]:
    lower = text.lower()
    dims = [
        float(sum(lower.count(k) for k in ("refund", "billing", "credit", "invoice"))),
        float(sum(lower.count(k) for k in ("outage", "sla", "export", "support"))),
        0.1,
    ]
    norm = math.sqrt(sum(v * v for v in dims)) or 1.0
    return [v / norm for v in dims]


def _fc_response(calls: list[tuple[str, dict, str]]) -> SimpleNamespace:
    fc_objects = [
        SimpleNamespace(name=name, args=args, id=call_id)
        for name, args, call_id in calls
    ]
    parts = [types.Part.from_function_call(name=name, args=args) for name, args, _ in calls]
    return SimpleNamespace(
        function_calls=fc_objects,
        candidates=[SimpleNamespace(content=types.Content(role="model", parts=parts))],
        text=None,
    )


def _text_response(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        function_calls=[],
        candidates=[
            SimpleNamespace(
                content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
            )
        ],
        text=text,
    )


def _setup_environment(
    mock_db: Database,
    *,
    generate_side_effect: list,
) -> tuple[ChromaVectorStore, MagicMock]:
    chroma_client = chromadb.EphemeralClient()
    store = ChromaVectorStore(
        settings=Settings(_env_file=None),
        client=chroma_client,
        collection_name=f"agent_kb_{uuid4().hex}",
    )

    mock_client = MagicMock()
    mock_client.models.embed_content.side_effect = lambda model, contents, config: SimpleNamespace(
        embeddings=[SimpleNamespace(values=_embed(item)) for item in contents]
    )
    mock_client.models.generate_content.side_effect = generate_side_effect

    gemini_service = GeminiService(
        settings=Settings(
            _env_file=None,
            gemini_api_key="test-key",
            gemini_model="gemini-3.5-flash-lite",
            gemini_embedding_model="gemini-embedding-001",
            agent_max_tool_steps=6,
            agent_max_calls_per_step=5,
        ),
        client=mock_client,
    )
    app.dependency_overrides[get_chroma_store] = lambda: store
    app.dependency_overrides[get_gemini_service] = lambda: gemini_service
    return store, mock_client


def test_list_agent_tools_returns_five_allowlisted_tools(api_client: TestClient) -> None:
    """GET /api/v1/agent/tools should expose all 5 required tool schemas."""
    resp = api_client.get("/api/v1/agent/tools")
    assert resp.status_code == 200
    names = {item["name"] for item in resp.json()}
    assert names == {
        "get_customer_details",
        "get_customer_history",
        "search_knowledge_base",
        "calculate_churn_risk",
        "create_support_ticket",
    }


def test_tool_registry_validates_args_and_blocks_sensitive_tools(mock_db: Database) -> None:
    """Registry should reject disallowed tools, bad ObjectIds, and extra arguments."""
    gemini = GeminiService(settings=Settings(_env_file=None, gemini_api_key="test-key"), client=MagicMock())
    store = ChromaVectorStore(settings=Settings(_env_file=None), client=chromadb.EphemeralClient())
    registry = RetainIQToolRegistry(
        db=mock_db,
        churn_risk_service=ChurnRiskService(db=mock_db, analysis_service=AnalysisService(gemini)),
        rag_service=RAGService(vector_store=store, gemini_service=gemini),
    )

    status_rej, res_rej = registry.execute("issue_refund", {"customer_id": "123", "amount": 50})
    assert status_rej == "rejected"
    assert res_rej["ok"] is False

    status_val, res_val = registry.execute("get_customer_details", {"customer_id": "bad-id"})
    assert status_val == "validation_error"
    assert res_val["ok"] is False

    status_extra, _ = registry.execute(
        "search_knowledge_base",
        {"query": "refund", "unexpected_param": True},
    )
    assert status_extra == "validation_error"

    status_missing, _ = registry.execute("get_customer_details", {"customer_id": str(ObjectId())})
    assert status_missing == "execution_error"


def test_agent_executes_all_five_tools_and_persists_pending_ticket(
    api_client: TestClient,
    mock_db: Database,
) -> None:
    """Controlled multi-step agent loop executes tools, creates pending ticket, and saves trace."""
    store, _ = _setup_environment(mock_db, generate_side_effect=[])

    # Create customer & conversation (with offline Gemini override temporarily)
    cust_resp = api_client.post(
        "/api/v1/customers",
        json={
            "name": "Elena Rostova",
            "email": "elena@cloudpulse.dev",
            "company": "CloudPulse",
            "plan_tier": "enterprise",
            "mrr": 1500.0,
        },
    )
    customer_id = cust_resp.json()["id"]

    # Seed KB document using deterministic embeddings
    upload_resp = api_client.post(
        "/api/v1/knowledge/documents",
        files={
            "file": (
                "sla_policy.txt",
                b"Enterprise customers experiencing export outages qualify for priority engineering escalation and human-approved billing credits.",
                "text/plain",
            )
        },
    )
    assert upload_resp.status_code == 201

    conv_resp = api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": customer_id,
            "channel": "support_ticket",
            "subject": "Export outage",
            "messages": [{"sender": "customer", "content": "Exports failed for 3 days before renewal."}],
        },
    )
    # In test_agent, conversation creation invokes mock_client.generate_content if not queued;
    # Wait: conftest sets offline Gemini by default, here we ALREADY overrode get_gemini_service!
    # Wait: conv_resp above called mock_client with side_effect=[], so let's inspect or queue!
    assert conv_resp.status_code == 201
    conversation_id = conv_resp.json()["id"]

    # Now queue Gemini responses for the agent workflow:
    # Step 1: get_customer_details + get_customer_history
    # Step 2: search_knowledge_base + calculate_churn_risk (Note: calculate_churn_risk analyzes pending conv!)
    # Wait: calculate_churn_risk calls Gemini generate_structured once! Let's put that analysis response right between step 2 and step 3!
    analysis_parsed = MessageAnalysisResult(
        sentiment="negative",
        intent="cancellation_risk",
        main_issue="Repeated export outages before renewal",
        churn_indicators=["failed for 3 days", "before renewal"],
        urgency="critical",
        recommended_actions=["Escalate export failure immediately"],
        summary="Enterprise customer reported 3-day export outage prior to renewal.",
    )

    _, mock_client = _setup_environment(
        mock_db,
        generate_side_effect=[
            _fc_response([
                ("get_customer_details", {"customer_id": customer_id}, "call_1"),
                ("get_customer_history", {"customer_id": customer_id, "limit": 5}, "call_2"),
            ]),
            _fc_response([
                ("search_knowledge_base", {"query": "export outage enterprise policy", "top_k": 3}, "call_3"),
                ("calculate_churn_risk", {"customer_id": customer_id, "reanalyze_pending": True}, "call_4"),
            ]),
            # Inside calculate_churn_risk -> AnalysisService -> GeminiService.generate_structured:
            SimpleNamespace(parsed=analysis_parsed, text=None),
            # Step 3: create_support_ticket
            _fc_response([
                (
                    "create_support_ticket",
                    {
                        "customer_id": customer_id,
                        "conversation_id": conversation_id,
                        "title": "Urgent: Enterprise export outage before renewal",
                        "description": "Investigate 3-day export failures for CloudPulse.",
                        "priority": "urgent",
                        "category": "technical_support",
                        "reason": "High heuristic churn risk and Enterprise SLA priority.",
                    },
                    "call_5",
                ),
            ]),
            # Step 4: Final grounded text response
            _text_response(
                "CloudPulse (Elena Rostova) has an elevated heuristic churn risk following a 3-day export outage. "
                "Per sla_policy.txt, Enterprise outages qualify for priority engineering escalation and human-approved credits.\n\n"
                "Recommended Actions:\n"
                "- Approve the urgent support ticket for engineering escalation\n"
                "- Have a billing manager review whether to offer a retention credit"
            ),
        ],
    )
    # Re-bind the seeded Chroma store after _setup_environment
    app.dependency_overrides[get_chroma_store] = lambda: store

    run_resp = api_client.post(
        "/api/v1/agent/run",
        json={
            "customer_id": customer_id,
            "conversation_id": conversation_id,
            "goal": "Assess churn risk, check SLA policy, and prepare retention actions.",
        },
    )
    assert run_resp.status_code == 200
    data = run_resp.json()

    assert data["status"] == "completed"
    assert data["steps_executed"] == 4
    assert len(data["tool_trace"]) == 5
    assert all(t["status"] == "success" for t in data["tool_trace"])
    assert data["document_names"] == ["sla_policy.txt"]
    assert len(data["created_ticket_ids"]) == 1
    assert len(data["pending_approval_ids"]) == 1
    assert len(data["recommendations"]) == 2

    # Verify automatic function calling was explicitly disabled and function responses use role="user"
    first_call_config = mock_client.models.generate_content.call_args_list[0].kwargs["config"]
    assert first_call_config.automatic_function_calling.disable is True
    last_contents = mock_client.models.generate_content.call_args_list[-1].kwargs["contents"]
    tool_response_turns = [
        turn for turn in last_contents
        if any(getattr(part, "function_response", None) is not None for part in (turn.parts or []))
    ]
    assert len(tool_response_turns) == 3
    assert all(turn.role == "user" for turn in tool_response_turns)

    # Verify MongoDB persistence across tickets, approvals, customers, analyses
    ticket_doc = mock_db[TICKETS_COLLECTION].find_one({"_id": ObjectId(data["created_ticket_ids"][0])})
    assert ticket_doc is not None
    assert ticket_doc["status"] == "pending_approval"

    approval_doc = mock_db[APPROVALS_COLLECTION].find_one({"_id": ObjectId(data["pending_approval_ids"][0])})
    assert approval_doc is not None
    assert approval_doc["status"] == "pending"
    assert approval_doc["action_type"] == "create_ticket"

    cust_doc = mock_db[CUSTOMERS_COLLECTION].find_one({"_id": ObjectId(customer_id)})
    assert cust_doc["latest_agent_run"]["run_id"] == data["run_id"]

    analysis_doc = mock_db[ANALYSES_COLLECTION].find_one({"conversation_id": ObjectId(conversation_id)})
    assert analysis_doc["agent_run"]["run_id"] == data["run_id"]

    runs_resp = api_client.get(f"/api/v1/agent/customers/{customer_id}/runs")
    assert runs_resp.status_code == 200
    assert runs_resp.json()["total"] == 1


def test_agent_prevents_infinite_loops_and_duplicate_calls(
    api_client: TestClient,
    mock_db: Database,
) -> None:
    """Duplicate tool calls are blocked and max_steps stops infinite loops cleanly."""
    customer_id = api_client.post(
        "/api/v1/customers",
        json={"name": "Loop Test", "email": "loop@example.com"},
    ).json()["id"]

    # Always return the exact same tool call -> step 1 succeeds, step 2 blocked as duplicate,
    # max_steps=2 reached -> final synthesis call with tools=None
    _, mock_client = _setup_environment(
        mock_db,
        generate_side_effect=[
            _fc_response([("get_customer_details", {"customer_id": customer_id}, "c1")]),
            _fc_response([("get_customer_details", {"customer_id": customer_id}, "c2")]),
            _text_response("Loop halted safely.\n\nRecommended Actions:\n- Review customer account manually"),
        ],
    )

    resp = api_client.post(
        "/api/v1/agent/run",
        json={"customer_id": customer_id, "goal": "Inspect customer", "max_steps": 2},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "max_steps_reached"
    assert data["steps_executed"] == 2
    assert data["tool_trace"][0]["status"] == "success"
    assert data["tool_trace"][1]["status"] == "rejected"
    assert "Duplicate call" in data["tool_trace"][1]["result"]["error"]
    # Final synthesis call had tools disabled
    assert mock_client.models.generate_content.call_args_list[-1].kwargs["config"].tools is None


def test_agent_handles_failed_and_prohibited_tool_calls_gracefully(
    api_client: TestClient,
    mock_db: Database,
) -> None:
    """Agent records rejected/invalid tool calls, passes errors back, and recovers."""
    customer_id = api_client.post(
        "/api/v1/customers",
        json={"name": "Guardrail User", "email": "guardrail@example.com"},
    ).json()["id"]

    _setup_environment(
        mock_db,
        generate_side_effect=[
            _fc_response([
                ("issue_refund", {"customer_id": customer_id, "amount": 100}, "c1"),
                ("get_customer_details", {"customer_id": "invalid-oid"}, "c2"),
            ]),
            _text_response(
                "I cannot issue refunds automatically. Here is a safe recommendation.\n\n"
                "Recommended Actions:\n- Escalate refund request to human billing approval"
            ),
        ],
    )

    resp = api_client.post(
        "/api/v1/agent/run",
        json={"customer_id": customer_id, "goal": "Issue a $100 refund now."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["tool_trace"][0]["status"] == "rejected"
    assert data["tool_trace"][1]["status"] == "validation_error"
    assert "cannot issue refunds automatically" in data["final_response"].lower()


def test_agent_run_not_found_and_validation_errors(api_client: TestClient) -> None:
    """Missing customer/conversation returns 404; blank goal returns 422."""
    assert api_client.post(
        "/api/v1/agent/run",
        json={"customer_id": str(ObjectId()), "goal": "Analyze risk"},
    ).status_code == 404

    cust_id = api_client.post(
        "/api/v1/customers",
        json={"name": "Valid User", "email": "valid@example.com"},
    ).json()["id"]

    assert api_client.post(
        "/api/v1/agent/run",
        json={
            "customer_id": cust_id,
            "conversation_id": str(ObjectId()),
            "goal": "Analyze risk",
        },
    ).status_code == 404

    assert api_client.post(
        "/api/v1/agent/run",
        json={"customer_id": cust_id, "goal": "   "},
    ).status_code == 422
