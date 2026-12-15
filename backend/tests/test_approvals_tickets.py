"""Tests for human-in-the-loop approvals, support tickets, RBAC, and audit trails."""

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.database import Database

from app.core.auth import AuthenticatedEmployee, create_employee_token
from app.core.config import Settings, get_settings
from app.db.collections import APPROVALS_COLLECTION, TICKETS_COLLECTION
from app.main import app


def _create_customer(api_client: TestClient) -> str:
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


def _auth_header(
    *,
    employee_id: str = "emp-101",
    email: str = "manager@example.com",
    name: str = "Jordan Vance",
    role: str = "retention_manager",
    expires_minutes: int = 60,
) -> dict[str, str]:
    emp = AuthenticatedEmployee(
        employee_id=employee_id,
        email=email,
        name=name,
        role=role,
    )
    token, _ = create_employee_token(emp, expires_minutes=expires_minutes)
    return {"Authorization": f"Bearer {token}"}


def test_employee_login_and_auth_guardrails(api_client: TestClient) -> None:
    """Login validates passcode, issues Bearer token, and rejects invalid/expired tokens."""
    test_settings = Settings(
        _env_file=None,
        environment="production",
        auth_secret_key="super-strong-test-secret-key-for-unit-tests",
        auth_access_passcode="retainiq-team-pass",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings

    bad_login = api_client.post(
        "/api/v1/auth/login",
        json={
            "employee_id": "emp-1",
            "email": "lead@example.com",
            "name": "Alex Morgan",
            "role": "support_lead",
            "passcode": "wrong-passcode",
        },
    )
    assert bad_login.status_code == 401

    good_login = api_client.post(
        "/api/v1/auth/login",
        json={
            "employee_id": "emp-1",
            "email": "lead@example.com",
            "name": "Alex Morgan",
            "role": "support_lead",
            "passcode": "retainiq-team-pass",
        },
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]

    me_resp = api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["employee_id"] == "emp-1"
    assert me_resp.json()["role"] == "support_lead"

    assert api_client.get("/api/v1/auth/me").status_code == 401
    assert api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}tampered"},
    ).status_code == 401


def test_authorization_blocks_unauthenticated_and_non_approver_roles(
    api_client: TestClient,
) -> None:
    """AI/unauthenticated callers and non-approver roles cannot approve or reject."""
    customer_id = _create_customer(api_client)
    proposal = api_client.post(
        "/api/v1/tickets/from-recommendation",
        json={
            "customer_id": customer_id,
            "title": "Investigate export outage",
            "description": "Exports failed for 3 days.",
            "priority": "high",
            "reason": "High churn risk detected.",
        },
    )
    assert proposal.status_code == 201
    approval_id = proposal.json()["approval_id"]
    ticket_id = proposal.json()["ticket"]["id"]

    # Unauthenticated approve/reject blocked (401)
    assert api_client.post(f"/api/v1/approvals/{approval_id}/approve").status_code == 401
    assert api_client.post(f"/api/v1/approvals/{approval_id}/reject").status_code == 401

    # Non-approver role blocked (403)
    agent_headers = _auth_header(employee_id="emp-agent", role="support_agent")
    assert api_client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=agent_headers,
    ).status_code == 403

    # Direct PATCH on pending_approval ticket blocked (403)
    assert api_client.patch(
        f"/api/v1/tickets/{ticket_id}",
        json={"status": "open"},
        headers=_auth_header(),
    ).status_code == 403

    # Expired token blocked (401)
    expired_headers = _auth_header(expires_minutes=-5)
    assert api_client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=expired_headers,
    ).status_code == 401


def test_approve_ticket_executes_and_prevents_duplicate_execution(
    api_client: TestClient,
) -> None:
    """Approving executes ticket activation, records employee & audit trail, and blocks duplicates."""
    customer_id = _create_customer(api_client)
    proposal = api_client.post(
        "/api/v1/tickets/from-recommendation",
        json={
            "customer_id": customer_id,
            "title": "Enterprise outage follow-up",
            "description": "Follow up on 3-day export issue before Friday renewal.",
            "priority": "urgent",
            "category": "technical_support",
            "reason": "Critical churn risk score 85/100.",
        },
    )
    assert proposal.status_code == 201
    ticket_id = proposal.json()["ticket"]["id"]
    approval_id = proposal.json()["approval_id"]
    assert proposal.json()["ticket"]["status"] == "pending_approval"

    manager_headers = _auth_header(
        employee_id="mgr-42",
        email="jordan.vance@example.com",
        name="Jordan Vance",
        role="retention_manager",
    )
    approve_resp = api_client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        json={"review_notes": "Confirmed SLA breach; activate immediately."},
        headers=manager_headers,
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()

    assert approved["status"] == "approved"
    assert approved["execution_status"] == "executed"
    assert approved["reviewed_by"]["employee_id"] == "mgr-42"
    assert approved["reviewed_by"]["email"] == "jordan.vance@example.com"
    assert approved["reviewed_by"]["role"] == "retention_manager"
    assert approved["reviewed_at"] is not None
    assert approved["executed_at"] is not None
    assert [entry["event"] for entry in approved["audit_trail"]] == [
        "created",
        "approved",
        "executed",
    ]

    # Ticket is now active ('open') with audit trail & approved_by recorded
    ticket_resp = api_client.get(f"/api/v1/tickets/{ticket_id}")
    assert ticket_resp.status_code == 200
    ticket = ticket_resp.json()
    assert ticket["status"] == "open"
    assert ticket["approved_by"]["employee_id"] == "mgr-42"
    assert ticket["approved_at"] is not None
    assert [entry["event"] for entry in ticket["audit_trail"]] == [
        "proposed",
        "approved_and_activated",
    ]

    # Duplicate approve or reject attempt returns 409 and records duplicate_blocked in audit trail
    dup_resp = api_client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=manager_headers,
    )
    assert dup_resp.status_code == 409

    after_dup = api_client.get(f"/api/v1/approvals/{approval_id}").json()
    assert after_dup["audit_trail"][-1]["event"] == "duplicate_blocked"

    # Active ticket can now be updated by an authenticated employee
    patch_resp = api_client.patch(
        f"/api/v1/tickets/{ticket_id}",
        json={"status": "in_progress", "assigned_to": "tier2-eng"},
        headers=_auth_header(employee_id="eng-7", role="support_agent"),
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "in_progress"
    assert patch_resp.json()["assigned_to"] == "tier2-eng"


def test_reject_workflow_marks_ticket_rejected_and_blocks_reapproval(
    api_client: TestClient,
) -> None:
    """Rejecting marks approval and draft ticket rejected and blocks later approval."""
    customer_id = _create_customer(api_client)
    proposal = api_client.post(
        "/api/v1/tickets/from-recommendation",
        json={
            "customer_id": customer_id,
            "title": "Duplicate outreach ticket",
            "description": "AI suggested another ticket.",
            "reason": "Follow-up signal.",
        },
    ).json()
    approval_id = proposal["approval_id"]
    ticket_id = proposal["ticket"]["id"]

    lead_headers = _auth_header(
        employee_id="lead-9",
        email="sam.lee@example.com",
        name="Sam Lee",
        role="support_lead",
    )
    reject_resp = api_client.post(
        f"/api/v1/approvals/{approval_id}/reject",
        json={"review_notes": "Already handled on live call."},
        headers=lead_headers,
    )
    assert reject_resp.status_code == 200
    rejected = reject_resp.json()
    assert rejected["status"] == "rejected"
    assert rejected["execution_status"] == "skipped_rejected"
    assert rejected["reviewed_by"]["employee_id"] == "lead-9"
    assert [e["event"] for e in rejected["audit_trail"]] == ["created", "rejected"]

    ticket = api_client.get(f"/api/v1/tickets/{ticket_id}").json()
    assert ticket["status"] == "rejected"
    assert ticket["rejected_at"] is not None

    # Rejected ticket cannot be patched or re-approved
    assert api_client.patch(
        f"/api/v1/tickets/{ticket_id}",
        json={"status": "open"},
        headers=lead_headers,
    ).status_code == 403
    assert api_client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=lead_headers,
    ).status_code == 409


def test_permitted_escalate_action_and_failed_action_handling(
    api_client: TestClient,
    mock_db: Database,
) -> None:
    """Test approved escalate action and clean failure handling for disallowed/broken actions."""
    customer_id = _create_customer(api_client)
    manager_headers = _auth_header(role="admin")

    # 1. Create and approve a ticket, then propose & approve an escalation
    proposal = api_client.post(
        "/api/v1/tickets/from-recommendation",
        json={
            "customer_id": customer_id,
            "title": "Billing sync issue",
            "description": "Customer cannot export invoice PDF.",
            "priority": "medium",
            "reason": "Initial complaint.",
        },
    ).json()
    ticket_id = proposal["ticket"]["id"]
    api_client.post(
        f"/api/v1/approvals/{proposal['approval_id']}/approve",
        headers=manager_headers,
    )

    esc_proposal = api_client.post(
        "/api/v1/approvals",
        json={
            "customer_id": customer_id,
            "ticket_id": ticket_id,
            "action_type": "escalate",
            "proposed_payload": {"assigned_to": "oncall-lead"},
            "reason": "Customer threatening cancellation before renewal.",
        },
        headers=manager_headers,
    )
    assert esc_proposal.status_code == 201
    esc_id = esc_proposal.json()["id"]

    esc_approved = api_client.post(
        f"/api/v1/approvals/{esc_id}/approve",
        headers=manager_headers,
    )
    assert esc_approved.status_code == 200
    assert esc_approved.json()["execution_status"] == "executed"

    escalated_ticket = api_client.get(f"/api/v1/tickets/{ticket_id}").json()
    assert escalated_ticket["priority"] == "urgent"
    assert escalated_ticket["status"] == "in_progress"
    assert escalated_ticket["assigned_to"] == "oncall-lead"

    # 2. Failed action: non-ticket sensitive action type ('offer_retention_credit') cannot auto-execute
    credit_proposal = api_client.post(
        "/api/v1/approvals",
        json={
            "customer_id": customer_id,
            "action_type": "offer_retention_credit",
            "proposed_payload": {"credit_percent": 20},
            "reason": "Outage SLA credit.",
        },
        headers=manager_headers,
    ).json()
    failed_resp = api_client.post(
        f"/api/v1/approvals/{credit_proposal['id']}/approve",
        headers=manager_headers,
    )
    assert failed_resp.status_code == 422

    failed_approval = api_client.get(f"/api/v1/approvals/{credit_proposal['id']}").json()
    assert failed_approval["status"] == "approved"
    assert failed_approval["execution_status"] == "failed"
    assert "not permitted" in failed_approval["execution_error"].lower()
    assert failed_approval["audit_trail"][-1]["event"] == "execution_failed"

    # 3. Failed action when referenced ticket no longer exists
    missing_ticket_proposal = api_client.post(
        "/api/v1/tickets/from-recommendation",
        json={
            "customer_id": customer_id,
            "title": "Orphaned ticket",
            "description": "Will be deleted before approval.",
            "reason": "Test failure handling.",
        },
    ).json()
    mock_db[TICKETS_COLLECTION].delete_one({"_id": ObjectId(missing_ticket_proposal["ticket"]["id"])})

    orphan_resp = api_client.post(
        f"/api/v1/approvals/{missing_ticket_proposal['approval_id']}/approve",
        headers=manager_headers,
    )
    assert orphan_resp.status_code == 422
    orphan_doc = mock_db[APPROVALS_COLLECTION].find_one(
        {"_id": ObjectId(missing_ticket_proposal["approval_id"])}
    )
    assert orphan_doc["execution_status"] == "failed"

    # List filtering works cleanly
    assert api_client.get("/api/v1/approvals", params={"status": "rejected"}).json()["total"] == 0
    assert api_client.get("/api/v1/approvals", params={"status": "approved"}).json()["total"] == 4
    assert api_client.get("/api/v1/tickets", params={"customer_id": customer_id}).json()["total"] == 1
