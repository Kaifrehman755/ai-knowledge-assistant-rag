import io
import re
import fitz  # PyMuPDF
from docx import Document
from typing import List, Dict, Any

def clean_text(text: str) -> str:
    """
    Cleans extracted text to remove excessive whitespace, blank lines,
    and common extraction artifacts while preserving content structure.
    """
    if not text:
        return ""

    # Replace multiple spaces with a single space
    text = re.sub(r"[ \t]+", " ", text)

    # Standardize line endings to \n
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Rejoin words split with hyphens at the end of a line (e.g. "in-\nformation" -> "information")
    text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)

    # Replace 3 or more consecutive newlines with exactly two newlines (limit consecutive blank lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Strip whitespace from each line
    lines = [line.strip() for line in text.split("\n")]
    
    # Reassemble text
    text = "\n".join(lines)

    # Strip leading and trailing whitespace
    return text.strip()

def extract_pdf(file_bytes: bytes) -> List[Dict[str, Any]]:
    """
    Extracts text page-by-page from a PDF byte stream.
    """
    pages_data = []
    # Open PDF from memory stream
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    
    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        text = page.get_text("text")
        cleaned = clean_text(text)
        if cleaned:
            pages_data.append({
                "text": cleaned,
                "page_number": page_num + 1
            })
            
    doc.close()
    return pages_data

def extract_docx(file_bytes: bytes) -> List[Dict[str, Any]]:
    """
    Extracts text from a Word document (.docx) byte stream.
    """
    doc = Document(io.BytesIO(file_bytes))
    paragraphs_text = []
    
    # Extract text from paragraphs
    for p in doc.paragraphs:
        if p.text.strip():
            paragraphs_text.append(p.text)
            
    # Extract text from tables if any
    for table in doc.tables:
        for row in table.rows:
            row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_text:
                paragraphs_text.append(" | ".join(row_text))

    full_text = "\n\n".join(paragraphs_text)
    cleaned = clean_text(full_text)
    
    # Return as single logical page since DOCX has no fixed page boundaries
    return [{"text": cleaned, "page_number": 1}] if cleaned else []

def extract_txt(file_bytes: bytes) -> List[Dict[str, Any]]:
    """
    Safely decodes text files trying common encodings.
    """
    encodings = ["utf-8", "latin-1", "cp1252", "utf-16"]
    decoded_text = ""
    
    for encoding in encodings:
        try:
            decoded_text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        # Final fallback replacing invalid characters
        decoded_text = file_bytes.decode("utf-8", errors="replace")

    cleaned = clean_text(decoded_text)
    return [{"text": cleaned, "page_number": 1}] if cleaned else []

def extract_content(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """
    Selects the appropriate extractor based on the file extension.
    Raises ValueError if extension is unsupported or file is corrupted.
    """
    ext = filename.split(".")[-1].lower()
    
    try:
        if ext == "pdf":
            return extract_pdf(file_bytes)
        elif ext == "docx":
            return extract_docx(file_bytes)
        elif ext == "txt":
            return extract_txt(file_bytes)
        else:
            raise ValueError(f"Unsupported file extension: {ext}")
    except Exception as e:
        if isinstance(e, ValueError):
            raise e
        # Wrap library decoding exceptions to raise safe extraction errors
        raise ValueError(f"Failed to extract text from .{ext} file: {str(e)}")
