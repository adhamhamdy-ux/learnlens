import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.models import Document
from app.db.session import get_db
from app.schemas.summary import SummaryRequest, SummaryResponse
from app.services.summary_service import AUDIO_DIR, summarize_document

router = APIRouter(prefix="/summarize", tags=["Summarize"])


@router.post("", response_model=SummaryResponse)
def summarize_doc(payload: SummaryRequest, db: Session = Depends(get_db)):
    doc = (
        db.query(Document)
        .filter(Document.id == payload.doc_id, Document.tenant_id == payload.tenant_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found for this tenant.")
    if doc.status != "ready":
        raise HTTPException(status_code=400, detail=f"Document is not ready (status={doc.status}).")

    try:
        return summarize_document(
            tenant_id=payload.tenant_id,
            doc_id=payload.doc_id,
            filename=doc.filename,
            length=payload.length,
            language=payload.language,
            narrate=payload.narrate,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Summarization failed: {exc}")


@router.get("/audio/{filename}")
def get_narration_audio(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join(AUDIO_DIR, safe_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Audio file not found.")
    return FileResponse(path, media_type="audio/mpeg", filename=safe_name)
