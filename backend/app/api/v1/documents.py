import re
import os
import uuid
import datetime
import logging
import httpx
from typing import List, Dict, Any
from fastapi import APIRouter, File, UploadFile, HTTPException, status, Query
from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.core.db import get_db
from backend.app.services.extractor import extract_content
from backend.app.services.chunker import chunk_document
from backend.app.services.embeddings import EmbeddingService
from backend.app.services.vector_store import vector_store

logger = logging.getLogger(__name__)

def notify_n8n(event_name: str, document_id: str, filename: str, status_str: str, error_message: str = None) -> None:
    webhook_url = settings.N8N_WEBHOOK_URL
    if not webhook_url:
        logger.info("n8n Webhook URL is not configured. Skipping notification.")
        return
        
    payload = {
        "event": event_name,
        "document_id": document_id,
        "filename": filename,
        "status": status_str
    }
    if error_message:
        payload["error_message"] = error_message
        
    try:
        logger.info(f"Sending event '{event_name}' to n8n Webhook ({webhook_url})...")
        response = httpx.post(webhook_url, json=payload, timeout=2.0)
        logger.info(f"n8n Webhook response status code: {response.status_code}")
    except Exception as e:
        logger.warning(f"Failed to notify n8n Webhook: {str(e)}")

router = APIRouter()

# Supported file extensions and their mime types
SUPPORTED_EXTENSIONS = {"pdf", "docx", "txt"}
SUPPORTED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain"
}

# --- Pydantic Schemas for Documentation ---
class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    file_size: int
    upload_timestamp: str
    status: str
    number_of_chunks: int
    error_message: str | None = None

class UploadResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    status: str

def sanitize_filename(filename: str) -> str:
    """
    Sanitizes the filename to prevent directory traversal and remove invalid characters.
    """
    # Extract only the filename part to prevent directory traversal
    base_name = os.path.basename(filename)
    # Remove path traversal sequences (like ../ or ..\)
    base_name = re.sub(r"\.\.[/\\]", "", base_name)
    # Keep only alphanumeric characters, dots, underscores, and hyphens
    sanitized = re.sub(r"[^a-zA-Z0-9_.-]", "_", base_name)
    return sanitized

@router.post(
    "/documents/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and Process Document"
)
async def upload_document(file: UploadFile = File(...)):
    """
    Uploads a document (PDF, DOCX, or TXT), validates it, extracts text,
    chunks it, and saves metadata & chunks to MongoDB.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided."
        )

    # 1. Sanitize filename
    filename = sanitize_filename(file.filename)
    ext = filename.split(".")[-1].lower() if "." in filename else ""

    # 2. Validate Extension
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type. Supported extensions are: {', '.join(SUPPORTED_EXTENSIONS)}"
        )

    # 3. Validate Mime Type (if present)
    if file.content_type and file.content_type not in SUPPORTED_MIME_TYPES:
        # We warn and log but still allow if the extension is valid, as content_types can sometimes be misreported
        logger.warning(f"Mismatched content type '{file.content_type}' for file '{filename}' with extension '{ext}'")

    # 4. Read contents and validate size
    try:
        # Read up to max limit + 1 byte to detect overflow
        content_bytes = await file.read(settings.MAX_UPLOAD_SIZE + 1)
        if len(content_bytes) > settings.MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum size limit of {settings.MAX_UPLOAD_SIZE // (1024 * 1024)}MB."
            )
        
        if len(content_bytes) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Empty file uploaded."
            )
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.exception("Failed to read uploaded file.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while reading the file."
        )

    # 5. Initialize metadata in MongoDB
    document_id = str(uuid.uuid4())
    db = get_db()
    
    doc_metadata = {
        "document_id": document_id,
        "filename": filename,
        "file_type": ext,
        "file_size": len(content_bytes),
        "upload_timestamp": datetime.datetime.utcnow().isoformat(),
        "status": "uploaded",
        "number_of_chunks": 0,
        "error_message": None
    }
    
    db.documents.insert_one(doc_metadata)

    # 6. Extract, Clean & Chunk contents
    try:
        db.documents.update_one({"document_id": document_id}, {"$set": {"status": "processing"}})
        
        # Text extraction
        pages_data = extract_content(content_bytes, filename)
        
        # Chunking
        chunks = chunk_document(
            pages_data=pages_data,
            document_id=document_id,
            filename=filename,
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP
        )
        
        # Save chunks in separate collections
        if chunks:
            # Idempotency check: delete existing chunks for this document ID first
            db.chunks.delete_many({"document_id": document_id})
            db.chunks.insert_many(chunks)
            
            # Generate embeddings and add to vector store
            logger.info(f"Generating embeddings for {len(chunks)} chunks of document {document_id}...")
            texts = [c["text"] for c in chunks]
            embeddings = EmbeddingService.get_embeddings(texts)
            logger.info(f"Indexing chunks in FAISS vector store...")
            vector_store.add_chunks(chunks, embeddings)
            
        # Update metadata to processed
        db.documents.update_one(
            {"document_id": document_id},
            {
                "$set": {
                    "status": "processed",
                    "number_of_chunks": len(chunks)
                }
            }
        )
        
        # Notify n8n success webhook
        notify_n8n(
            event_name="document_processed",
            document_id=document_id,
            filename=filename,
            status_str="processed"
        )
        
        return {
            "document_id": document_id,
            "filename": filename,
            "file_type": ext,
            "status": "processed"
        }

    except Exception as e:
        logger.exception(f"Error processing document {document_id}")
        error_msg = str(e)
        
        # Update document state to failed
        db.documents.update_one(
            {"document_id": document_id},
            {
                "$set": {
                    "status": "failed",
                    "error_message": error_msg
                }
            }
        )
        
        # Notify n8n failure webhook (omit deep stack traces for security)
        notify_n8n(
            event_name="document_processed",
            document_id=document_id,
            filename=filename,
            status_str="failed",
            error_message=f"Extraction or processing failed: {error_msg}"
        )
        
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document processing failed: {error_msg}"
        )

@router.get(
    "/documents",
    response_model=List[DocumentResponse],
    summary="Get All Documents"
)
def get_documents():
    """
    Returns list of metadata for all documents. Does not include raw chunk content.
    """
    db = get_db()
    docs = list(db.documents.find({}, {"_id": 0}))
    return docs

@router.get(
    "/documents/{document_id}",
    response_model=DocumentResponse,
    summary="Get Document Details"
)
def get_document(document_id: str):
    """
    Returns the metadata of a specific document.
    """
    db = get_db()
    doc = db.documents.find_one({"document_id": document_id}, {"_id": 0})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found."
        )
    return doc

@router.delete(
    "/documents/{document_id}",
    summary="Delete Document"
)
def delete_document(document_id: str):
    """
    Deletes metadata, chunks, and FAISS index vectors associated with the document.
    """
    db = get_db()
    
    # 1. Fetch document metadata to ensure it exists
    doc = db.documents.find_one({"document_id": document_id})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found."
        )
        
    filename = doc.get("filename", "unknown")
    logger.info(f"Initiating deletion for document {document_id} ({filename})...")
    
    try:
        # 2. Remove vectors and metadata from FAISS index
        vector_store.remove_document(document_id)
        
        # 3. Delete chunks from MongoDB
        chunks_deleted = db.chunks.delete_many({"document_id": document_id})
        logger.info(f"Deleted {chunks_deleted.deleted_count} chunks from MongoDB for document {document_id}.")
        
        # 4. Delete document metadata from MongoDB
        db.documents.delete_one({"document_id": document_id})
        
        # 5. Delete uploads file from disk
        file_path = os.path.join(settings.UPLOAD_DIR, filename)
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"Removed file {file_path} from disk.")
            except Exception as fe:
                logger.warning(f"Could not remove file {file_path} from disk: {str(fe)}")
                
        # 6. Notify n8n Webhook of deletion event
        notify_n8n(
            event_name="document_deleted",
            document_id=document_id,
            filename=filename,
            status_str="deleted"
        )
        
        return {
            "success": True,
            "message": f"Document {filename} was successfully deleted."
        }
    except Exception as e:
        logger.exception(f"Failed to delete document {document_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}"
        )
