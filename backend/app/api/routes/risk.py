"""Churn risk assessment retrieval and recalculation API endpoints."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_churn_risk_service
from app.schemas.risk import (
    CustomerRiskAssessmentResponse,
    RiskAssessmentListResponse,
    RiskCategoryLevel,
)
from app.services.churn_risk_service import ChurnRiskService

router = APIRouter(prefix="/risk", tags=["Churn Risk"])


@router.get(
    "/assessments",
    response_model=RiskAssessmentListResponse,
    summary="List customer churn risk assessments",
)
def list_risk_assessments(
    risk_level: RiskCategoryLevel | None = Query(default=None),
    min_score: int | None = Query(default=None, ge=0, le=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: ChurnRiskService = Depends(get_churn_risk_service),
) -> RiskAssessmentListResponse:
    """List customer risk assessments sorted from highest to lowest risk score."""
    return service.list_risk_assessments(
        risk_level=risk_level,
        min_score=min_score,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/customers/{customer_id}",
    response_model=CustomerRiskAssessmentResponse,
    summary="Get customer churn risk assessment",
)
def get_customer_risk_assessment(
    customer_id: str,
    service: ChurnRiskService = Depends(get_churn_risk_service),
) -> CustomerRiskAssessmentResponse:
    """Retrieve a customer's explainable churn risk score and contributing factors."""
    return service.get_customer_risk(customer_id)


@router.post(
    "/customers/{customer_id}/recalculate",
    response_model=CustomerRiskAssessmentResponse,
    summary="Recalculate customer churn risk",
)
def recalculate_customer_risk_assessment(
    customer_id: str,
    reanalyze_all: bool = Query(
        default=False,
        description="Re-run Gemini analysis on already-analyzed conversations before scoring.",
    ),
    service: ChurnRiskService = Depends(get_churn_risk_service),
) -> CustomerRiskAssessmentResponse:
    """Analyze pending conversations and recalculate the customer's churn risk score."""
    return service.recalculate_with_pending_conversations(
        customer_id,
        reanalyze_all=reanalyze_all,
    )
