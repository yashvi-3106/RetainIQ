"""Service for analyzing customer messages using Gemini AI."""

import logging
from datetime import datetime, timezone

from app.schemas.analysis import (
    MessageAnalysisRequest,
    MessageAnalysisResponse,
    MessageAnalysisResult,
)
from app.services.gemini_service import GeminiService

logger = logging.getLogger(__name__)

_ANALYSIS_SYSTEM_INSTRUCTION = (
    "You are a senior customer retention analyst for RetainIQ. "
    "Analyze the customer message objectively and return structured retention intelligence. "
    "Classify sentiment strictly as 'positive', 'neutral', or 'negative'. "
    "Identify the primary intent, extract the main issue concisely, list concrete churn "
    "indicators (or an empty list if none exist), assess urgency ('low', 'medium', 'high', "
    "or 'critical'), and provide specific, practical recommended actions."
)


class AnalysisService:
    """Coordinates customer message analysis via GeminiService."""

    def __init__(self, gemini_service: GeminiService) -> None:
        self.gemini_service = gemini_service

    @staticmethod
    def _build_prompt(request: MessageAnalysisRequest) -> str:
        """Format optional customer metadata and the message into a clear prompt."""
        parts: list[str] = []
        if request.customer_name:
            parts.append(f"Customer Name: {request.customer_name}")
        if request.channel:
            parts.append(f"Channel: {request.channel}")
        if request.context:
            parts.append(f"Additional Context: {request.context}")
        parts.append(f"Customer Message:\n{request.message}")
        return "\n\n".join(parts)

    def analyze_message(self, request: MessageAnalysisRequest) -> MessageAnalysisResponse:
        """Analyze a customer message and return validated retention signals."""
        prompt = self._build_prompt(request)
        result = self.gemini_service.generate_structured(
            prompt=prompt,
            response_schema=MessageAnalysisResult,
            system_instruction=_ANALYSIS_SYSTEM_INSTRUCTION,
        )
        logger.info(
            "Analyzed customer message (sentiment=%s, urgency=%s, churn_indicators=%d)",
            result.sentiment,
            result.urgency,
            len(result.churn_indicators),
        )
        return MessageAnalysisResponse(
            **result.model_dump(),
            model=self.gemini_service.model_name,
            analyzed_at=datetime.now(timezone.utc),
        )
