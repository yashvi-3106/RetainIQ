"""Business service for recording and retrieving customer conversations."""

from datetime import datetime, timezone
import logging
from typing import Any
from pymongo import DESCENDING
from pymongo.database import Database

from app.core.exceptions import ResourceNotFoundError
from app.db.collections import CONVERSATIONS_COLLECTION, CUSTOMERS_COLLECTION
from app.schemas.common import parse_object_id
from app.schemas.conversation import (
    ConversationChannel,
    ConversationCreate,
    ConversationListResponse,
    ConversationResponse,
    ConversationStatus,
)

logger = logging.getLogger(__name__)


class ConversationService:
    """Encapsulates creation and retrieval operations for `conversations`."""

    def __init__(self, db: Database) -> None:
        self.collection = db[CONVERSATIONS_COLLECTION]
        self.customers = db[CUSTOMERS_COLLECTION]

    def create_conversation(self, payload: ConversationCreate) -> ConversationResponse:
        """Create a conversation linked to an existing customer."""
        customer_oid = parse_object_id(payload.customer_id, field_name="customer_id")
        if self.customers.find_one({"_id": customer_oid}, {"_id": 1}) is None:
            raise ResourceNotFoundError("Customer", payload.customer_id)

        now = datetime.now(timezone.utc)
        document = payload.model_dump()
        document["customer_id"] = customer_oid
        document["created_at"] = now
        document["updated_at"] = now

        result = self.collection.insert_one(document)
        created = self.collection.find_one({"_id": result.inserted_id})
        logger.info(
            "Created conversation id=%s for customer_id=%s",
            result.inserted_id,
            payload.customer_id,
        )
        return ConversationResponse.model_validate(created)

    def list_conversations(
        self,
        customer_id: str | None = None,
        channel: ConversationChannel | None = None,
        status: ConversationStatus | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> ConversationListResponse:
        """Retrieve conversations filtered by customer, channel, or status."""
        query: dict[str, Any] = {}
        if customer_id:
            query["customer_id"] = parse_object_id(customer_id, field_name="customer_id")
        if channel:
            query["channel"] = channel
        if status:
            query["status"] = status

        total = self.collection.count_documents(query)
        cursor = (
            self.collection.find(query)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [ConversationResponse.model_validate(doc) for doc in cursor]
        return ConversationListResponse(items=items, total=total, skip=skip, limit=limit)

    def get_conversation(self, conversation_id: str) -> ConversationResponse:
        """Retrieve a single conversation by ObjectId string."""
        oid = parse_object_id(conversation_id, field_name="conversation_id")
        doc = self.collection.find_one({"_id": oid})
        if doc is None:
            raise ResourceNotFoundError("Conversation", conversation_id)
        return ConversationResponse.model_validate(doc)
