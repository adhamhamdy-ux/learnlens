from typing import List, Dict, Any, Tuple
import fitz  # PyMuPDF
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.services.vector_store import upsert_chunks
from app.services.faiss_baseline import add_to_faiss_baseline

# ~500 tokens (~2000 chars) with ~80 token (~320 char) overlap
_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=2000,
    chunk_overlap=320,
    separators=["\n\n", "\n", ".", "؟", " ", ""],
)


def extract_and_chunk_pdf(
    file_path: str,
    tenant_id: str,
    doc_id: str,
    filename: str,
) -> Tuple[int, List[Dict[str, Any]]]:
    """
    Extract text per page with PyMuPDF and chunk while preserving page metadata.
    Raises ValueError if the PDF has no extractable text (e.g. scanned/empty).
    """
    doc = fitz.open(file_path)
    page_count = len(doc)
    chunks: List[Dict[str, Any]] = []

    for page_idx in range(page_count):
        page_num = page_idx + 1
        raw_text = doc[page_idx].get_text("text").strip()
        if not raw_text:
            continue

        for piece in _SPLITTER.split_text(raw_text):
            piece = piece.strip()
            if piece:
                chunks.append(
                    {
                        "tenant_id": tenant_id,
                        "doc_id": doc_id,
                        "filename": filename,
                        "page": page_num,
                        "text": piece,
                    }
                )

    doc.close()
    if not chunks:
        raise ValueError("No extractable text found in PDF (scanned or empty file).")

    return page_count, chunks


def ingest_pdf(file_path: str, tenant_id: str, doc_id: str, filename: str) -> int:
    """parse -> chunk -> Qdrant + FAISS baseline."""
    page_count, chunks = extract_and_chunk_pdf(file_path, tenant_id, doc_id, filename)
    upsert_chunks(chunks)
    add_to_faiss_baseline(chunks)
    return page_count
