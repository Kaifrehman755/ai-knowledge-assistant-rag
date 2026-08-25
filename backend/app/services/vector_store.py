import os
import json
import logging
import numpy as np
import faiss
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Tuple

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

class BaseVectorStore(ABC):
    """
    Abstract interface for the Vector Database.
    Allows replacing FAISS with any other vector db (e.g. Qdrant, Pinecone) later.
    """
    @abstractmethod
    def add_chunks(self, chunks: List[Dict[str, Any]], embeddings: List[List[float]]) -> None:
        pass

    @abstractmethod
    def search(self, query_embedding: List[float], top_k: int) -> List[Tuple[Dict[str, Any], float]]:
        pass

    @abstractmethod
    def remove_document(self, document_id: str) -> None:
        pass

    @abstractmethod
    def clear(self) -> None:
        pass

class FAISSVectorStore(BaseVectorStore):
    def __init__(self, dimension: int = 384):
        self.dimension = dimension
        self.index_path = settings.FAISS_INDEX_PATH
        
        # Paths for FAISS index and metadata files
        self.faiss_file = f"{self.index_path}.index"
        self.meta_file = f"{self.index_path}_meta.json"
        
        self.index = None
        self.metadata: List[Dict[str, Any]] = []
        
        self.load()

    def _initialize_new_index(self) -> None:
        """
        Creates a new in-memory FAISS IndexFlatIP (Inner Product) index.
        """
        logger.info("Initializing new FAISS IndexFlatIP index...")
        self.index = faiss.IndexFlatIP(self.dimension)
        self.metadata = []

    def load(self) -> None:
        """
        Loads the persisted FAISS index and metadata from disk,
        or creates a new index if it doesn't exist.
        """
        if os.path.exists(self.faiss_file) and os.path.exists(self.meta_file):
            try:
                logger.info(f"Loading persisted FAISS index from {self.faiss_file}...")
                self.index = faiss.read_index(self.faiss_file)
                with open(self.meta_file, "r", encoding="utf-8") as f:
                    self.metadata = json.load(f)
                logger.info(f"FAISS index loaded. Total indexed vectors: {self.index.ntotal}")
            except Exception as e:
                logger.exception("Failed to load FAISS index from disk. Starting with a fresh index.")
                self._initialize_new_index()
        else:
            self._initialize_new_index()

    def persist(self) -> None:
        """
        Saves the FAISS index and metadata to disk.
        """
        if self.index is None:
            logger.warning("No index to persist.")
            return
            
        try:
            # Create folder if it doesn't exist
            dir_name = os.path.dirname(self.faiss_file)
            if dir_name and not os.path.exists(dir_name):
                os.makedirs(dir_name, exist_ok=True)
                
            logger.info(f"Persisting FAISS index to {self.faiss_file}...")
            faiss.write_index(self.index, self.faiss_file)
            
            with open(self.meta_file, "w", encoding="utf-8") as f:
                json.dump(self.metadata, f, ensure_ascii=False, indent=2)
                
            logger.info("FAISS index and metadata successfully persisted to disk.")
        except Exception as e:
            logger.exception("Failed to persist FAISS index.")

    def add_chunks(self, chunks: List[Dict[str, Any]], embeddings: List[List[float]]) -> None:
        """
        Adds text chunks and their embeddings to the FAISS index, then persists it.
        Embeddings are normalized to support cosine similarity matches.
        """
        if not chunks or not embeddings:
            return
            
        assert len(chunks) == len(embeddings), "Chunks and embeddings counts must match."
        
        # Idempotency check: Remove existing chunks/vectors for these document IDs
        doc_ids = {chunk["document_id"] for chunk in chunks if "document_id" in chunk}
        for doc_id in doc_ids:
            self.remove_document(doc_id)
        
        # Convert embeddings to numpy float32 array
        embeddings_np = np.array(embeddings, dtype=np.float32)
        
        # Normalize vectors in-place (L2 normalization)
        # For normalized vectors, Inner Product (IndexFlatIP) is mathematically identical to Cosine Similarity.
        faiss.normalize_L2(embeddings_np)
        
        # Add to index
        self.index.add(embeddings_np)
        
        # Append metadata
        for chunk in chunks:
            self.metadata.append({
                "chunk_id": chunk["chunk_id"],
                "document_id": chunk["document_id"],
                "filename": chunk["filename"],
                "file_type": chunk["file_type"],
                "text": chunk["text"],
                "page_number": chunk.get("page_number", 1)
            })
            
        self.persist()

    def search(self, query_embedding: List[float], top_k: int = 4) -> List[Tuple[Dict[str, Any], float]]:
        """
        Searches the index for similar vectors.
        Returns a list of tuples containing: (metadata_dict, similarity_score).
        """
        if self.index is None or self.index.ntotal == 0:
            return []
            
        # Convert query embedding to numpy array
        query_np = np.array([query_embedding], dtype=np.float32)
        faiss.normalize_L2(query_np)
        
        # Search index
        # D contains Inner Products (scores), I contains indexes
        scores, indexes = self.index.search(query_np, min(top_k, self.index.ntotal))
        
        results = []
        for score, idx in zip(scores[0], indexes[0]):
            if idx == -1:
                continue
            # Clip score to [0.0, 1.0] range
            clipped_score = float(max(0.0, min(1.0, score)))
            results.append((self.metadata[idx], clipped_score))
            
        return results

    def remove_document(self, document_id: str) -> None:
        """
        Removes all vectors and metadata matching the document_id from the index.
        Reconstructs the index from the remaining vectors.
        """
        if self.index is None or self.index.ntotal == 0:
            return
            
        # Find which indices in the metadata list match the document_id
        keep_indices = []
        keep_metadata = []
        for i, meta in enumerate(self.metadata):
            if meta.get("document_id") != document_id:
                keep_indices.append(i)
                keep_metadata.append(meta)
                
        # If no vectors were removed, we don't need to rebuild
        if len(keep_indices) == len(self.metadata):
            return
            
        logger.info(f"Removing document {document_id} from FAISS index. Rebuilding from {len(keep_indices)} remaining vectors...")
        
        # Reconstruct keep vectors
        if len(keep_indices) == 0:
            self._initialize_new_index()
        else:
            vectors = []
            for idx in keep_indices:
                vec = self.index.reconstruct(idx)
                vectors.append(vec)
                
            # Create a new index and add the kept vectors
            new_index = faiss.IndexFlatIP(self.dimension)
            vectors_np = np.array(vectors, dtype=np.float32)
            # Re-normalize just in case
            faiss.normalize_L2(vectors_np)
            new_index.add(vectors_np)
            
            self.index = new_index
            self.metadata = keep_metadata
            
        self.persist()

    def clear(self) -> None:
        """
        Resets and clears the index.
        """
        self._initialize_new_index()
        self.persist()

# Global singleton instance loaded at startup
vector_store = FAISSVectorStore()
