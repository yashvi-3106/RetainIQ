"""Reusable PyMongo connection manager and FastAPI database dependencies."""

import logging
from typing import Optional
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import Settings, get_settings
from app.core.exceptions import DatabaseUnavailableError
from app.db.indexes import ensure_collections, ensure_indexes

logger = logging.getLogger(__name__)


class MongoDBManager:
    """Manages a shared PyMongo MongoClient and Database handle."""

    def __init__(self) -> None:
        self._client: Optional[MongoClient] = None
        self._db_name: Optional[str] = None

    def connect(self, settings: Optional[Settings] = None) -> Database:
        """Initialize the MongoClient, verify connectivity, and provision indexes."""
        cfg = settings or get_settings()
        if self._client is None:
            self._client = MongoClient(
                cfg.mongodb_uri,
                serverSelectionTimeoutMS=cfg.mongodb_server_selection_timeout_ms,
            )
            self._db_name = cfg.mongodb_db_name
            logger.info("Initialized MongoDB client for database '%s'", self._db_name)

        db = self.get_database()
        db.command("ping")
        ensure_collections(db)
        ensure_indexes(db)
        logger.info("Connected to MongoDB database '%s' successfully", self._db_name)
        return db

    def close(self) -> None:
        """Close the active MongoClient connection if present."""
        if self._client is not None:
            self._client.close()
            self._client = None
            self._db_name = None
            logger.info("Closed MongoDB connection")

    def get_database(self) -> Database:
        """Return the active Database instance, initializing client lazily if needed."""
        if self._client is None:
            cfg = get_settings()
            self._client = MongoClient(
                cfg.mongodb_uri,
                serverSelectionTimeoutMS=cfg.mongodb_server_selection_timeout_ms,
            )
            self._db_name = cfg.mongodb_db_name

        if not self._db_name:
            raise DatabaseUnavailableError("MongoDB database name is not configured.")
        return self._client[self._db_name]

    def get_collection(self, name: str) -> Collection:
        """Return a named collection from the active database."""
        return self.get_database()[name]

    def ping(self) -> bool:
        """Return True if MongoDB responds to ping, False otherwise."""
        try:
            self.get_database().command("ping")
            return True
        except PyMongoError as exc:
            logger.warning("MongoDB ping failed: %s", exc.__class__.__name__)
            return False


mongo_manager = MongoDBManager()


def get_db() -> Database:
    """FastAPI dependency returning the active PyMongo Database instance."""
    try:
        return mongo_manager.get_database()
    except PyMongoError as exc:
        raise DatabaseUnavailableError("Unable to access MongoDB database.") from exc
