"""Pydantic schemas for the `customers` MongoDB collection."""

from datetime import datetime
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, EmailStr, Field

from app.schemas.common import MongoDocumentSchema, PyObjectId
from app.schemas.risk import CustomerRiskSummary

CustomerPlanTier = Literal["free", "starter", "pro", "enterprise"]
CustomerStatus = Literal["active", "at_risk", "churned"]


class CustomerBase(BaseModel):
    """Shared customer fields for creation and responses."""

    name: str = Field(..., min_length=1, max_length=150)
    email: EmailStr
    company: str | None = Field(default=None, max_length=150)
    plan_tier: CustomerPlanTier = "starter"
    status: CustomerStatus = "active"
    mrr: float = Field(default=0.0, ge=0.0)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class CustomerCreate(CustomerBase):
    """Payload to create a new customer."""


class CustomerUpdate(BaseModel):
    """Payload to partially update an existing customer."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    company: str | None = Field(default=None, max_length=150)
    plan_tier: CustomerPlanTier | None = None
    status: CustomerStatus | None = None
    mrr: float | None = Field(default=None, ge=0.0)
    tags: list[str] | None = None
    metadata: dict[str, Any] | None = None


class CustomerResponse(CustomerBase, MongoDocumentSchema):
    """Serialized customer document returned by the API."""

    id: PyObjectId = Field(..., validation_alias=AliasChoices("_id", "id"))
    churn_risk: CustomerRiskSummary | None = None
    created_at: datetime
    updated_at: datetime


class CustomerListResponse(BaseModel):
    """Paginated list of customers."""

    items: list[CustomerResponse]
    total: int
    skip: int
    limit: int
