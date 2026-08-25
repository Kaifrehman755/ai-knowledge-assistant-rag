import logging
from typing import List
from sentence_transformers import SentenceTransformer
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

class EmbeddingService:
    _model = None

    @classmethod
    def load_model(cls) -> None:
        """
        Pre-loads the Sentence Transformer model during application startup.
        """
        if cls._model is None:
            logger.info(f"Loading Sentence Transformer model: {settings.EMBEDDING_MODEL}...")
            cls._model = SentenceTransformer(settings.EMBEDDING_MODEL)
            logger.info("Sentence Transformer model loaded successfully.")

    @classmethod
    def get_model(cls) -> SentenceTransformer:
        if cls._model is None:
            cls.load_model()
        return cls._model

    @classmethod
    def get_embeddings(cls, texts: List[str]) -> List[List[float]]:
        """
        Generates embeddings for a list of strings using the cached model.
        """
        if not texts:
            return []
        model = cls.get_model()
        embeddings = model.encode(texts, show_progress_bar=False)
        return embeddings.tolist()

    @classmethod
    def get_embedding(cls, text: str) -> List[float]:
        """
        Generates embedding for a single string.
        """
        embeddings = cls.get_embeddings([text])
        return embeddings[0] if embeddings else []
