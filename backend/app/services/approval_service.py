"""Human-in-the-loop approval workflow and guarded action execution service."""

from datetime import datetime, timezone
import logging
from typing import Any
from bson import ObjectId
from pymongo import DESCENDING, ReturnDocument
from pymongo.database import Database

from app.core.auth import AuthenticatedEmployee
from app.core.exceptions import (
    ActionExecutionError,
    DuplicateResourceError,
    ResourceNotFoundError,
)
from app.db.collections import (
    APPROVALS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
    TICKETS_COLLECTION,
)
from app.schemas.approval import (
    ApprovalActionType,
    ApprovalCreate,
    ApprovalListResponse,
    ApprovalResponse,
    ApprovalStatus,
)
from app.schemas.common import parse_object_id
from app.schemas.ticket import (
    AuditTrailEntry,
    EmployeeActorSummary,
    TicketPriority,
    TicketProposalResponse,
    TicketResponse,
)

logger = logging.getLogger(__name__)

PERMITTED_TICKET_ACTIONS: frozenset[str] = frozenset(
    {"create_ticket", "update_ticket", "escalate"}
)
_ALLOWED_TICKET_UPDATE_FIELDS: frozenset[str] = frozenset(
    {"title", "description", "priority", "status", "category", "assigned_to"}
)
_ALLOWED_ACTIVE_TICKET_STATUSES: frozenset[str] = frozenset(
    {"open", "in_progress", "resolved", "closed"}
)


class ApprovalService:
    """Manages pending approvals, employee decisions, audit trails, and ticket execution."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.approvals = db[APPROVALS_COLLECTION]
        self.tickets = db[TICKETS_COLLECTION]
        self.customers = db[CUSTOMERS_COLLECTION]
        self.conversations = db[CONVERSATIONS_COLLECTION]

    @staticmethod
    def _employee_summary(employee: AuthenticatedEmployee) -> dict[str, str]:
        return EmployeeActorSummary(
            employee_id=employee.employee_id,
            email=str(employee.email),
            name=employee.name,
            role=employee.role,
        ).model_dump()

    @staticmethod
    def _audit_entry(
        *,
        event: str,
        actor_type: str,
        actor_id: str,
        actor_name: str,
        actor_role: str | None,
        details: str,
        timestamp: datetime,
    ) -> dict[str, Any]:
        return AuditTrailEntry(
            event=event,
            actor_type=actor_type,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role,
            details=details,
            timestamp=timestamp,
        ).model_dump()

    def propose_ticket(
        self,
        *,
        customer_id: str,
        title: str,
        description: str,
        priority: TicketPriority = "medium",
        category: str = "retention",
        reason: str,
        conversation_id: str | None = None,
        assigned_to: str | None = None,
        run_id: str | None = None,
        source: str = "ai_recommendation",
        actor_type: str = "ai_agent",
        actor_id: str = "retainiq-agent",
        actor_name: str = "RetainIQ AI Agent",
    ) -> TicketProposalResponse:
        """Create a support ticket in pending_approval status plus a pending approval."""
        cust_oid = parse_object_id(customer_id, field_name="customer_id")
        if self.customers.find_one({"_id": cust_oid}, {"_id": 1}) is None:
            raise ResourceNotFoundError("Customer", customer_id)

        conv_oid: ObjectId | None = None
        if conversation_id:
            conv_oid = parse_object_id(conversation_id, field_name="conversation_id")
            if self.conversations.find_one({"_id": conv_oid}, {"_id": 1}) is None:
                raise ResourceNotFoundError("Conversation", conversation_id)

        now = datetime.now(timezone.utc)
        ticket_audit = self._audit_entry(
            event="proposed",
            actor_type=actor_type,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=None,
            details=f"Ticket proposed in 'pending_approval' state: {reason}",
            timestamp=now,
        )
        ticket_doc = {
            "customer_id": cust_oid,
            "conversation_id": conv_oid,
            "title": title,
            "description": description,
            "priority": priority,
            "status": "pending_approval",
            "category": category,
            "assigned_to": assigned_to,
            "approval_id": None,
            "source": source,
            "run_id": run_id,
            "approved_by": None,
            "approved_at": None,
            "rejected_at": None,
            "audit_trail": [ticket_audit],
            "created_at": now,
            "updated_at": now,
        }
        ticket_res = self.tickets.insert_one(ticket_doc)
        ticket_oid = ticket_res.inserted_id

        approval_audit = self._audit_entry(
            event="created",
            actor_type=actor_type,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=None,
            details=f"Queued pending approval for create_ticket (ticket_id={ticket_oid}).",
            timestamp=now,
        )
        approval_doc = {
            "customer_id": cust_oid,
            "conversation_id": conv_oid,
            "ticket_id": ticket_oid,
            "action_type": "create_ticket",
            "proposed_payload": {
                "title": title,
                "description": description,
                "priority": priority,
                "category": category,
                "assigned_to": assigned_to,
            },
            "reason": reason,
            "status": "pending",
            "execution_status": "not_executed",
            "execution_result": None,
            "execution_error": None,
            "proposed_by": actor_id,
            "reviewed_by": None,
            "review_notes": None,
            "reviewed_at": None,
            "executed_at": None,
            "audit_trail": [approval_audit],
            "created_at": now,
            "updated_at": now,
        }
        approval_res = self.approvals.insert_one(approval_doc)
        approval_oid = approval_res.inserted_id

        self.tickets.update_one(
            {"_id": ticket_oid},
            {"$set": {"approval_id": approval_oid}},
        )
        created_ticket = self.tickets.find_one({"_id": ticket_oid})

        logger.info(
            "Proposed ticket_id=%s with pending approval_id=%s for customer_id=%s",
            ticket_oid,
            approval_oid,
            customer_id,
        )
        return TicketProposalResponse(
            ticket=TicketResponse.model_validate(created_ticket),
            approval_id=str(approval_oid),
            approval_status="pending",
            message="Support ticket saved in 'pending_approval' state awaiting human review.",
        )

    def propose_action(
        self,
        payload: ApprovalCreate,
        *,
        proposed_by: str = "staff",
        actor_type: str = "employee",
        actor_name: str = "RetainIQ Staff",
    ) -> ApprovalResponse:
        """Save a proposed action as a pending approval record."""
        cust_oid = parse_object_id(payload.customer_id, field_name="customer_id")
        if self.customers.find_one({"_id": cust_oid}, {"_id": 1}) is None:
            raise ResourceNotFoundError("Customer", payload.customer_id)

        conv_oid: ObjectId | None = None
        if payload.conversation_id:
            conv_oid = parse_object_id(payload.conversation_id, field_name="conversation_id")
            if self.conversations.find_one({"_id": conv_oid}, {"_id": 1}) is None:
                raise ResourceNotFoundError("Conversation", payload.conversation_id)

        ticket_oid: ObjectId | None = None
        if payload.ticket_id:
            ticket_oid = parse_object_id(payload.ticket_id, field_name="ticket_id")
            if self.tickets.find_one({"_id": ticket_oid}, {"_id": 1}) is None:
                raise ResourceNotFoundError("Ticket", payload.ticket_id)

        now = datetime.now(timezone.utc)
        audit = self._audit_entry(
            event="created",
            actor_type=actor_type,
            actor_id=proposed_by,
            actor_name=actor_name,
            actor_role=None,
            details=f"Proposed action '{payload.action_type}': {payload.reason}",
            timestamp=now,
        )
        doc = {
            "customer_id": cust_oid,
            "conversation_id": conv_oid,
            "ticket_id": ticket_oid,
            "action_type": payload.action_type,
            "proposed_payload": payload.proposed_payload,
            "reason": payload.reason,
            "status": "pending",
            "execution_status": "not_executed",
            "execution_result": None,
            "execution_error": None,
            "proposed_by": proposed_by,
            "reviewed_by": None,
            "review_notes": None,
            "reviewed_at": None,
            "executed_at": None,
            "audit_trail": [audit],
            "created_at": now,
            "updated_at": now,
        }
        res = self.approvals.insert_one(doc)
        created = self.approvals.find_one({"_id": res.inserted_id})
        return ApprovalResponse.model_validate(created)

    def list_approvals(
        self,
        *,
        status: ApprovalStatus | None = None,
        customer_id: str | None = None,
        action_type: ApprovalActionType | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> ApprovalListResponse:
        """List approval requests with optional status, customer, and action filters."""
        query: dict[str, Any] = {}
        if status:
            query["status"] = status
        if customer_id:
            query["customer_id"] = parse_object_id(customer_id, field_name="customer_id")
        if action_type:
            query["action_type"] = action_type

        total = self.approvals.count_documents(query)
        cursor = (
            self.approvals.find(query)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [ApprovalResponse.model_validate(doc) for doc in cursor]
        return ApprovalListResponse(items=items, total=total, skip=skip, limit=limit)

    def get_approval(self, approval_id: str) -> ApprovalResponse:
        """Retrieve a single approval record and its audit trail."""
        oid = parse_object_id(approval_id, field_name="approval_id")
        doc = self.approvals.find_one({"_id": oid})
        if doc is None:
            raise ResourceNotFoundError("Approval", approval_id)
        return ApprovalResponse.model_validate(doc)

    def _record_duplicate_attempt(
        self,
        oid: ObjectId,
        approval_id: str,
        employee: AuthenticatedEmployee,
        attempted_action: str,
    ) -> None:
        existing = self.approvals.find_one({"_id": oid})
        if existing is None:
            raise ResourceNotFoundError("Approval", approval_id)

        now = datetime.now(timezone.utc)
        audit = self._audit_entry(
            event="duplicate_blocked",
            actor_type="employee",
            actor_id=employee.employee_id,
            actor_name=employee.name,
            actor_role=employee.role,
            details=(
                f"Blocked duplicate '{attempted_action}' attempt; approval was already "
                f"'{existing['status']}' (execution_status='{existing.get('execution_status', 'unknown')}')."
            ),
            timestamp=now,
        )
        self.approvals.update_one({"_id": oid}, {"$push": {"audit_trail": audit}})
        raise DuplicateResourceError(
            f"Approval '{approval_id}' has already been {existing['status']} "
            "and cannot be processed twice."
        )

    def approve_action(
        self,
        approval_id: str,
        *,
        employee: AuthenticatedEmployee,
        review_notes: str | None = None,
    ) -> ApprovalResponse:
        """Atomically approve a pending request and execute permitted ticket actions."""
        oid = parse_object_id(approval_id, field_name="approval_id")
        now = datetime.now(timezone.utc)
        emp_summary = self._employee_summary(employee)

        approved_audit = self._audit_entry(
            event="approved",
            actor_type="employee",
            actor_id=employee.employee_id,
            actor_name=employee.name,
            actor_role=employee.role,
            details=(
                f"Approved by {employee.name} ({employee.role})"
                + (f": {review_notes}" if review_notes else ".")
            ),
            timestamp=now,
        )

        # Atomic conditional transition ensures only one caller can claim a pending approval
        claimed = self.approvals.find_one_and_update(
            {"_id": oid, "status": "pending", "execution_status": "not_executed"},
            {
                "$set": {
                    "status": "approved",
                    "reviewed_by": emp_summary,
                    "review_notes": review_notes,
                    "reviewed_at": now,
                    "updated_at": now,
                },
                "$push": {"audit_trail": approved_audit},
            },
            return_document=ReturnDocument.AFTER,
        )
        if claimed is None:
            self._record_duplicate_attempt(oid, approval_id, employee, "approve")

        try:
            exec_result = self._execute_permitted_action(claimed, employee, emp_summary, now)
        except Exception as exc:
            error_msg = exc.message if hasattr(exc, "message") else str(exc)
            fail_audit = self._audit_entry(
                event="execution_failed",
                actor_type="system",
                actor_id="retainiq-executor",
                actor_name="RetainIQ Action Executor",
                actor_role=None,
                details=f"Execution failed after approval: {error_msg}",
                timestamp=now,
            )
            self.approvals.update_one(
                {"_id": oid},
                {
                    "$set": {
                        "execution_status": "failed",
                        "execution_error": error_msg,
                        "updated_at": now,
                    },
                    "$push": {"audit_trail": fail_audit},
                },
            )
            logger.error("Approval %s execution failed: %s", approval_id, error_msg)
            raise ActionExecutionError(error_msg) from exc

        executed_audit = self._audit_entry(
            event="executed",
            actor_type="system",
            actor_id="retainiq-executor",
            actor_name="RetainIQ Action Executor",
            actor_role=None,
            details=f"Executed permitted action '{claimed['action_type']}' cleanly.",
            timestamp=now,
        )
        final_doc = self.approvals.find_one_and_update(
            {"_id": oid},
            {
                "$set": {
                    "execution_status": "executed",
                    "execution_result": exec_result,
                    "execution_error": None,
                    "executed_at": now,
                    "updated_at": now,
                },
                "$push": {"audit_trail": executed_audit},
            },
            return_document=ReturnDocument.AFTER,
        )
        logger.info(
            "Approval %s approved and executed by employee=%s (%s)",
            approval_id,
            employee.employee_id,
            employee.role,
        )
        return ApprovalResponse.model_validate(final_doc)

    def _execute_permitted_action(
        self,
        approval_doc: dict[str, Any],
        employee: AuthenticatedEmployee,
        emp_summary: dict[str, str],
        now: datetime,
    ) -> dict[str, Any]:
        """Execute only explicitly permitted ticket actions."""
        action_type = approval_doc.get("action_type")
        if action_type not in PERMITTED_TICKET_ACTIONS:
            raise ActionExecutionError(
                f"Action type '{action_type}' is not permitted for automated execution."
            )

        ticket_oid = approval_doc.get("ticket_id")
        if ticket_oid is None:
            raise ActionExecutionError(f"Approval '{approval_doc['_id']}' is missing a target ticket_id.")

        ticket_doc = self.tickets.find_one({"_id": ticket_oid})
        if ticket_doc is None:
            raise ActionExecutionError(f"Target ticket '{ticket_oid}' no longer exists.")

        if action_type == "create_ticket":
            if ticket_doc.get("status") != "pending_approval":
                raise ActionExecutionError(
                    f"Ticket '{ticket_oid}' is in '{ticket_doc.get('status')}' status, expected 'pending_approval'."
                )
            ticket_audit = self._audit_entry(
                event="approved_and_activated",
                actor_type="employee",
                actor_id=employee.employee_id,
                actor_name=employee.name,
                actor_role=employee.role,
                details=f"Ticket activated from 'pending_approval' to 'open' by {employee.name}.",
                timestamp=now,
            )
            self.tickets.update_one(
                {"_id": ticket_oid},
                {
                    "$set": {
                        "status": "open",
                        "approved_by": emp_summary,
                        "approved_at": now,
                        "updated_at": now,
                    },
                    "$push": {"audit_trail": ticket_audit},
                },
            )
            return {"ticket_id": str(ticket_oid), "new_status": "open"}

        payload = approval_doc.get("proposed_payload") or {}
        if action_type == "escalate":
            if ticket_doc.get("status") == "rejected":
                raise ActionExecutionError("Cannot escalate a rejected ticket.")
            new_status = "in_progress" if ticket_doc.get("status") in ("pending_approval", "open") else ticket_doc["status"]
            updates: dict[str, Any] = {
                "priority": "urgent",
                "status": new_status,
                "approved_by": emp_summary,
                "approved_at": ticket_doc.get("approved_at") or now,
                "updated_at": now,
            }
            if payload.get("assigned_to"):
                updates["assigned_to"] = str(payload["assigned_to"])
            ticket_audit = self._audit_entry(
                event="approved_escalation_executed",
                actor_type="employee",
                actor_id=employee.employee_id,
                actor_name=employee.name,
                actor_role=employee.role,
                details=f"Ticket escalated to urgent/{new_status} after approval by {employee.name}.",
                timestamp=now,
            )
            self.tickets.update_one(
                {"_id": ticket_oid},
                {"$set": updates, "$push": {"audit_trail": ticket_audit}},
            )
            return {"ticket_id": str(ticket_oid), "priority": "urgent", "new_status": new_status}

        # update_ticket
        if ticket_doc.get("status") in ("pending_approval", "rejected"):
            raise ActionExecutionError(
                f"Cannot apply update_ticket to ticket in '{ticket_doc.get('status')}' status."
            )
        safe_updates: dict[str, Any] = {
            k: v for k, v in payload.items() if k in _ALLOWED_TICKET_UPDATE_FIELDS and v is not None
        }
        if "status" in safe_updates and safe_updates["status"] not in _ALLOWED_ACTIVE_TICKET_STATUSES:
            raise ActionExecutionError(f"Invalid target ticket status '{safe_updates['status']}'.")
        if not safe_updates:
            raise ActionExecutionError("No valid ticket update fields found in proposed_payload.")

        safe_updates["updated_at"] = now
        ticket_audit = self._audit_entry(
            event="approved_update_executed",
            actor_type="employee",
            actor_id=employee.employee_id,
            actor_name=employee.name,
            actor_role=employee.role,
            details=f"Applied approved ticket updates {sorted(safe_updates.keys())} by {employee.name}.",
            timestamp=now,
        )
        self.tickets.update_one(
            {"_id": ticket_oid},
            {"$set": safe_updates, "$push": {"audit_trail": ticket_audit}},
        )
        return {"ticket_id": str(ticket_oid), "updated_fields": sorted(safe_updates.keys())}

    def reject_action(
        self,
        approval_id: str,
        *,
        employee: AuthenticatedEmployee,
        review_notes: str | None = None,
    ) -> ApprovalResponse:
        """Atomically reject a pending request and mark any draft ticket as rejected."""
        oid = parse_object_id(approval_id, field_name="approval_id")
        now = datetime.now(timezone.utc)
        emp_summary = self._employee_summary(employee)

        rejected_audit = self._audit_entry(
            event="rejected",
            actor_type="employee",
            actor_id=employee.employee_id,
            actor_name=employee.name,
            actor_role=employee.role,
            details=(
                f"Rejected by {employee.name} ({employee.role})"
                + (f": {review_notes}" if review_notes else ".")
            ),
            timestamp=now,
        )

        claimed = self.approvals.find_one_and_update(
            {"_id": oid, "status": "pending", "execution_status": "not_executed"},
            {
                "$set": {
                    "status": "rejected",
                    "execution_status": "skipped_rejected",
                    "reviewed_by": emp_summary,
                    "review_notes": review_notes,
                    "reviewed_at": now,
                    "updated_at": now,
                },
                "$push": {"audit_trail": rejected_audit},
            },
            return_document=ReturnDocument.AFTER,
        )
        if claimed is None:
            self._record_duplicate_attempt(oid, approval_id, employee, "reject")

        ticket_oid = claimed.get("ticket_id")
        if ticket_oid is not None and claimed.get("action_type") == "create_ticket":
            ticket_audit = self._audit_entry(
                event="rejected",
                actor_type="employee",
                actor_id=employee.employee_id,
                actor_name=employee.name,
                actor_role=employee.role,
                details=(
                    f"Draft ticket rejected by {employee.name}"
                    + (f": {review_notes}" if review_notes else ".")
                ),
                timestamp=now,
            )
            self.tickets.update_one(
                {"_id": ticket_oid, "status": "pending_approval"},
                {
                    "$set": {
                        "status": "rejected",
                        "rejected_at": now,
                        "updated_at": now,
                    },
                    "$push": {"audit_trail": ticket_audit},
                },
            )

        logger.info("Approval %s rejected by employee=%s", approval_id, employee.employee_id)
        return ApprovalResponse.model_validate(claimed)
