"""ChromaDB vector store connector (kept strictly separate from MongoDB)."""

import logging
from pathlib import Path
from typing import Any
import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection

from app.core.config import Settings, get_settings
from app.core.exceptions import VectorStoreError

logger = logging.getLogger(__name__)


class ChromaVectorStore:
    """Manages a persistent ChromaDB collection for knowledge base embeddings."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: ClientAPI | None = None,
        collection_name: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._collection_name = collection_name or self.settings.chroma_collection_name

    def _get_client(self) -> ClientAPI:
        """Lazily initialize a persistent ChromaDB client."""
        if self._client is not None:
            return self._client

        try:
            persist_path = Path(self.settings.chroma_persist_dir)
            persist_path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(persist_path))
            logger.info("Initialized ChromaDB persistent client at '%s'", persist_path)
            return self._client
        except Exception as exc:
            logger.exception("Failed to initialize ChromaDB client")
            raise VectorStoreError("Unable to initialize ChromaDB vector store.") from exc

    def get_collection(self) -> Collection:
        """Return or create the configured cosine-similarity ChromaDB collection."""
        try:
            client = self._get_client()
            return client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except VectorStoreError:
            raise
        except Exception as exc:
            logger.exception("Failed to access ChromaDB collection '%s'", self._collection_name)
            raise VectorStoreError("Unable to access ChromaDB collection.") from exc

    def add_chunks(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        """Store chunk embeddings, texts, and metadata in ChromaDB."""
        if not ids:
            return
        try:
            collection = self.get_collection()
            collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )
            logger.info("Stored %d chunks in ChromaDB collection '%s'", len(ids), self._collection_name)
        except VectorStoreError:
            raise
        except Exception as exc:
            logger.exception("Failed to add chunks to ChromaDB")
            raise VectorStoreError("Failed to store document embeddings in ChromaDB.") from exc

    def query_similar(
        self,
        *,
        query_embedding: list[float],
        top_k: int = 4,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Run cosine similarity search and return normalized chunk matches."""
        try:
            collection = self.get_collection()
            total_chunks = collection.count()
            if total_chunks == 0:
                return []

            effective_k = max(1, min(top_k, total_chunks))
            query_kwargs: dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results": effective_k,
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                query_kwargs["where"] = where

            raw = collection.query(**query_kwargs)
            ids = (raw.get("ids") or [[]])[0]
            docs = (raw.get("documents") or [[]])[0]
            metas = (raw.get("metadatas") or [[]])[0]
            distances = (raw.get("distances") or [[]])[0]

            results: list[dict[str, Any]] = []
            for chunk_id, text, meta, distance in zip(ids, docs, metas, distances):
                cosine_dist = float(distance) if distance is not None else 1.0
                similarity = max(0.0, min(1.0, 1.0 - cosine_dist))
                results.append(
                    {
                        "chunk_id": chunk_id,
                        "content": text or "",
                        "metadata": meta or {},
                        "distance": cosine_dist,
                        "similarity_score": round(similarity, 4),
                    }
                )
            return results
        except VectorStoreError:
            raise
        except Exception as exc:
            logger.exception("ChromaDB similarity query failed")
            raise VectorStoreError("Knowledge base similarity search failed.") from exc

    def find_existing_document(
        self,
        *,
        file_hash: str,
        document_name: str,
    ) -> dict[str, Any] | None:
        """Check whether a document with the same SHA-256 hash or filename already exists."""
        try:
            collection = self.get_collection()
            if collection.count() == 0:
                return None

            by_hash = collection.get(where={"file_hash": file_hash}, limit=1, include=["metadatas"])
            if by_hash.get("ids"):
                meta = (by_hash.get("metadatas") or [{}])[0] or {}
                return {"reason": "identical content", "existing_name": meta.get("document_name")}

            by_name = collection.get(
                where={"document_name": document_name},
                limit=1,
                include=["metadatas"],
            )
            if by_name.get("ids"):
                return {"reason": "matching filename", "existing_name": document_name}

            return None
        except VectorStoreError:
            raise
        except Exception as exc:
            logger.exception("Failed duplicate check in ChromaDB")
            raise VectorStoreError("Failed to inspect existing knowledge documents.") from exc

    def list_documents(self) -> list[dict[str, Any]]:
        """Aggregate unique documents stored in the ChromaDB collection."""
        try:
            collection = self.get_collection()
            if collection.count() == 0:
                return []

            raw = collection.get(include=["metadatas"])
            docs_by_id: dict[str, dict[str, Any]] = {}
            for meta in raw.get("metadatas") or []:
                if not meta:
                    continue
                doc_id = str(meta.get("document_id", ""))
                if not doc_id:
                    continue
                if doc_id not in docs_by_id:
                    docs_by_id[doc_id] = {
                        "document_id": doc_id,
                        "document_name": meta.get("document_name", "unknown"),
                        "file_type": meta.get("file_type", "unknown"),
                        "file_hash": meta.get("file_hash", ""),
                        "chunk_count": 0,
                        "uploaded_at": meta.get("uploaded_at"),
                    }
                docs_by_id[doc_id]["chunk_count"] += 1
            return list(docs_by_id.values())
        except VectorStoreError:
            raise
        except Exception as exc:
            logger.exception("Failed to list documents from ChromaDB")
            raise VectorStoreError("Failed to list knowledge base documents.") from exc

    def delete_document(self, document_id: str) -> int:
        """Delete all chunks belonging to a document_id; returns deleted chunk count."""
        try:
            collection = self.get_collection()
            existing = collection.get(where={"document_id": document_id}, include=[])
            ids = existing.get("ids") or []
            if not ids:
                return 0
            collection.delete(ids=ids)
            logger.info("Deleted %d chunks for document_id=%s from ChromaDB", len(ids), document_id)
            return len(ids)
        except VectorStoreError:
            raise
        except Exception as exc:
            logger.exception("Failed to delete document_id=%s from ChromaDB", document_id)
            raise VectorStoreError("Failed to delete document from ChromaDB.") from exc


chroma_store = ChromaVectorStore()
