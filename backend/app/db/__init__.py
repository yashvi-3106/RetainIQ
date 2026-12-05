"""Database connectors for MongoDB (and ChromaDB in later steps)."""

from app.db.collections import (
    ALL_COLLECTIONS,
    ANALYSES_COLLECTION,
    APPROVALS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
    TICKETS_COLLECTION,
)
from app.db.mongodb import MongoDBManager, get_db, mongo_manager

__all__ = [
    "ALL_COLLECTIONS",
    "ANALYSES_COLLECTION",
    "APPROVALS_COLLECTION",
    "CONVERSATIONS_COLLECTION",
    "CUSTOMERS_COLLECTION",
    "TICKETS_COLLECTION",
    "MongoDBManager",
    "get_db",
    "mongo_manager",
]
