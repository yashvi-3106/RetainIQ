"""Shared FastAPI dependency providers for database and AI services."""

from fastapi import Depends
from pymongo.database import Database

from app.db.chroma import ChromaVectorStore, chroma_store
from app.db.mongodb import get_db
from app.services.agent_service import RetainIQAgentService
from app.services.analysis_service import AnalysisService
from app.services.approval_service import ApprovalService
from app.services.churn_risk_service import ChurnRiskService
from app.services.gemini_service import GeminiService
from app.services.rag_service import RAGService
from app.services.ticket_service import TicketService
from app.tools.registry import RetainIQToolRegistry


def get_gemini_service() -> GeminiService:
    """Provide a GeminiService configured from environment settings."""
    return GeminiService()


def get_analysis_service(
    gemini_service: GeminiService = Depends(get_gemini_service),
) -> AnalysisService:
    """Provide an AnalysisService backed by GeminiService."""
    return AnalysisService(gemini_service=gemini_service)


def get_churn_risk_service(
    db: Database = Depends(get_db),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> ChurnRiskService:
    """Provide a ChurnRiskService wired to MongoDB and AnalysisService."""
    return ChurnRiskService(db=db, analysis_service=analysis_service)


def get_chroma_store() -> ChromaVectorStore:
    """Provide the shared ChromaVectorStore instance."""
    return chroma_store


def get_rag_service(
    vector_store: ChromaVectorStore = Depends(get_chroma_store),
    gemini_service: GeminiService = Depends(get_gemini_service),
) -> RAGService:
    """Provide a RAGService wired to ChromaDB and GeminiService."""
    return RAGService(vector_store=vector_store, gemini_service=gemini_service)


def get_tool_registry(
    db: Database = Depends(get_db),
    churn_risk_service: ChurnRiskService = Depends(get_churn_risk_service),
    rag_service: RAGService = Depends(get_rag_service),
) -> RetainIQToolRegistry:
    """Provide the allow-listed backend tool registry for the AI agent."""
    return RetainIQToolRegistry(
        db=db,
        churn_risk_service=churn_risk_service,
        rag_service=rag_service,
    )


def get_agent_service(
    db: Database = Depends(get_db),
    gemini_service: GeminiService = Depends(get_gemini_service),
    tool_registry: RetainIQToolRegistry = Depends(get_tool_registry),
) -> RetainIQAgentService:
    """Provide the controlled RetainIQAgentService."""
    return RetainIQAgentService(
        db=db,
        gemini_service=gemini_service,
        tool_registry=tool_registry,
    )


def get_approval_service(db: Database = Depends(get_db)) -> ApprovalService:
    """Provide an ApprovalService backed by MongoDB."""
    return ApprovalService(db=db)


def get_ticket_service(db: Database = Depends(get_db)) -> TicketService:
    """Provide a TicketService backed by MongoDB."""
    return TicketService(db=db)
