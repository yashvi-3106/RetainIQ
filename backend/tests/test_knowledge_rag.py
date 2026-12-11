"""Tests for RAG document ingestion, ChromaDB vector search, and grounded QA."""

import math
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4
import chromadb
from fastapi.testclient import TestClient

from app.api.dependencies import get_chroma_store, get_gemini_service
from app.core.config import Settings
from app.core.exceptions import AIInvalidResponseError
from app.db.chroma import ChromaVectorStore
from app.main import app
from app.schemas.knowledge import GroundedAnswerSchema
from app.services.gemini_service import GeminiService


def _build_minimal_pdf(text: str) -> bytes:
    """Create a valid single-page PDF containing extractable Helvetica text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream_data = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)

    xref_pos = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    output.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        output.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(output)


def _deterministic_embedding(text: str) -> list[float]:
    """Produce a normalized 6D bag-of-topics vector for deterministic cosine search tests."""
    lower = text.lower()
    dims = [
        float(sum(lower.count(k) for k in ("refund", "billing", "invoice", "credit", "days"))),
        float(sum(lower.count(k) for k in ("sla", "uptime", "outage", "latency", "support"))),
        float(sum(lower.count(k) for k in ("cancel", "termination", "renewal", "notice"))),
        float(sum(lower.count(k) for k in ("security", "soc2", "gdpr", "encryption"))),
        float(sum(lower.count(k) for k in ("api", "webhook", "export", "csv"))),
        0.1,
    ]
    norm = math.sqrt(sum(v * v for v in dims)) or 1.0
    return [v / norm for v in dims]


def _setup_rag_overrides(
    *,
    answer_text: str = "Refunds are processed within 5 business days [Source 1].",
    sufficient: bool = True,
) -> tuple[ChromaVectorStore, MagicMock]:
    chroma_client = chromadb.EphemeralClient()
    store = ChromaVectorStore(
        settings=Settings(_env_file=None),
        client=chroma_client,
        collection_name=f"test_kb_{uuid4().hex}",
    )

    mock_genai_client = MagicMock()
    mock_genai_client.models.embed_content.side_effect = lambda model, contents, config: SimpleNamespace(
        embeddings=[SimpleNamespace(values=_deterministic_embedding(item)) for item in contents]
    )
    mock_genai_client.models.generate_content.return_value = SimpleNamespace(
        parsed=GroundedAnswerSchema(
            answer=answer_text,
            cited_source_ids=["Source 1"] if sufficient else [],
            has_sufficient_context=sufficient,
        ),
        text=None,
    )

    gemini_service = GeminiService(
        settings=Settings(
            _env_file=None,
            gemini_api_key="test-key",
            gemini_model="gemini-3.5-flash-lite",
            gemini_embedding_model="gemini-embedding-001",
            rag_chunk_size=120,
            rag_chunk_overlap=20,
        ),
        client=mock_genai_client,
    )
    app.dependency_overrides[get_chroma_store] = lambda: store
    app.dependency_overrides[get_gemini_service] = lambda: gemini_service
    return store, mock_genai_client


def test_txt_upload_chunking_listing_and_deletion(api_client: TestClient) -> None:
    """Upload TXT, verify chunks & metadata, list documents, and delete cleanly."""
    _setup_rag_overrides()
    content = (
        "RetainIQ Refund Policy.\n\n"
        "Customers on annual plans are eligible for a full refund within 14 days of purchase. "
        "Approved billing credits are processed within 5 business days.\n\n"
        "Escalations for duplicate charges receive priority review from the billing team."
    ).encode("utf-8")

    upload = api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("refund_policy.txt", content, "text/plain")},
    )
    assert upload.status_code == 201
    data = upload.json()
    assert data["document_name"] == "refund_policy.txt"
    assert data["file_type"] == "txt"
    assert data["chunk_count"] >= 1
    assert data["embedding_model"] == "gemini-embedding-001"
    doc_id = data["document_id"]

    listed = api_client.get("/api/v1/knowledge/documents")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["document_id"] == doc_id

    deleted = api_client.delete(f"/api/v1/knowledge/documents/{doc_id}")
    assert deleted.status_code == 200
    assert api_client.delete(f"/api/v1/knowledge/documents/{doc_id}").status_code == 404


def test_pdf_upload_extraction_and_page_references(api_client: TestClient) -> None:
    """Upload PDF, extract text per page, and return page_number in search results."""
    _setup_rag_overrides()
    pdf_bytes = _build_minimal_pdf("Enterprise SLA guarantees 99.9 percent uptime and 2 hour support response.")

    upload = api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("enterprise_sla.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201
    assert upload.json()["file_type"] == "pdf"

    search = api_client.post(
        "/api/v1/knowledge/search",
        json={"query": "What is the uptime SLA?", "top_k": 2},
    )
    assert search.status_code == 200
    body = search.json()
    assert body["total_results"] == 1
    assert body["document_names"] == ["enterprise_sla.pdf"]
    assert body["results"][0]["page_number"] == 1


def test_empty_unsupported_and_corrupted_documents_rejected(api_client: TestClient) -> None:
    """Empty, whitespace, unsupported, binary, and corrupted PDF uploads return 400."""
    _setup_rag_overrides()

    assert api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("empty.txt", b"", "text/plain")},
    ).status_code == 400

    assert api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("blank.txt", b"   \n\t  ", "text/plain")},
    ).status_code == 400

    assert api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("binary.txt", b"\x00\x01\x02", "text/plain")},
    ).status_code == 400

    assert api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("data.csv", b"a,b,c", "text/csv")},
    ).status_code == 400

    assert api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("broken.pdf", b"not a real pdf", "application/pdf")},
    ).status_code == 400


def test_duplicate_uploads_return_409_conflict(api_client: TestClient) -> None:
    """Duplicate content or duplicate filename should return 409 Conflict."""
    _setup_rag_overrides()
    body = b"Refunds are issued within 5 business days for billing errors."

    first = api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("policy_v1.txt", body, "text/plain")},
    )
    assert first.status_code == 201

    dup_content = api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("policy_copy.txt", body, "text/plain")},
    )
    assert dup_content.status_code == 409

    dup_name = api_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("policy_v1.txt", b"Different policy text here.", "text/plain")},
    )
    assert dup_name.status_code == 409


def test_semantic_retrieval_and_grounded_rag_answer(api_client: TestClient) -> None:
    """Querying should retrieve relevant chunks, pass context to Gemini, and cite sources."""
    _, mock_client = _setup_rag_overrides(
        answer_text="Billing error refunds are processed within 5 business days [Source 1]."
    )

    api_client.post(
        "/api/v1/knowledge/documents",
        files={
            "file": (
                "refund_policy.txt",
                b"Billing refunds for duplicate invoice charges are completed within 5 business days.",
                "text/plain",
            )
        },
    )
    api_client.post(
        "/api/v1/knowledge/documents",
        files={
            "file": (
                "sla_guide.txt",
                b"Enterprise uptime SLA targets 99.95 percent availability and rapid outage triage.",
                "text/plain",
            )
        },
    )

    resp = api_client.post(
        "/api/v1/knowledge/query",
        json={
            "question": "How long do billing refunds take?",
            "customer_context": "Customer reported a duplicate invoice charge.",
            "top_k": 2,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["grounded"] is True
    assert "5 business days" in data["answer"]
    assert data["document_names"][0] == "refund_policy.txt"
    assert len(data["sources"]) >= 1
    assert data["sources"][0]["source_id"] == "Source 1"
    assert data["sources"][0]["document_name"] == "refund_policy.txt"

    # Verify retrieved excerpts were actually included in Gemini's prompt
    prompt_sent = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert "refund_policy.txt" in prompt_sent
    assert "5 business days" in prompt_sent


def test_query_empty_knowledge_base_returns_ungrounded_fallback(api_client: TestClient) -> None:
    """Querying an empty knowledge base returns a safe ungrounded fallback without calling LLM."""
    _, mock_client = _setup_rag_overrides()

    resp = api_client.post(
        "/api/v1/knowledge/query",
        json={"question": "What is our cancellation policy?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["grounded"] is False
    assert data["sources"] == []
    assert data["document_names"] == []
    assert mock_client.models.generate_content.call_count == 0


def test_vector_store_failure_returns_503(api_client: TestClient) -> None:
    """ChromaDB retrieval failures should map cleanly to HTTP 503."""
    store, _ = _setup_rag_overrides()
    broken_collection = MagicMock()
    broken_collection.count.side_effect = RuntimeError("Chroma index corrupted")
    store.get_collection = MagicMock(return_value=broken_collection)

    resp = api_client.post(
        "/api/v1/knowledge/query",
        json={"question": "What is our refund policy?"},
    )
    assert resp.status_code == 503


def test_gemini_service_embed_texts_batching_and_validation() -> None:
    """GeminiService.embed_texts should batch inputs and validate returned vector count."""
    mock_client = MagicMock()
    mock_client.models.embed_content.side_effect = [
        SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2]), SimpleNamespace(values=[0.3, 0.4])]),
        SimpleNamespace(embeddings=[SimpleNamespace(values=[0.5, 0.6])]),
    ]
    service = GeminiService(
        settings=Settings(_env_file=None, gemini_api_key="test-key", gemini_embedding_model="gemini-embedding-001"),
        client=mock_client,
    )
    vectors = service.embed_texts(["a", "b", "c"], batch_size=2)
    assert vectors == [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
    assert mock_client.models.embed_content.call_count == 2

    # Mismatched count raises AIInvalidResponseError
    mock_client.models.embed_content.side_effect = None
    mock_client.models.embed_content.return_value = SimpleNamespace(embeddings=[])
    try:
        service.embed_texts(["only one"])
        assert False, "Expected AIInvalidResponseError"
    except AIInvalidResponseError:
        pass
