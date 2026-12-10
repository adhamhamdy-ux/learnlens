import os
import uuid
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.core.security import AuthUser
from app.db.models import Document
from app.db.session import get_db
from app.schemas.document import DocumentOut
from app.services.ingestion import ingest_pdf

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    file: UploadFile = File(...),
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant_id = user.tenant_id  # always from the token, never from the client
    safe_name = os.path.basename(file.filename or "")
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB.")

    doc_id = str(uuid.uuid4())
    tenant_dir = os.path.join(settings.STORAGE_DIR, "uploads", tenant_id)
    os.makedirs(tenant_dir, exist_ok=True)
    file_path = os.path.join(tenant_dir, f"{doc_id}_{safe_name}")
    with open(file_path, "wb") as f:
        f.write(content)

    doc = Document(id=doc_id, tenant_id=tenant_id, filename=safe_name,
                   file_path=file_path, status="processing")
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        doc.page_count = ingest_pdf(file_path, tenant_id, doc_id, safe_name)
        doc.status = "ready"
    except Exception as exc:
        doc.status = "error"
        doc.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=f"Ingestion failed: {exc}")

    db.commit()
    db.refresh(doc)
    return doc


@router.get("", response_model=List[DocumentOut])
def list_documents(user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Document)
        .filter(Document.tenant_id == user.tenant_id)
        .order_by(Document.created_at.desc())
        .all()
    )