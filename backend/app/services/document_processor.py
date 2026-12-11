"""Document validation, text extraction, cleaning, and chunking for RAG."""

from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import re
from pypdf import PdfReader

from app.core.exceptions import InvalidDocumentError

ALLOWED_EXTENSIONS = {".pdf", ".txt"}


@dataclass(frozen=True)
class DocumentChunk:
    """Single cleaned text chunk ready for embedding and vector storage."""

    chunk_index: int
    page_number: int | None
    content: str


def sanitize_filename(filename: str | None) -> tuple[str, str]:
    """Validate uploaded filename and return (sanitized_name, file_type)."""
    if not filename or not filename.strip():
        raise InvalidDocumentError("Uploaded file must have a valid filename.")

    clean_name = Path(filename.strip()).name
    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise InvalidDocumentError(
            f"Unsupported file type '{ext or 'unknown'}'. Only PDF and TXT files are allowed."
        )
    return clean_name, ext.lstrip(".")


def compute_file_hash(content: bytes) -> str:
    """Compute SHA-256 hex digest of raw document bytes for duplicate detection."""
    return hashlib.sha256(content).hexdigest()


def clean_text(raw: str) -> str:
    """Normalize line endings, whitespace, and control characters."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages(content: bytes, file_type: str) -> list[tuple[int | None, str]]:
    """Extract cleaned text segments from PDF or TXT bytes."""
    if file_type == "txt":
        if b"\x00" in content:
            raise InvalidDocumentError("Uploaded TXT file appears to contain binary data.")
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = content.decode("latin-1")
        cleaned = clean_text(decoded)
        if not cleaned:
            raise InvalidDocumentError("Uploaded TXT document is empty.")
        return [(None, cleaned)]

    if file_type == "pdf":
        try:
            reader = PdfReader(io.BytesIO(content))
        except Exception as exc:
            raise InvalidDocumentError(
                "Unable to parse PDF file. Ensure it is a valid, uncorrupted PDF."
            ) from exc

        pages: list[tuple[int | None, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            cleaned = clean_text(page_text)
            if cleaned:
                pages.append((idx, cleaned))

        if not pages:
            raise InvalidDocumentError(
                "Uploaded PDF contains no extractable text (it may be empty or scanned)."
            )
        return pages

    raise InvalidDocumentError(f"Unsupported document type: {file_type}")


def split_text_into_chunks(
    text: str,
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> list[str]:
    """Split text into overlapping chunks along natural paragraph/word boundaries."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    effective_overlap = max(0, min(chunk_overlap, chunk_size // 2))

    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(text_len, start + chunk_size)
        if end < text_len:
            # Prefer splitting on paragraph, sentence, or word boundary near the end
            window_start = start + max(1, chunk_size // 2)
            split_pos = -1
            for sep in ("\n\n", "\n", ". ", " "):
                candidate = text.rfind(sep, window_start, end)
                if candidate != -1:
                    split_pos = candidate + (len(sep) if sep != " " else 0)
                    break
            if split_pos > start:
                end = split_pos

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= text_len:
            break
        next_start = max(start + 1, end - effective_overlap)
        start = next_start

    return chunks


class DocumentProcessor:
    """Validates, extracts, cleans, and chunks PDF and TXT files."""

    def __init__(
        self,
        *,
        chunk_size: int = 800,
        chunk_overlap: int = 150,
        max_upload_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.max_upload_bytes = max_upload_bytes

    def process(self, filename: str | None, content: bytes) -> tuple[str, str, str, list[DocumentChunk]]:
        """Validate and process raw bytes into (doc_name, file_type, file_hash, chunks)."""
        doc_name, file_type = sanitize_filename(filename)

        if not content:
            raise InvalidDocumentError("Uploaded file is empty.")
        if len(content) > self.max_upload_bytes:
            max_mb = max(1, self.max_upload_bytes // (1024 * 1024))
            raise InvalidDocumentError(f"Uploaded file exceeds the {max_mb} MB size limit.")

        file_hash = compute_file_hash(content)
        pages = extract_pages(content, file_type)

        chunks: list[DocumentChunk] = []
        chunk_index = 0
        for page_num, page_text in pages:
            for piece in split_text_into_chunks(
                page_text,
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
            ):
                chunks.append(
                    DocumentChunk(
                        chunk_index=chunk_index,
                        page_number=page_num,
                        content=piece,
                    )
                )
                chunk_index += 1

        if not chunks:
            raise InvalidDocumentError("No text chunks could be extracted from the document.")

        return doc_name, file_type, file_hash, chunks
