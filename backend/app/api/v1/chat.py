import logging
import time
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from backend.app.core.config import settings
from backend.app.services.embeddings import EmbeddingService
from backend.app.services.vector_store import vector_store
from backend.app.services.llm import generate_grounded_answer

logger = logging.getLogger(__name__)
router = APIRouter()

# --- Pydantic Schemas ---
class QueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000, description="The natural language question to ask.")

class SourceMeta(BaseModel):
    filename: str
    document_id: str
    chunk_id: str
    page_number: int | None = None
    relevance_score: float | None = None

class ChunkReference(BaseModel):
    chunk_id: str
    text: str

class QueryResponse(BaseModel):
    answer: str
    sources: List[SourceMeta]
    retrieved_chunks: List[ChunkReference]

@router.post(
    "/chat/query",
    response_model=QueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Query Knowledge Base"
)
async def query_knowledge_base(payload: QueryRequest):
    """
    Receives a question, queries FAISS using question embedding, filters by relevance threshold,
    synthesizes a context block, calls Gemini LLM, and returns answer + metadata sources.
    """
    start_time = time.time()
    question = payload.question.strip()
    
    # 1. Generate query embedding
    try:
        query_embedding = EmbeddingService.get_embedding(question)
    except Exception as e:
        logger.exception("Failed to generate embedding for the question.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process query embedding: {str(e)}"
        )

    # 2. Search FAISS index
    top_k = settings.TOP_K or 4
    search_results = vector_store.search(query_embedding, top_k=top_k)

    # 3. Apply relevance threshold filtering
    threshold = settings.RELEVANCE_THRESHOLD or 0.35
    filtered_results = [res for res in search_results if res[1] >= threshold]

    # Log search outcomes
    logger.info(f"RAG search found {len(search_results)} candidates. {len(filtered_results)} passed threshold of {threshold}.")

    # 4. Format context & generate grounded answer
    retrieved_chunks = []
    sources = []
    
    if filtered_results:
        # Build references list
        for chunk, score in filtered_results:
            retrieved_chunks.append(chunk)
            sources.append({
                "filename": chunk["filename"],
                "document_id": chunk["document_id"],
                "chunk_id": chunk["chunk_id"],
                "page_number": chunk.get("page_number"),
                "relevance_score": round(score, 4)
            })
        
        # Call LLM service with context chunks
        answer = generate_grounded_answer(question, retrieved_chunks)
    else:
        # Refusal directly if no context matches
        answer = "I'm sorry, but that information was not found in the uploaded documents."

    duration = time.time() - start_time
    logger.info(f"Query processed in {duration:.4f}s. Chunks retrieved: {len(filtered_results)}.")

    # Return structured response
    return {
        "answer": answer,
        "sources": sources,
        "retrieved_chunks": [{"chunk_id": c["chunk_id"], "text": c["text"]} for c in retrieved_chunks]
    }
