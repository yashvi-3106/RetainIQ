"""MongoDB collection provisioning and index definitions."""

import logging
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.db.collections import (
    ALL_COLLECTIONS,
    ANALYSES_COLLECTION,
    APPROVALS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
    TICKETS_COLLECTION,
)

logger = logging.getLogger(__name__)


def ensure_collections(db: Database) -> None:
    """Create all required RetainIQ collections if they do not already exist."""
    existing = set(db.list_collection_names())
    for name in ALL_COLLECTIONS:
        if name not in existing:
            db.create_collection(name)
            logger.info("Created MongoDB collection '%s'", name)


def ensure_indexes(db: Database) -> None:
    """Create indexes for frequently queried fields across all collections."""
    # customers
    customers = db[CUSTOMERS_COLLECTION]
    customers.create_index([("email", ASCENDING)], unique=True, name="idx_customers_email_unique")
    customers.create_index([("status", ASCENDING)], name="idx_customers_status")
    customers.create_index([("plan_tier", ASCENDING)], name="idx_customers_plan_tier")
    customers.create_index([("created_at", DESCENDING)], name="idx_customers_created_at")
    customers.create_index([("churn_risk.score", DESCENDING)], name="idx_customers_churn_risk_score")
    customers.create_index([("churn_risk.risk_level", ASCENDING)], name="idx_customers_churn_risk_level")

    # conversations
    conversations = db[CONVERSATIONS_COLLECTION]
    conversations.create_index(
        [("customer_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_conversations_customer_created",
    )
    conversations.create_index([("status", ASCENDING)], name="idx_conversations_status")
    conversations.create_index([("channel", ASCENDING)], name="idx_conversations_channel")

    # analyses
    analyses = db[ANALYSES_COLLECTION]
    analyses.create_index(
        [("conversation_id", ASCENDING)],
        unique=True,
        name="idx_analyses_conversation_unique",
    )
    analyses.create_index(
        [("customer_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_analyses_customer_created",
    )
    analyses.create_index([("churn_risk_level", ASCENDING)], name="idx_analyses_churn_risk_level")

    # tickets
    tickets = db[TICKETS_COLLECTION]
    tickets.create_index(
        [("customer_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_tickets_customer_created",
    )
    tickets.create_index([("conversation_id", ASCENDING)], name="idx_tickets_conversation_id")
    tickets.create_index([("status", ASCENDING)], name="idx_tickets_status")
    tickets.create_index([("priority", ASCENDING)], name="idx_tickets_priority")

    # approvals
    approvals = db[APPROVALS_COLLECTION]
    approvals.create_index(
        [("status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_approvals_status_created",
    )
    approvals.create_index([("customer_id", ASCENDING)], name="idx_approvals_customer_id")
    approvals.create_index([("ticket_id", ASCENDING)], name="idx_approvals_ticket_id")
    approvals.create_index([("execution_status", ASCENDING)], name="idx_approvals_execution_status")

    logger.info("Ensured MongoDB indexes across all %d collections", len(ALL_COLLECTIONS))
