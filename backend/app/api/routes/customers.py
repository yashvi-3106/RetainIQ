"""Customer CRUD API endpoints."""

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.api.dependencies import get_churn_risk_service
from app.db.mongodb import get_db
from app.schemas.common import MessageResponse
from app.schemas.conversation import (
    ConversationChannel,
    ConversationListResponse,
    ConversationStatus,
)
from app.schemas.customer import (
    CustomerCreate,
    CustomerListResponse,
    CustomerPlanTier,
    CustomerResponse,
    CustomerStatus,
    CustomerUpdate,
)
from app.schemas.risk import CustomerRiskAssessmentResponse
from app.services.churn_risk_service import ChurnRiskService
from app.services.conversation_service import ConversationService
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers", tags=["Customers"])


def get_customer_service(db: Database = Depends(get_db)) -> CustomerService:
    """Provide a CustomerService backed by the active MongoDB database."""
    return CustomerService(db)


def get_conversation_service(db: Database = Depends(get_db)) -> ConversationService:
    """Provide a ConversationService backed by the active MongoDB database."""
    return ConversationService(db)


@router.post(
    "",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a customer",
)
def create_customer(
    payload: CustomerCreate,
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    """Create a new customer profile."""
    return service.create_customer(payload)


@router.get(
    "",
    response_model=CustomerListResponse,
    summary="List customers",
)
def list_customers(
    customer_status: CustomerStatus | None = Query(default=None, alias="status"),
    plan_tier: CustomerPlanTier | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: CustomerService = Depends(get_customer_service),
) -> CustomerListResponse:
    """List customers with optional filtering and pagination."""
    return service.list_customers(
        status=customer_status,
        plan_tier=plan_tier,
        search=search,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{customer_id}",
    response_model=CustomerResponse,
    summary="Get customer by ID",
)
def get_customer(
    customer_id: str,
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    """Retrieve a single customer by its MongoDB ObjectId."""
    return service.get_customer(customer_id)


@router.patch(
    "/{customer_id}",
    response_model=CustomerResponse,
    summary="Update customer",
)
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    """Partially update an existing customer."""
    return service.update_customer(customer_id, payload)


@router.delete(
    "/{customer_id}",
    response_model=MessageResponse,
    summary="Delete customer",
)
def delete_customer(
    customer_id: str,
    service: CustomerService = Depends(get_customer_service),
) -> MessageResponse:
    """Delete a customer record by its MongoDB ObjectId."""
    return service.delete_customer(customer_id)


@router.get(
    "/{customer_id}/conversations",
    response_model=ConversationListResponse,
    summary="List conversations for a customer",
)
def list_customer_conversations(
    customer_id: str,
    channel: ConversationChannel | None = Query(default=None),
    conversation_status: ConversationStatus | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    customer_service: CustomerService = Depends(get_customer_service),
    conversation_service: ConversationService = Depends(get_conversation_service),
) -> ConversationListResponse:
    """Verify customer existence and return their conversations."""
    customer_service.get_customer(customer_id)
    return conversation_service.list_conversations(
        customer_id=customer_id,
        channel=channel,
        status=conversation_status,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{customer_id}/risk",
    response_model=CustomerRiskAssessmentResponse,
    summary="Get customer churn risk assessment",
)
def get_customer_risk(
    customer_id: str,
    risk_service: ChurnRiskService = Depends(get_churn_risk_service),
) -> CustomerRiskAssessmentResponse:
    """Retrieve the explainable churn risk assessment for a customer."""
    return risk_service.get_customer_risk(customer_id)


@router.post(
    "/{customer_id}/risk/recalculate",
    response_model=CustomerRiskAssessmentResponse,
    summary="Recalculate customer churn risk",
)
def recalculate_customer_risk(
    customer_id: str,
    reanalyze_all: bool = Query(
        default=False,
        description="Re-run Gemini analysis on already-analyzed conversations before scoring.",
    ),
    risk_service: ChurnRiskService = Depends(get_churn_risk_service),
) -> CustomerRiskAssessmentResponse:
    """Analyze pending conversations and recalculate the customer's churn risk score."""
    return risk_service.recalculate_with_pending_conversations(
        customer_id,
        reanalyze_all=reanalyze_all,
    )
