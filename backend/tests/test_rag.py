import pytest
from unittest.mock import patch, MagicMock
from backend.app.core.config import settings
from backend.app.services.embeddings import EmbeddingService
from backend.app.services.vector_store import vector_store
from backend.app.services.llm import generate_grounded_answer

class MockGeminiResponse:
    def __init__(self, text: str):
        self.text = text

# --- Unit Tests ---

def test_embeddings_generation():
    """
    Test that the embedding service generates vectors of the correct dimension (384).
    """
    text = "This is a query about NovaTech."
    embedding = EmbeddingService.get_embedding(text)
    assert isinstance(embedding, list)
    assert len(embedding) == 384
    assert all(isinstance(x, float) for x in embedding)

def test_vector_store_indexing_and_retrieval():
    """
    Test adding chunks to FAISS vector store and doing similarity search.
    """
    # Clear index first
    vector_store.clear()
    
    mock_chunks = [
        {
            "chunk_id": "doc1_0",
            "document_id": "doc1",
            "filename": "novatech.txt",
            "file_type": "txt",
            "text": "Company Name: NovaTech. Founded in 2018.",
            "page_number": 1
        },
        {
            "chunk_id": "doc1_1",
            "document_id": "doc1",
            "filename": "novatech.txt",
            "file_type": "txt",
            "text": "NovaTech CEO is Rahul Sharma. Headquarters are in Delhi.",
            "page_number": 1
        }
    ]
    
    embeddings = [
        EmbeddingService.get_embedding(c["text"]) for c in mock_chunks
    ]
    
    vector_store.add_chunks(mock_chunks, embeddings)
    
    # Search
    query = "Who is the CEO of NovaTech?"
    query_emb = EmbeddingService.get_embedding(query)
    results = vector_store.search(query_emb, top_k=2)
    
    assert len(results) > 0
    # First result should be the one about the CEO
    first_match = results[0][0]
    score = results[0][1]
    
    assert "CEO" in first_match["text"]
    assert first_match["filename"] == "novatech.txt"
    assert isinstance(score, float)
    assert score >= 0.0 and score <= 1.0

def test_llm_grounding_refusal_when_empty_context():
    """
    Verify that llm.generate_grounded_answer returns the standard refusal
    when context is empty.
    """
    answer = generate_grounded_answer("What is the weather in Delhi?", [])
    assert "information was not found in the uploaded documents" in answer.lower()

def test_llm_grounding_with_context():
    """
    Verify prompt execution and mock Gemini response.
    """
    mock_chunks = [
        {
            "chunk_id": "doc1_0",
            "document_id": "doc1",
            "filename": "novatech.txt",
            "text": "NovaTech was founded in 2018."
        }
    ]
    
    with patch("google.generativeai.GenerativeModel.generate_content") as mock_generate:
        mock_generate.return_value = MockGeminiResponse("NovaTech was founded in 2018.")
        
        with patch.object(settings, "GEMINI_API_KEY", "real-dummy-gemini-key"):
            answer = generate_grounded_answer("When was NovaTech founded?", mock_chunks)
            assert "2018" in answer
            mock_generate.assert_called_once()

# --- Integration Tests: End-to-End API RAG Flows ---

def test_rag_query_api_flow(client):
    """
    Full workflow: upload a fact sheet -> verify indexing -> query facts -> query unknown topics.
    Mocks the Gemini API endpoint to avoid network calls during tests.
    """
    # 1. Clear FAISS store
    vector_store.clear()

    # 2. Upload fact sheet
    fact_sheet = (
        "Company Name: NovaTech\n"
        "Founded: 2018\n"
        "Headquarters: Delhi\n"
        "CEO: Rahul Sharma\n"
        "Product: NovaAssist"
    ).encode("utf-8")
    
    upload_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("novatech_facts.txt", fact_sheet, "text/plain")}
    )
    assert upload_res.status_code == 201
    
    # 3. Test Query API: Grounded answer ( Delhi Headquarters ) & Refusal for unknown topics ( Japan office )
    with patch("google.generativeai.GenerativeModel.generate_content") as mock_generate:
        # Mock responses for: 1. Headquarters query, 2. Japan query
        mock_generate.side_effect = [
            MockGeminiResponse("NovaTech is headquartered in Delhi."),
            MockGeminiResponse("I'm sorry, but that information was not found in the uploaded documents.")
        ]
        
        # Grounded Query
        res = client.post(
            "/api/v1/chat/query",
            json={"question": "Where is NovaTech headquartered?"}
        )
        assert res.status_code == 200
        data = res.json()
        assert "Delhi" in data["answer"]
        assert len(data["sources"]) > 0
        assert data["sources"][0]["filename"] == "novatech_facts.txt"
        
        # Unknown Topic Query (refusal from Gemini)
        res_unknown = client.post(
            "/api/v1/chat/query",
            json={"question": "What is NovaTech's office in Japan?"}
        )
        assert res_unknown.status_code == 200
        data_unknown = res_unknown.json()
        assert "not found" in data_unknown["answer"].lower()
        # Chunks are still retrieved because of the keyword "NovaTech"
        assert len(data_unknown["sources"]) > 0
