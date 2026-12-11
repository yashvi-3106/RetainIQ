"""Retrieval-Augmented Generation (RAG) service for knowledge ingestion and grounded QA."""

from datetime import datetime, timezone
import logging
from typing import Any
from uuid import uuid4

from app.core.config import Settings, get_settings
from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.db.chroma import ChromaVectorStore
from app.schemas.common import MessageResponse
from app.schemas.knowledge import (
    DocumentUploadResponse,
    GroundedAnswerSchema,
    KnowledgeAnswerResponse,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentSummary,
    KnowledgeQueryRequest,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeSourceReference,
)
from app.services.document_processor import DocumentProcessor
from app.services.gemini_service import GeminiService

logger = logging.getLogger(__name__)

_RAG_SYSTEM_INSTRUCTION = (
    "You are RetainIQ's customer support and retention knowledge assistant. "
    "Answer the customer's question strictly using ONLY the provided knowledge base excerpts. "
    "Cite supporting excerpts inline using their exact labels such as [Source 1] or [Source 2]. "
    "Do not invent policies, pricing, SLAs, or facts not present in the excerpts. "
    "If the excerpts do not contain enough information to answer, set has_sufficient_context "
    "to false and clearly explain what information is missing."
)


class RAGService:
    """Coordinates document ingestion, ChromaDB retrieval, and grounded Gemini responses."""

    def __init__(
        self,
        *,
        vector_store: ChromaVectorStore,
        gemini_service: GeminiService,
        settings: Settings | None = None,
        processor: DocumentProcessor | None = None,
    ) -> None:
        self.vector_store = vector_store
        self.gemini_service = gemini_service
        self.settings = settings or get_settings()
        self.processor = processor or DocumentProcessor(
            chunk_size=self.settings.rag_chunk_size,
            chunk_overlap=self.settings.rag_chunk_overlap,
            max_upload_bytes=self.settings.rag_max_upload_bytes,
        )

    def ingest_document(self, filename: str | None, content: bytes) -> DocumentUploadResponse:
        """Extract, chunk, embed, and store a PDF or TXT document in ChromaDB."""
        doc_name, file_type, file_hash, chunks = self.processor.process(filename, content)

        duplicate = self.vector_store.find_existing_document(
            file_hash=file_hash,
            document_name=doc_name,
        )
        if duplicate is not None:
            raise DuplicateResourceError(
                f"Document '{doc_name}' cannot be uploaded because a document with "
                f"{duplicate['reason']} ('{duplicate['existing_name']}') already exists."
            )

        document_id = str(uuid4())
        uploaded_at = datetime.now(timezone.utc)
        uploaded_at_iso = uploaded_at.isoformat()

        texts = [chunk.content for chunk in chunks]
        embeddings = self.gemini_service.embed_texts(
            texts,
            task_type="RETRIEVAL_DOCUMENT",
        )

        ids: list[str] = []
        metadatas: list[dict[str, Any]] = []
        for chunk in chunks:
            ids.append(f"{document_id}_chunk_{chunk.chunk_index}")
            meta: dict[str, Any] = {
                "document_id": document_id,
                "document_name": doc_name,
                "file_type": file_type,
                "file_hash": file_hash,
                "chunk_index": chunk.chunk_index,
                "uploaded_at": uploaded_at_iso,
            }
            if chunk.page_number is not None:
                meta["page_number"] = chunk.page_number
            metadatas.append(meta)

        self.vector_store.add_chunks(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

        total_chars = sum(len(t) for t in texts)
        logger.info(
            "Ingested knowledge document '%s' (id=%s, chunks=%d, chars=%d)",
            doc_name,
            document_id,
            len(chunks),
            total_chars,
        )
        return DocumentUploadResponse(
            document_id=document_id,
            document_name=doc_name,
            file_type=file_type,
            chunk_count=len(chunks),
            character_count=total_chars,
            embedding_model=self.gemini_service.embedding_model_name,
            uploaded_at=uploaded_at,
            message="Document processed and indexed into knowledge base.",
        )

    def search(self, request: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
        """Perform semantic similarity search against ChromaDB chunks."""
        query_vectors = self.gemini_service.embed_texts(
            [request.query],
            task_type="RETRIEVAL_QUERY",
        )
        query_embedding = query_vectors[0]

        where_filter = {"document_name": request.document_name} if request.document_name else None
        raw_matches = self.vector_store.query_similar(
            query_embedding=query_embedding,
            top_k=request.top_k,
            where=where_filter,
        )

        filtered = [
            item
            for item in raw_matches
            if item["similarity_score"] >= request.min_similarity
        ]

        sources: list[KnowledgeSourceReference] = []
        document_names: list[str] = []
        seen_names: set[str] = set()

        for idx, match in enumerate(filtered, start=1):
            meta = match["metadata"]
            doc_name = str(meta.get("document_name", "unknown"))
            if doc_name not in seen_names:
                seen_names.add(doc_name)
                document_names.append(doc_name)

            raw_page = meta.get("page_number")
            page_number = int(raw_page) if isinstance(raw_page, int) and raw_page >= 1 else None
            sources.append(
                KnowledgeSourceReference(
                    source_id=f"Source {idx}",
                    document_id=str(meta.get("document_id", "")),
                    document_name=doc_name,
                    chunk_index=int(meta.get("chunk_index", 0)),
                    page_number=page_number,
                    similarity_score=match["similarity_score"],
                    excerpt=match["content"],
                )
            )

        return KnowledgeSearchResponse(
            query=request.query,
            results=sources,
            document_names=document_names,
            total_results=len(sources),
        )

    @staticmethod
    def _build_rag_prompt(
        *,
        question: str,
        sources: list[KnowledgeSourceReference],
        customer_context: str | None = None,
    ) -> str:
        """Assemble retrieved excerpts and customer question into a grounded prompt."""
        context_blocks: list[str] = []
        for src in sources:
            page_part = f", Page {src.page_number}" if src.page_number is not None else ""
            header = (
                f"[{src.source_id}] Document: {src.document_name}"
                f"{page_part}, Chunk {src.chunk_index} (similarity={src.similarity_score:.2f})"
            )
            context_blocks.append(f"{header}\n{src.excerpt}")

        sections = ["Retrieved Knowledge Base Excerpts:\n\n" + "\n\n---\n\n".join(context_blocks)]
        if customer_context and customer_context.strip():
            sections.append(f"Customer Context:\n{customer_context.strip()}")
        sections.append(f"Customer Question:\n{question}")
        return "\n\n".join(sections)

    def answer_question(self, request: KnowledgeQueryRequest) -> KnowledgeAnswerResponse:
        """Retrieve relevant knowledge chunks and generate a grounded Gemini answer."""
        search_response = self.search(
            KnowledgeSearchRequest(
                query=request.question,
                top_k=request.top_k,
                document_name=request.document_name,
                min_similarity=request.min_similarity,
            )
        )

        now = datetime.now(timezone.utc)
        if not search_response.results:
            return KnowledgeAnswerResponse(
                question=request.question,
                answer=(
                    "I could not find relevant information in the uploaded knowledge base "
                    "to answer this question."
                ),
                grounded=False,
                document_names=[],
                sources=[],
                model=self.gemini_service.model_name,
                embedding_model=self.gemini_service.embedding_model_name,
                answered_at=now,
            )

        prompt = self._build_rag_prompt(
            question=request.question,
            sources=search_response.results,
            customer_context=request.customer_context,
        )
        generated = self.gemini_service.generate_structured(
            prompt=prompt,
            response_schema=GroundedAnswerSchema,
            system_instruction=_RAG_SYSTEM_INSTRUCTION,
        )

        logger.info(
            "Generated RAG response (grounded=%s, sources=%d)",
            generated.has_sufficient_context,
            len(search_response.results),
        )
        return KnowledgeAnswerResponse(
            question=request.question,
            answer=generated.answer,
            grounded=generated.has_sufficient_context,
            document_names=search_response.document_names,
            sources=search_response.results,
            model=self.gemini_service.model_name,
            embedding_model=self.gemini_service.embedding_model_name,
            answered_at=now,
        )

    def list_documents(self) -> KnowledgeDocumentListResponse:
        """List documents currently indexed in ChromaDB."""
        docs = [
            KnowledgeDocumentSummary(
                document_id=item["document_id"],
                document_name=item["document_name"],
                file_type=item["file_type"],
                chunk_count=item["chunk_count"],
                uploaded_at=item.get("uploaded_at"),
            )
            for item in self.vector_store.list_documents()
        ]
        return KnowledgeDocumentListResponse(items=docs, total=len(docs))

    def delete_document(self, document_id: str) -> MessageResponse:
        """Delete a document and all of its chunks from ChromaDB."""
        deleted = self.vector_store.delete_document(document_id)
        if deleted == 0:
            raise ResourceNotFoundError("Knowledge document", document_id)
        return MessageResponse(
            message=f"Deleted document and {deleted} indexed chunk(s).",
            id=document_id,
        )
