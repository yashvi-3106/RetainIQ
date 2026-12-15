"""Service for querying and updating support tickets safely."""

from datetime import datetime, timezone
import logging
from typing import Any
from pymongo import DESCENDING, ReturnDocument
from pymongo.database import Database

from app.core.auth import AuthenticatedEmployee
from app.core.exceptions import (
    ForbiddenActionError,
    ResourceNotFoundError,
    RetainIQError,
)
from app.db.collections import TICKETS_COLLECTION
from app.schemas.common import parse_object_id
from app.schemas.ticket import (
    AuditTrailEntry,
    TicketListResponse,
    TicketPriority,
    TicketResponse,
    TicketStatus,
    TicketUpdate,
)

logger = logging.getLogger(__name__)


class TicketService:
    """Manages support ticket retrieval and post-approval updates."""

    def __init__(self, db: Database) -> None:
        self.tickets = db[TICKETS_COLLECTION]

    def list_tickets(
        self,
        *,
        customer_id: str | None = None,
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> TicketListResponse:
        """List tickets with optional customer, status, and priority filters."""
        query: dict[str, Any] = {}
        if customer_id:
            query["customer_id"] = parse_object_id(customer_id, field_name="customer_id")
        if status:
            query["status"] = status
        if priority:
            query["priority"] = priority

        total = self.tickets.count_documents(query)
        cursor = (
            self.tickets.find(query)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [TicketResponse.model_validate(doc) for doc in cursor]
        return TicketListResponse(items=items, total=total, skip=skip, limit=limit)

    def get_ticket(self, ticket_id: str) -> TicketResponse:
        """Retrieve a single ticket and its audit trail by ObjectId."""
        oid = parse_object_id(ticket_id, field_name="ticket_id")
        doc = self.tickets.find_one({"_id": oid})
        if doc is None:
            raise ResourceNotFoundError("Ticket", ticket_id)
        return TicketResponse.model_validate(doc)

    def update_ticket(
        self,
        ticket_id: str,
        payload: TicketUpdate,
        *,
        employee: AuthenticatedEmployee,
    ) -> TicketResponse:
        """Update an already-approved ticket; blocks bypassing pending_approval."""
        oid = parse_object_id(ticket_id, field_name="ticket_id")
        existing = self.tickets.find_one({"_id": oid})
        if existing is None:
            raise ResourceNotFoundError("Ticket", ticket_id)

        if existing.get("status") in ("pending_approval", "rejected"):
            raise ForbiddenActionError(
                f"Ticket in '{existing.get('status')}' status cannot be modified directly. "
                "Use the human approval workflow."
            )

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            raise RetainIQError("At least one field must be provided to update a ticket.", status_code=400)

        now = datetime.now(timezone.utc)
        updates["updated_at"] = now
        audit = AuditTrailEntry(
            event="updated",
            actor_type="employee",
            actor_id=employee.employee_id,
            actor_name=employee.name,
            actor_role=employee.role,
            details=f"Updated ticket fields {sorted(updates.keys())} by {employee.name}.",
            timestamp=now,
        ).model_dump()

        updated = self.tickets.find_one_and_update(
            {"_id": oid},
            {"$set": updates, "$push": {"audit_trail": audit}},
            return_document=ReturnDocument.AFTER,
        )
        logger.info("Updated ticket_id=%s by employee=%s", ticket_id, employee.employee_id)
        return TicketResponse.model_validate(updated)
