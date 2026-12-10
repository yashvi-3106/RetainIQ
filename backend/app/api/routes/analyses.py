"""AI analysis API endpoints."""

from fastapi import APIRouter, Depends

from app.schemas.analysis import MessageAnalysisRequest, MessageAnalysisResponse
from app.services.analysis_service import AnalysisService
from app.services.gemini_service import GeminiService

router = APIRouter(prefix="/analyses", tags=["Analyses"])


def get_gemini_service() -> GeminiService:
    """Provide a GeminiService configured from environment settings."""
    return GeminiService()


def get_analysis_service(
    gemini_service: GeminiService = Depends(get_gemini_service),
) -> AnalysisService:
    """Provide an AnalysisService backed by GeminiService."""
    return AnalysisService(gemini_service=gemini_service)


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
