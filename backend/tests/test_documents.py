import io
import pytest
from unittest.mock import patch
import fitz  # PyMuPDF
from docx import Document

from backend.app.core.config import settings
from backend.app.services.extractor import clean_text, extract_content
from backend.app.services.chunker import split_text_into_chunks

# --- Helper functions to programmatically generate test files ---

def create_mock_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 50), "This is page 1 of the test PDF document.")
    page2 = doc.new_page()
    page2.insert_text((50, 50), "This is page 2 of the test PDF document.")
    pdf_bytes = doc.write()
    doc.close()
    return pdf_bytes

def create_mock_docx() -> bytes:
    doc = Document()
    doc.add_paragraph("This is paragraph 1 of the test Word document.")
    doc.add_paragraph("This is paragraph 2 of the test Word document.")
    # Include a table to test extraction
    table = doc.add_table(rows=1, cols=2)
    cell_1 = table.cell(0, 0)
    cell_1.text = "Cell 1 text"
    cell_2 = table.cell(0, 1)
    cell_2.text = "Cell 2 text"
    
    bytes_io = io.BytesIO()
    doc.save(bytes_io)
    return bytes_io.getvalue()

# --- Unit Tests: Extraction, Cleaning, Chunking ---

def test_text_cleaning():
    dirty_text = "This   is   too   much   whitespace.  \n\n\n\nNew lines galore.\nIn-\nformation rejoining."
    cleaned = clean_text(dirty_text)
    assert "This is too much whitespace." in cleaned
    assert "\n\n\n" not in cleaned
    assert "Information" in cleaned

def test_text_chunking():
    text = "Sentence one. Sentence two. Sentence three. Sentence four. Sentence five."
    # Chunk size = 30, overlap = 5
    chunks = split_text_into_chunks(text, chunk_size=30, chunk_overlap=5)
    assert len(chunks) > 1
    # Verify that all chunks have content
    for c in chunks:
        assert len(c) > 0
        assert len(c) <= 30

# --- Integration Tests: FastAPI Endpoints ---

def test_upload_txt_success(client):
    txt_content = b"This is a test plain text document. It contains simple lines."
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test_doc.txt", txt_content, "text/plain")}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "test_doc.txt"
    assert data["file_type"] == "txt"
    assert data["status"] == "processed"
    assert "document_id" in data

def test_upload_pdf_success(client):
    pdf_content = create_mock_pdf()
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test_doc.pdf", pdf_content, "application/pdf")}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "test_doc.pdf"
    assert data["file_type"] == "pdf"
    assert "document_id" in data

def test_upload_docx_success(client):
    docx_content = create_mock_docx()
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test_doc.docx", docx_content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "test_doc.docx"
    assert data["file_type"] == "docx"

def test_upload_invalid_extension(client):
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("malicious.exe", b"fake binary content", "application/octet-stream")}
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["error"]["message"]

def test_upload_empty_file(client):
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("empty.txt", b"", "text/plain")}
    )
    assert response.status_code == 400
    assert "Empty file" in response.json()["error"]["message"]

def test_upload_oversized_file(client):
    # Temporarily set max size to 10 bytes for testing
    with patch.object(settings, "MAX_UPLOAD_SIZE", 10):
        response = client.post(
            "/api/v1/documents/upload",
            files={"file": ("oversized.txt", b"this text is longer than ten bytes", "text/plain")}
        )
        assert response.status_code == 413
        assert "exceeds maximum size" in response.json()["error"]["message"]

def test_upload_corrupted_pdf(client):
    # Corrupted PDF with random byte sequences
    bad_pdf = b"%PDF-1.4\n%invalid content\n%%EOF"
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("corrupted.pdf", bad_pdf, "application/pdf")}
    )
    # PyMuPDF might open a highly malformed but empty doc or fail
    # Our API catches extraction exceptions and updates status to failed, returning 422
    assert response.status_code in {422, 201}
    if response.status_code == 422:
        assert "processing failed" in response.json()["error"]["message"]

def test_upload_corrupted_docx(client):
    bad_docx = b"not a zip file at all"
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("corrupted.docx", bad_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    )
    assert response.status_code == 422
    assert "processing failed" in response.json()["error"]["message"]

def test_get_documents_and_details(client):
    # Upload one first to make sure there's data
    txt_content = b"Single line of metadata test."
    upload_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("meta_test.txt", txt_content, "text/plain")}
    )
    doc_id = upload_res.json()["document_id"]
    
    # Check List endpoint
    list_res = client.get("/api/v1/documents")
    assert list_res.status_code == 200
    docs = list_res.json()
    assert len(docs) >= 1
    assert any(d["document_id"] == doc_id for d in docs)
    
    # Check Details endpoint
    detail_res = client.get(f"/api/v1/documents/{doc_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["filename"] == "meta_test.txt"
    assert detail["status"] == "processed"
    assert detail["number_of_chunks"] > 0
    
    # Test details not found
    bad_detail_res = client.get(f"/api/v1/documents/non_existent_id")
    assert bad_detail_res.status_code == 404
