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

import glob
import logging
from app.core.audit import log_event
from app.db.models import Document, Quiz
from app.services.access import get_owned_document
from app.services.faiss_baseline import remove_from_faiss_baseline
from app.services.summary_service import AUDIO_DIR, SUMMARY_DIR
from app.services.vector_store import delete_document_vectors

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

    doc = Document(id=doc_id, tenant_id=tenant_id, owner_id=user.id, filename=safe_name,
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
        .filter(Document.tenant_id == user.tenant_id,Document.owner_id == user.id)
        .order_by(Document.created_at.desc())
        .all()
    )

@router.delete("/{doc_id}")
def delete_document(doc_id: str, user: AuthUser = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    doc = get_owned_document(db, user.tenant_id, user.id, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    # 1) vectors first: if this fails, nothing else is touched and the user can retry
    try:
        delete_document_vectors(user.tenant_id, doc_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not remove indexed data: {exc}")

    # 2) database rows (quizzes reference the document, so they go first)
    file_path = doc.file_path
    db.query(Quiz).filter(Quiz.doc_id == doc_id, Quiz.tenant_id == user.tenant_id).delete()
    db.delete(doc)
    db.commit()

    # 3) best-effort cleanup of files and the baseline
    try:
        remove_from_faiss_baseline(doc_id)
    except Exception:
        logging.getLogger("learnlens.docs").exception("FAISS cleanup failed for %s", doc_id)
    paths = [file_path]
    for d in (SUMMARY_DIR, AUDIO_DIR):
        paths += glob.glob(os.path.join(d, f"{user.tenant_id}_{doc_id}_*"))
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass

    log_event("document_deleted", user.tenant_id, user.id,
              {"doc_id": doc_id, "filename": doc.filename}, db=db)
    return {"deleted": doc_id}