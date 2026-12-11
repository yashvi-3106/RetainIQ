"""Knowledge base upload, semantic search, and grounded RAG QA endpoints."""

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.api.dependencies import get_rag_service
from app.schemas.common import MessageResponse
from app.schemas.knowledge import (
    DocumentUploadResponse,
    KnowledgeAnswerResponse,
    KnowledgeDocumentListResponse,
    KnowledgeQueryRequest,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.services.rag_service import RAGService

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base (RAG)"])


@router.post(
    "/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index a PDF or TXT document",
)
async def upload_knowledge_document(
    file: UploadFile = File(...),
    rag_service: RAGService = Depends(get_rag_service),
) -> DocumentUploadResponse:
    """Extract text, chunk, embed via Gemini, and store vectors in ChromaDB."""
    content = await file.read()
    return rag_service.ingest_document(file.filename, content)


@router.get(
    "/documents",
    response_model=KnowledgeDocumentListResponse,
    summary="List uploaded knowledge documents",
)
def list_knowledge_documents(
    rag_service: RAGService = Depends(get_rag_service),
) -> KnowledgeDocumentListResponse:
    """Return metadata for all documents indexed in ChromaDB."""
    return rag_service.list_documents()


@router.delete(
    "/documents/{document_id}",
    response_model=MessageResponse,
    summary="Delete a knowledge document",
)
def delete_knowledge_document(
    document_id: str,
    rag_service: RAGService = Depends(get_rag_service),
) -> MessageResponse:
    """Remove a document and its indexed chunks from ChromaDB."""
    return rag_service.delete_document(document_id)


@router.post(
    "/search",
    response_model=KnowledgeSearchResponse,
    summary="Semantic similarity search over knowledge base",
)
def search_knowledge_base(
    payload: KnowledgeSearchRequest,
    rag_service: RAGService = Depends(get_rag_service),
) -> KnowledgeSearchResponse:
    """Retrieve the top-k semantically relevant chunks for a query."""
    return rag_service.search(payload)


@router.post(
    "/query",
    response_model=KnowledgeAnswerResponse,
    summary="Generate a grounded RAG response for a customer question",
)
def query_knowledge_base(
    payload: KnowledgeQueryRequest,
    rag_service: RAGService = Depends(get_rag_service),
) -> KnowledgeAnswerResponse:
    """Retrieve context from ChromaDB and generate a grounded Gemini answer with citations."""
    return rag_service.answer_question(payload)
