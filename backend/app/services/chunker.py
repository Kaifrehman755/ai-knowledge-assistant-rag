import re
from typing import List, Dict, Any

def split_text_into_chunks(
    text: str, 
    chunk_size: int = 500, 
    chunk_overlap: int = 50
) -> List[str]:
    """
    Splits a single block of text into chunks, trying to preserve sentence boundaries.
    Uses a sliding window approach with sentence awareness.
    """
    if not text:
        return []
        
    # Split text into sentences using simple regex
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks = []
    
    current_chunk_sentences = []
    current_chunk_len = 0
    
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
            
        sentence_len = len(sentence)
        
        # Handle cases where a single sentence is larger than the chunk size
        if sentence_len > chunk_size:
            # First, if we have content in the current chunk, save it
            if current_chunk_sentences:
                chunks.append(" ".join(current_chunk_sentences))
                current_chunk_sentences = []
                current_chunk_len = 0
            
            # Split the oversized sentence into sub-chunks by characters
            start = 0
            while start < sentence_len:
                end = min(start + chunk_size, sentence_len)
                chunks.append(sentence[start:end])
                start += (chunk_size - chunk_overlap)
            continue
            
        # Check if adding this sentence exceeds the limit
        if current_chunk_len + sentence_len + (1 if current_chunk_sentences else 0) > chunk_size:
            # Save the current chunk
            chunks.append(" ".join(current_chunk_sentences))
            
            # Implement overlap: backtrack sentences to fill overlap size
            overlap_sentences = []
            overlap_len = 0
            for prev_sentence in reversed(current_chunk_sentences):
                prev_len = len(prev_sentence)
                if overlap_len + prev_len + (1 if overlap_sentences else 0) <= chunk_overlap:
                    overlap_sentences.insert(0, prev_sentence)
                    overlap_len += prev_len + 1
                else:
                    break
                    
            current_chunk_sentences = overlap_sentences
            current_chunk_len = overlap_len
            
        # Add sentence to current chunk
        current_chunk_sentences.append(sentence)
        current_chunk_len += sentence_len + (1 if len(current_chunk_sentences) > 1 else 0)
        
    if current_chunk_sentences:
        chunks.append(" ".join(current_chunk_sentences))
        
    return chunks

def chunk_document(
    pages_data: List[Dict[str, Any]], 
    document_id: str, 
    filename: str,
    chunk_size: int = 500,
    chunk_overlap: int = 50
) -> List[Dict[str, Any]]:
    """
    Processes all pages of a document and splits them into metadata-tagged chunks.
    """
    file_type = filename.split(".")[-1].lower()
    all_chunks = []
    chunk_idx = 0
    
    for page in pages_data:
        page_text = page["text"]
        page_num = page["page_number"]
        
        # Split page text into chunks
        page_chunks = split_text_into_chunks(page_text, chunk_size, chunk_overlap)
        
        for chunk_text in page_chunks:
            all_chunks.append({
                "chunk_id": f"{document_id}_{chunk_idx}",
                "document_id": document_id,
                "filename": filename,
                "file_type": file_type,
                "text": chunk_text,
                "page_number": page_num
            })
            chunk_idx += 1
            
    return all_chunks
