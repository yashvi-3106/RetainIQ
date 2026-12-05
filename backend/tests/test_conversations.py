"""Tests for Conversation creation and retrieval endpoints."""

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.database import Database

from app.db.collections import CONVERSATIONS_COLLECTION


def _create_sample_customer(api_client: TestClient) -> str:
    resp = api_client.post(
        "/api/v1/customers",
        json={
            "name": "Elena Rostova",
            "email": "elena@cloudpulse.dev",
            "company": "CloudPulse",
            "plan_tier": "enterprise",
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_create_and_retrieve_conversation(api_client: TestClient, mock_db: Database) -> None:
    """POST /api/v1/conversations should store ObjectId customer_id and return serialized strings."""
    customer_id = _create_sample_customer(api_client)

    payload = {
        "customer_id": customer_id,
        "channel": "support_ticket",
        "subject": "Repeated export failures before renewal",
        "messages": [
            {
                "sender": "customer",
                "content": "Exports have failed 3 times this week. We are considering switching.",
            },
            {
                "sender": "agent",
                "content": "Thank you for reporting this. We are investigating immediately.",
            },
        ],
        "status": "open",
    }

    create_resp = api_client.post("/api/v1/conversations", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()

    assert ObjectId.is_valid(created["id"])
    assert created["customer_id"] == customer_id
    assert len(created["messages"]) == 2

    # Verify stored MongoDB document uses real bson.ObjectId for _id and customer_id
    raw_doc = mock_db[CONVERSATIONS_COLLECTION].find_one({"_id": ObjectId(created["id"])})
    assert raw_doc is not None
    assert isinstance(raw_doc["_id"], ObjectId)
    assert isinstance(raw_doc["customer_id"], ObjectId)

    get_resp = api_client.get(f"/api/v1/conversations/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["subject"] == payload["subject"]


def test_list_conversations_and_customer_conversations(api_client: TestClient) -> None:
    """GET /conversations and /customers/{id}/conversations should filter accurately."""
    customer_id = _create_sample_customer(api_client)

    api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": customer_id,
            "channel": "chat",
            "subject": "Pricing inquiry",
            "messages": [{"sender": "customer", "content": "Can we review annual pricing?"}],
            "status": "pending",
        },
    )

    list_resp = api_client.get("/api/v1/conversations", params={"customer_id": customer_id})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    nested_resp = api_client.get(f"/api/v1/customers/{customer_id}/conversations")
    assert nested_resp.status_code == 200
    assert nested_resp.json()["total"] == 1


def test_conversation_validation_and_error_cases(api_client: TestClient) -> None:
    """Verify 404 for unknown customer/conversation, 400 for bad id, 422 for bad payload."""
    missing_customer_id = str(ObjectId())
    resp_missing_customer = api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": missing_customer_id,
            "subject": "Orphan conversation",
            "messages": [{"sender": "customer", "content": "Hello"}],
        },
    )
    assert resp_missing_customer.status_code == 404

    resp_bad_body = api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": "bad-id",
            "subject": "Invalid",
            "messages": [],
        },
    )
    assert resp_bad_body.status_code == 422

    resp_bad_path = api_client.get("/api/v1/conversations/not-an-objectid")
    assert resp_bad_path.status_code == 400

    resp_missing_conv = api_client.get(f"/api/v1/conversations/{ObjectId()}")
    assert resp_missing_conv.status_code == 404

    resp_missing_cust_convs = api_client.get(f"/api/v1/customers/{ObjectId()}/conversations")
    assert resp_missing_cust_convs.status_code == 404
