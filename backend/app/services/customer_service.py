"""Business service for managing customer records in MongoDB."""

from datetime import datetime, timezone
import logging
import re
from typing import Any
from pymongo import DESCENDING, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.exceptions import (
    DuplicateResourceError,
    ResourceNotFoundError,
    RetainIQError,
)
from app.db.collections import CUSTOMERS_COLLECTION
from app.schemas.common import MessageResponse, parse_object_id
from app.schemas.customer import (
    CustomerCreate,
    CustomerListResponse,
    CustomerPlanTier,
    CustomerResponse,
    CustomerStatus,
    CustomerUpdate,
)

logger = logging.getLogger(__name__)


class CustomerService:
    """Encapsulates CRUD operations for the `customers` collection."""

    def __init__(self, db: Database) -> None:
        self.collection = db[CUSTOMERS_COLLECTION]

    def create_customer(self, payload: CustomerCreate) -> CustomerResponse:
        """Insert a new customer document into MongoDB."""
        now = datetime.now(timezone.utc)
        document = payload.model_dump()
        document["email"] = payload.email.lower()
        document["created_at"] = now
        document["updated_at"] = now

        try:
            result = self.collection.insert_one(document)
        except DuplicateKeyError as exc:
            raise DuplicateResourceError(
                f"A customer with email '{document['email']}' already exists."
            ) from exc

        created = self.collection.find_one({"_id": result.inserted_id})
        logger.info("Created customer id=%s", result.inserted_id)
        return CustomerResponse.model_validate(created)

    def list_customers(
        self,
        status: CustomerStatus | None = None,
        plan_tier: CustomerPlanTier | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> CustomerListResponse:
        """Query customers with optional filters and pagination."""
        query: dict[str, Any] = {}
        if status:
            query["status"] = status
        if plan_tier:
            query["plan_tier"] = plan_tier
        if search and search.strip():
            pattern = re.compile(re.escape(search.strip()), re.IGNORECASE)
            query["$or"] = [
                {"name": pattern},
                {"email": pattern},
                {"company": pattern},
            ]

        total = self.collection.count_documents(query)
        cursor = (
            self.collection.find(query)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [CustomerResponse.model_validate(doc) for doc in cursor]
        return CustomerListResponse(items=items, total=total, skip=skip, limit=limit)

    def get_customer(self, customer_id: str) -> CustomerResponse:
        """Fetch a single customer by ObjectId string."""
        oid = parse_object_id(customer_id, field_name="customer_id")
        doc = self.collection.find_one({"_id": oid})
        if doc is None:
            raise ResourceNotFoundError("Customer", customer_id)
        return CustomerResponse.model_validate(doc)

    def update_customer(self, customer_id: str, payload: CustomerUpdate) -> CustomerResponse:
        """Partially update an existing customer."""
        oid = parse_object_id(customer_id, field_name="customer_id")
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            raise RetainIQError(
                "At least one field must be provided for customer update.",
                status_code=400,
            )

        if "email" in updates and updates["email"] is not None:
            updates["email"] = updates["email"].lower()
        updates["updated_at"] = datetime.now(timezone.utc)

        try:
            updated = self.collection.find_one_and_update(
                {"_id": oid},
                {"$set": updates},
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError as exc:
            raise DuplicateResourceError(
                f"A customer with email '{updates.get('email')}' already exists."
            ) from exc

        if updated is None:
            raise ResourceNotFoundError("Customer", customer_id)

        logger.info("Updated customer id=%s", customer_id)
        return CustomerResponse.model_validate(updated)

    def delete_customer(self, customer_id: str) -> MessageResponse:
        """Delete a customer by ObjectId string."""
        oid = parse_object_id(customer_id, field_name="customer_id")
        result = self.collection.delete_one({"_id": oid})
        if result.deleted_count == 0:
            raise ResourceNotFoundError("Customer", customer_id)

        logger.info("Deleted customer id=%s", customer_id)
        return MessageResponse(message="Customer deleted successfully.", id=customer_id)
