import os
import uuid
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Document
from app.db.session import get_db
from app.schemas.document import DocumentOut
from app.services.ingestion import ingest_pdf

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    file: UploadFile = File(...),
    tenant_id: str = Form("demo-tenant-a"),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    doc_id = str(uuid.uuid4())
    tenant_dir = os.path.join(settings.STORAGE_DIR, "uploads", tenant_id)
    os.makedirs(tenant_dir, exist_ok=True)
    file_path = os.path.join(tenant_dir, f"{doc_id}_{file.filename}")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    with open(file_path, "wb") as f:
        f.write(content)

    doc = Document(
        id=doc_id,
        tenant_id=tenant_id,
        filename=file.filename,
        file_path=file_path,
        status="processing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        page_count = ingest_pdf(file_path, tenant_id, doc_id, file.filename)
        doc.status = "ready"
        doc.page_count = page_count
    except Exception as exc:
        doc.status = "error"
        doc.error_message = str(exc)
        db.commit()
        db.refresh(doc)
        raise HTTPException(status_code=400, detail=f"Ingestion failed: {exc}")

    db.commit()
    db.refresh(doc)
    return doc


@router.get("", response_model=List[DocumentOut])
def list_documents(
    tenant_id: str = "demo-tenant-a",
    db: Session = Depends(get_db),
):
    return (
        db.query(Document)
        .filter(Document.tenant_id == tenant_id)
        .order_by(Document.created_at.desc())
        .all()
    )
