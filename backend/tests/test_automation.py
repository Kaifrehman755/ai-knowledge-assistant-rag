import pytest
from unittest.mock import patch, MagicMock
from backend.app.core.config import settings
from backend.app.services.embeddings import EmbeddingService
from backend.app.services.vector_store import vector_store
from backend.app.api.v1.documents import notify_n8n

class MockResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code

def test_faiss_idempotency():
    """
    Verify that FAISSVectorStore remove_document deletes old chunks
    and prevents duplicates when add_chunks is retried for the same document.
    """
    vector_store.clear()
    
    doc_id = "test_idempotent_doc"
    chunks_first = [
        {
            "chunk_id": "test_chunk_0",
            "document_id": doc_id,
            "filename": "test.txt",
            "file_type": "txt",
            "text": "Chunk version 1 text",
            "page_number": 1
        }
    ]
    emb_first = [EmbeddingService.get_embedding(c["text"]) for c in chunks_first]
    
    # 1. Add first time
    vector_store.add_chunks(chunks_first, emb_first)
    initial_total = vector_store.index.ntotal
    assert initial_total == 1
    assert vector_store.metadata[0]["text"] == "Chunk version 1 text"
    
    # 2. Add second time (retry simulation) with new text
    chunks_second = [
        {
            "chunk_id": "test_chunk_0",
            "document_id": doc_id,
            "filename": "test.txt",
            "file_type": "txt",
            "text": "Chunk version 2 updated text",
            "page_number": 1
        }
    ]
    emb_second = [EmbeddingService.get_embedding(c["text"]) for c in chunks_second]
    
    vector_store.add_chunks(chunks_second, emb_second)
    
    # Assert total index count is STILL 1 (not 2!), indicating the duplicate was deleted
    assert vector_store.index.ntotal == 1
    # Assert metadata has been updated to the new text
    assert len(vector_store.metadata) == 1
    assert vector_store.metadata[0]["text"] == "Chunk version 2 updated text"


@patch("backend.app.api.v1.documents.httpx.post")
def test_n8n_webhook_success_notification(mock_post):
    """
    Verify that notify_n8n sends a POST request with the correct payload
    when N8N_WEBHOOK_URL is configured.
    """
    mock_post.return_value = MockResponse(200)
    
    with patch.object(settings, "N8N_WEBHOOK_URL", "http://mock-n8n:5678/webhook/test"):
        notify_n8n(
            event_name="document_processed",
            document_id="test_doc_123",
            filename="my_file.pdf",
            status_str="processed"
        )
        
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert args[0] == "http://mock-n8n:5678/webhook/test"
        payload = kwargs["json"]
        assert payload["event"] == "document_processed"
        assert payload["document_id"] == "test_doc_123"
        assert payload["filename"] == "my_file.pdf"
        assert payload["status"] == "processed"
        assert "error_message" not in payload


@patch("backend.app.api.v1.documents.httpx.post")
def test_n8n_webhook_failure_notification(mock_post):
    """
    Verify that notify_n8n sends a POST with error_message on failure.
    """
    mock_post.return_value = MockResponse(200)
    
    with patch.object(settings, "N8N_WEBHOOK_URL", "http://mock-n8n:5678/webhook/test"):
        notify_n8n(
            event_name="document_processed",
            document_id="test_doc_456",
            filename="error_file.txt",
            status_str="failed",
            error_message="Mime validation failed"
        )
        
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        payload = kwargs["json"]
        assert payload["status"] == "failed"
        assert payload["error_message"] == "Mime validation failed"


def test_n8n_webhook_skipped_when_empty_url():
    """
    Verify that notify_n8n skips posting if N8N_WEBHOOK_URL is not set.
    """
    with patch("backend.app.api.v1.documents.httpx.post") as mock_post:
        with patch.object(settings, "N8N_WEBHOOK_URL", ""):
            notify_n8n(
                event_name="document_processed",
                document_id="test_doc_123",
                filename="my_file.pdf",
                status_str="processed"
            )
            mock_post.assert_not_called()
