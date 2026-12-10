"""AI analysis API endpoints."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_analysis_service, get_gemini_service
from app.schemas.analysis import MessageAnalysisRequest, MessageAnalysisResponse
from app.services.analysis_service import AnalysisService

router = APIRouter(prefix="/analyses", tags=["Analyses"])

__all__ = ["get_analysis_service", "get_gemini_service", "router"]


@router.post(
    "/message",
    response_model=MessageAnalysisResponse,
    summary="Analyze a customer message",
)
def analyze_customer_message(
    payload: MessageAnalysisRequest,
    service: AnalysisService = Depends(get_analysis_service),
) -> MessageAnalysisResponse:
    """Detect sentiment, intent, main issue, churn indicators, urgency, and actions."""
    return service.analyze_message(payload)
