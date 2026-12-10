import uuid
from datetime import datetime
from typing import List

from sqlalchemy import text

from app.database.connection import engine
from app.services.embeddings import embeddings_service
from app.utils.logger import logger

TABLE = "document_chunks"


def _to_vector_literal(vector: List[float]) -> str:
    """Convert a Python list of floats into pgvector's text format: [0.1,0.2,...]"""
    return "[" + ",".join(str(float(x)) for x in vector) + "]"


class VectorDBService:
    """Vector store backed by PostgreSQL + pgvector (runs on Neon). Same interface as the old Qdrant service."""

    def __init__(self) -> None:
        self._initialized = False

    def init_client(self) -> None:
        """Enable pgvector and create the chunks table if they do not exist."""
        if self._initialized:
            return

        logger.info("Initializing pgvector vector store...")
        try:
            dim = embeddings_service.get_dimension()
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                conn.execute(text(f"""
                    CREATE TABLE IF NOT EXISTS {TABLE} (
                        id TEXT PRIMARY KEY,
                        document_id TEXT NOT NULL,
                        document_version TEXT,
                        filename TEXT,
                        document_type TEXT,
                        chunk_index INTEGER,
                        page_number INTEGER,
                        source TEXT,
                        text TEXT,
                        uploaded_at TIMESTAMP,
                        embedding vector({dim})
                    )
                """))
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON {TABLE} (document_id)"))
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS idx_chunks_document_type ON {TABLE} (document_type)"))
            self._initialized = True
            logger.info("pgvector vector store ready.")
        except Exception as e:
            logger.error(f"pgvector initialization error: {e}", exc_info=True)
            self._initialized = False
            raise e

    def get_client(self):
        """Ensure the store is initialized and return the SQLAlchemy engine."""
        if not self._initialized:
            self.init_client()
        return engine

    def check_health(self) -> bool:
        """Check the vector store connection without raising exceptions."""
        try:
            self.get_client()
            with engine.connect() as conn:
                conn.execute(text(f"SELECT 1 FROM {TABLE} LIMIT 1"))
            return True
        except Exception as e:
            logger.warning(f"Healthcheck: vector store test failed: {e}")
            return False

    def index_document(
        self,
        document_id: uuid.UUID,
        filename: str,
        document_type: str,
        document_version: str,
        chunks: List[dict]
    ) -> None:
        """Embed document chunks and store them in PostgreSQL."""
        logger.info(f"Embedding Started: Generating embeddings for {filename}")
        self.get_client()

        try:
            texts = [chunk["text"] for chunk in chunks]
            embeddings = embeddings_service.embed_documents(texts)

            rows = []
            now = datetime.utcnow()
            for i, chunk in enumerate(chunks):
                point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{document_id}_{chunk['chunk_index']}"))
                rows.append({
                    "id": point_id,
                    "document_id": str(document_id),
                    "document_version": document_version,
                    "filename": filename,
                    "document_type": document_type,
                    "chunk_index": chunk["chunk_index"],
                    "page_number": chunk.get("page_number"),
                    "source": filename,
                    "text": chunk["text"],
                    "uploaded_at": now,
                    "embedding": _to_vector_literal(embeddings[i]),
                })

            with engine.begin() as conn:
                conn.execute(
                    text(f"""
                        INSERT INTO {TABLE}
                        (id, document_id, document_version, filename, document_type,
                         chunk_index, page_number, source, text, uploaded_at, embedding)
                        VALUES
                        (:id, :document_id, :document_version, :filename, :document_type,
                         :chunk_index, :page_number, :source, :text, :uploaded_at,
                         CAST(:embedding AS vector))
                        ON CONFLICT (id) DO NOTHING
                    """),
                    rows
                )
            logger.info(f"Vector Indexing Successful: {len(rows)} chunks stored.")
        except Exception as e:
            logger.error(f"Failed to index document: {e}", exc_info=True)
            raise e

    def delete_document(self, document_id: uuid.UUID) -> None:
        """Delete all chunks belonging to a document."""
        logger.info(f"Vector Delete: Removing chunks for document {document_id}")
        self.get_client()
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(f"DELETE FROM {TABLE} WHERE document_id = :doc_id"),
                    {"doc_id": str(document_id)}
                )
            logger.info(f"Vector Deletion Successful for document {document_id}")
        except Exception as e:
            logger.error(f"Failed to delete document chunks: {e}", exc_info=True)
            raise e

    def search(self, query: str, limit: int = 5) -> List[dict]:
        """Semantic search with no filters."""
        return self.search_with_filter(query=query, filters={}, limit=limit)

    def search_with_filter(
        self,
        query: str,
        filters: dict,
        limit: int = 5
    ) -> List[dict]:
        """Cosine-similarity search with optional metadata filters.

        Supported filters: document_type, document_id, filename,
        document_version, document_ids (list of IDs).
        """
        logger.info(f"Searching vector store for query: '{query[:50]}' with filters: {filters}")
        self.get_client()
        try:
            query_vector = _to_vector_literal(embeddings_service.embed_query(query))

            conditions = []
            params = {"qv": query_vector, "limit": limit}

            if filters:
                if filters.get("document_type"):
                    conditions.append("document_type = :document_type")
                    params["document_type"] = filters["document_type"]
                if filters.get("document_id"):
                    conditions.append("document_id = :document_id")
                    params["document_id"] = str(filters["document_id"])
                if filters.get("filename"):
                    conditions.append("filename = :filename")
                    params["filename"] = filters["filename"]
                if filters.get("document_version"):
                    conditions.append("document_version = :document_version")
                    params["document_version"] = filters["document_version"]
                if filters.get("document_ids"):
                    conditions.append("document_id = ANY(:document_ids)")
                    params["document_ids"] = [str(d) for d in filters["document_ids"]]

            where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

            sql = text(f"""
                SELECT id, document_id, document_version, filename, document_type,
                       chunk_index, page_number, source, text,
                       1 - (embedding <=> CAST(:qv AS vector)) AS score
                FROM {TABLE}
                {where_clause}
                ORDER BY embedding <=> CAST(:qv AS vector)
                LIMIT :limit
            """)

            with engine.connect() as conn:
                rows = conn.execute(sql, params).mappings().all()

            results = []
            for r in rows:
                results.append({
                    "id": r["id"],
                    "score": float(r["score"]),
                    "payload": {
                        "document_id": r["document_id"],
                        "document_version": r["document_version"],
                        "filename": r["filename"],
                        "document_type": r["document_type"],
                        "chunk_index": r["chunk_index"],
                        "page_number": r["page_number"],
                        "source": r["source"],
                        "text": r["text"],
                    }
                })
            return results
        except Exception as e:
            logger.error(f"Vector search failed: {e}", exc_info=True)
            raise e

    def get_document_chunks(self, document_id: uuid.UUID) -> List[dict]:
        """Retrieve all chunks of a document, ordered by chunk_index."""
        logger.info(f"Retrieving chunks for document {document_id}")
        self.get_client()
        try:
            with engine.connect() as conn:
                rows = conn.execute(
                    text(f"""
                        SELECT id, document_id, document_version, filename, document_type,
                               chunk_index, page_number, source, text
                        FROM {TABLE}
                        WHERE document_id = :doc_id
                        ORDER BY chunk_index
                    """),
                    {"doc_id": str(document_id)}
                ).mappings().all()
            return [{"id": r["id"], "payload": dict(r)} for r in rows]
        except Exception as e:
            logger.error(f"Failed to retrieve document chunks: {e}", exc_info=True)
            raise e


# Singleton instance
vectordb_service = VectorDBService()