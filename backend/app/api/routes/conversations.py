"""Conversation creation and retrieval API endpoints."""

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.api.dependencies import get_churn_risk_service
from app.db.mongodb import get_db
from app.schemas.conversation import (
    ConversationChannel,
    ConversationCreate,
    ConversationListResponse,
    ConversationResponse,
    ConversationStatus,
)
from app.services.churn_risk_service import ChurnRiskService
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/conversations", tags=["Conversations"])


def get_conversation_service(
    db: Database = Depends(get_db),
    churn_risk_service: ChurnRiskService = Depends(get_churn_risk_service),
) -> ConversationService:
    """Provide a ConversationService wired to MongoDB and ChurnRiskService."""
    return ConversationService(db=db, churn_risk_service=churn_risk_service)


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation",
)
def create_conversation(
    payload: ConversationCreate,
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationResponse:
    """Record a new customer conversation."""
    return service.create_conversation(payload)


@router.get(
    "",
    response_model=ConversationListResponse,
    summary="List conversations",
)
def list_conversations(
    customer_id: str | None = Query(default=None),
    channel: ConversationChannel | None = Query(default=None),
    conversation_status: ConversationStatus | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationListResponse:
    """List conversations with optional filters and pagination."""
    return service.list_conversations(
        customer_id=customer_id,
        channel=channel,
        status=conversation_status,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Get conversation by ID",
)
def get_conversation(
    conversation_id: str,
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationResponse:
    """Retrieve a single conversation by its MongoDB ObjectId."""
    return service.get_conversation(conversation_id)
