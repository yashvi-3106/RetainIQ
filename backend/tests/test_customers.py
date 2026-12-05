"""Tests for Customer CRUD endpoints."""

from bson import ObjectId
from fastapi.testclient import TestClient


SAMPLE_CUSTOMER = {
    "name": "Maya Lin",
    "email": "Maya.Lin@Example.com",
    "company": "Northstar Labs",
    "plan_tier": "pro",
    "status": "active",
    "mrr": 299.0,
    "tags": ["vip", "q4-renewal"],
}


def test_create_and_get_customer(api_client: TestClient) -> None:
    """POST /api/v1/customers should create a customer and serialize ObjectId as id."""
    create_resp = api_client.post("/api/v1/customers", json=SAMPLE_CUSTOMER)
    assert create_resp.status_code == 201
    created = create_resp.json()

    assert ObjectId.is_valid(created["id"])
    assert created["email"] == "maya.lin@example.com"
    assert created["company"] == "Northstar Labs"
    assert created["plan_tier"] == "pro"

    get_resp = api_client.get(f"/api/v1/customers/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == created["id"]


def test_duplicate_customer_email_returns_409(api_client: TestClient) -> None:
    """Creating two customers with the same email should return 409 Conflict."""
    first = api_client.post("/api/v1/customers", json=SAMPLE_CUSTOMER)
    assert first.status_code == 201

    duplicate = api_client.post("/api/v1/customers", json=SAMPLE_CUSTOMER)
    assert duplicate.status_code == 409


def test_list_customers_filters_and_search(api_client: TestClient) -> None:
    """GET /api/v1/customers should support status, plan_tier, and search filtering."""
    api_client.post("/api/v1/customers", json=SAMPLE_CUSTOMER)
    api_client.post(
        "/api/v1/customers",
        json={
            "name": "Liam Patel",
            "email": "liam@acme.co",
            "company": "Acme Corp",
            "plan_tier": "enterprise",
            "status": "at_risk",
            "mrr": 1200.0,
        },
    )

    resp_risk = api_client.get("/api/v1/customers", params={"status": "at_risk"})
    assert resp_risk.status_code == 200
    assert resp_risk.json()["total"] == 1
    assert resp_risk.json()["items"][0]["name"] == "Liam Patel"

    resp_search = api_client.get("/api/v1/customers", params={"search": "northstar"})
    assert resp_search.status_code == 200
    assert resp_search.json()["total"] == 1
    assert resp_search.json()["items"][0]["email"] == "maya.lin@example.com"


def test_update_and_delete_customer(api_client: TestClient) -> None:
    """PATCH and DELETE should update and remove a customer properly."""
    created = api_client.post("/api/v1/customers", json=SAMPLE_CUSTOMER).json()
    customer_id = created["id"]

    patch_resp = api_client.patch(
        f"/api/v1/customers/{customer_id}",
        json={"status": "at_risk", "mrr": 349.0},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "at_risk"
    assert patch_resp.json()["mrr"] == 349.0

    empty_patch = api_client.patch(f"/api/v1/customers/{customer_id}", json={})
    assert empty_patch.status_code == 400

    delete_resp = api_client.delete(f"/api/v1/customers/{customer_id}")
    assert delete_resp.status_code == 200
    assert delete_resp.json()["id"] == customer_id

    missing_resp = api_client.get(f"/api/v1/customers/{customer_id}")
    assert missing_resp.status_code == 404


def test_customer_invalid_id_and_validation_errors(api_client: TestClient) -> None:
    """Invalid ObjectId should return 400 and invalid body should return 422."""
    bad_id = api_client.get("/api/v1/customers/invalid-id")
    assert bad_id.status_code == 400

    not_found = api_client.get(f"/api/v1/customers/{ObjectId()}")
    assert not_found.status_code == 404

    bad_payload = api_client.post(
        "/api/v1/customers",
        json={"name": "", "email": "not-an-email", "mrr": -10},
    )
    assert bad_payload.status_code == 422
