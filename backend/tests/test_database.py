"""Tests for MongoDB collections, indexes, ObjectId serialization, and schemas."""

from datetime import datetime, timezone
from bson import ObjectId
import pytest
from pydantic import ValidationError
from pymongo.database import Database

from app.db.collections import (
    ALL_COLLECTIONS,
    ANALYSES_COLLECTION,
    APPROVALS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
    TICKETS_COLLECTION,
)
from app.db.mongodb import MongoDBManager
from app.schemas.analysis import AnalysisResponse
from app.schemas.approval import ApprovalResponse
from app.schemas.conversation import ConversationResponse
from app.schemas.customer import CustomerResponse
from app.schemas.ticket import TicketResponse


def test_all_five_collections_exist(mock_db: Database) -> None:
    """Ensure all 5 core RetainIQ collections are provisioned."""
    existing = set(mock_db.list_collection_names())
    assert set(ALL_COLLECTIONS).issubset(existing)


def test_indexes_created_on_all_collections(mock_db: Database) -> None:
    """Verify expected indexes exist on each collection."""
    assert "idx_customers_email_unique" in mock_db[CUSTOMERS_COLLECTION].index_information()
    assert "idx_conversations_customer_created" in mock_db[CONVERSATIONS_COLLECTION].index_information()
    assert "idx_analyses_conversation_unique" in mock_db[ANALYSES_COLLECTION].index_information()
    assert "idx_tickets_customer_created" in mock_db[TICKETS_COLLECTION].index_information()
    assert "idx_approvals_status_created" in mock_db[APPROVALS_COLLECTION].index_information()


def test_objectid_serialization_across_entity_schemas() -> None:
    """All 5 entity response schemas should serialize bson.ObjectId values to strings."""
    now = datetime.now(timezone.utc)
    oid_1 = ObjectId()
    oid_2 = ObjectId()
    oid_3 = ObjectId()

    customer = CustomerResponse.model_validate(
        {
            "_id": oid_1,
            "name": "Ada Lovelace",
            "email": "ada@analytical.io",
            "created_at": now,
            "updated_at": now,
        }
    )
    assert customer.id == str(oid_1)

    conversation = ConversationResponse.model_validate(
        {
            "_id": oid_2,
            "customer_id": oid_1,
            "channel": "chat",
            "subject": "Billing question",
            "messages": [{"sender": "customer", "content": "Need invoice help", "timestamp": now}],
            "status": "open",
            "created_at": now,
            "updated_at": now,
        }
    )
    assert conversation.id == str(oid_2)
    assert conversation.customer_id == str(oid_1)

    analysis = AnalysisResponse.model_validate(
        {
            "_id": oid_3,
            "conversation_id": oid_2,
            "customer_id": oid_1,
            "sentiment": "negative",
            "intent": "cancellation_risk",
            "issues": ["invoice_discrepancy"],
            "churn_risk_score": 0.82,
            "churn_risk_level": "high",
            "risk_factors": ["Repeated billing errors"],
            "recommended_actions": ["Issue billing review"],
            "created_at": now,
        }
    )
    assert analysis.id == str(oid_3)
    assert analysis.conversation_id == str(oid_2)

    ticket = TicketResponse.model_validate(
        {
            "_id": ObjectId(),
            "customer_id": oid_1,
            "conversation_id": oid_2,
            "title": "Resolve duplicate charge",
            "description": "Customer reported duplicate invoice.",
            "created_at": now,
            "updated_at": now,
        }
    )
    assert ticket.customer_id == str(oid_1)

    approval = ApprovalResponse.model_validate(
        {
            "_id": ObjectId(),
            "customer_id": oid_1,
            "conversation_id": oid_2,
            "ticket_id": ObjectId(ticket.id),
            "action_type": "create_ticket",
            "proposed_payload": {"priority": "high"},
            "reason": "High churn risk billing complaint",
            "created_at": now,
            "updated_at": now,
        }
    )
    assert approval.ticket_id == ticket.id


def test_invalid_objectid_rejected_by_schema() -> None:
    """Schemas should reject malformed ObjectId strings."""
    with pytest.raises(ValidationError):
        CustomerResponse.model_validate(
            {
                "_id": "not-a-valid-objectid",
                "name": "Bad Id",
                "email": "bad@example.com",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            }
        )


def test_mongodb_manager_ping_handles_unreachable_server() -> None:
    """MongoDBManager.ping() should return False rather than crashing when unreachable."""
    manager = MongoDBManager()
    from pymongo import MongoClient

    manager._client = MongoClient("mongodb://127.0.0.1:27999", serverSelectionTimeoutMS=100)
    manager._db_name = "retainiq_unreachable"
    assert manager.ping() is False
    manager.close()
