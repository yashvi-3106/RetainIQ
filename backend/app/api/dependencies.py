"""Shared FastAPI dependency providers for database and AI services."""

from fastapi import Depends
from pymongo.database import Database

from app.db.chroma import ChromaVectorStore, chroma_store
from app.db.mongodb import get_db
from app.services.analysis_service import AnalysisService
from app.services.churn_risk_service import ChurnRiskService
from app.services.gemini_service import GeminiService
from app.services.rag_service import RAGService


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
