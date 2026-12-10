import os
from typing import List
from fastembed import TextEmbedding

from app.config import settings
from app.utils.logger import logger

# backend/model_cache (embedding model files are stored here)
CACHE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "model_cache",
)


class EmbeddingsService:
    """Embeddings via fastembed (ONNX). Low-memory replacement for sentence-transformers."""

    def __init__(self) -> None:
        logger.info(f"Loading fastembed embedding model: {settings.EMBEDDING_MODEL}")
        try:
            self._model = TextEmbedding(
                model_name=settings.EMBEDDING_MODEL,
                cache_dir=CACHE_DIR,
            )
            logger.info("Embedding model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}", exc_info=True)
            raise e

    def embed_query(self, text: str) -> List[float]:
        """Generate an embedding vector for a single query."""
        try:
            return next(iter(self._model.embed([text]))).tolist()
        except Exception as e:
            logger.error(f"Failed to generate query embedding: {e}", exc_info=True)
            raise e

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embedding vectors for multiple documents."""
        try:
            return [vec.tolist() for vec in self._model.embed(texts)]
        except Exception as e:
            logger.error(f"Failed to generate document embeddings: {e}", exc_info=True)
            raise e

    def get_dimension(self) -> int:
        """Return the embedding vector dimension (384 for bge-small-en-v1.5)."""
        return len(self.embed_query("test"))


# Create the singleton embeddings service instance
embeddings_service = EmbeddingsService()