"""Shared Pydantic types, ObjectId helpers, and common response schemas."""

from typing import Annotated, Any
from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, ConfigDict

from app.core.exceptions import InvalidObjectIdError


def validate_object_id(value: Any) -> str:
    """Validate and convert a MongoDB ObjectId (or hex string) into a string."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, str) and ObjectId.is_valid(value):
        return value
    raise ValueError(f"Invalid MongoDB ObjectId: '{value}'")


def parse_object_id(value: str, field_name: str = "id") -> ObjectId:
    """Parse a hex string into a bson.ObjectId or raise InvalidObjectIdError."""
    if not ObjectId.is_valid(value):
        raise InvalidObjectIdError(value=value, field_name=field_name)
    return ObjectId(value)


PyObjectId = Annotated[str, BeforeValidator(validate_object_id)]


class MongoDocumentSchema(BaseModel):
    """Base schema configuration for serialized MongoDB documents."""

    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
    )


class MessageResponse(BaseModel):
    """Generic confirmation message response."""

    message: str
    id: str | None = None
