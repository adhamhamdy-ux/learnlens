import os

from backend.app.services.access import get_owned_document
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import log_event
from app.core.security import AuthUser
from app.db.models import Document
from app.db.session import get_db
from app.schemas.summary import SummaryRequest, SummaryResponse
from app.services.summary_service import AUDIO_DIR, summarize_document
from app.services.access import get_owned_document
from app.services.access import owned_doc_ids

router = APIRouter(prefix="/summarize", tags=["Summarize"])


@router.post("", response_model=SummaryResponse)
def summarize_doc(
    payload: SummaryRequest, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    doc = get_owned_document(db, user.tenant_id, user.id, payload.doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    
    if doc.status != "ready":
        raise HTTPException(status_code=400, detail=f"Document is not ready (status={doc.status}).")

    try:
        return summarize_document(
            tenant_id=user.tenant_id,
            doc_id=payload.doc_id,
            filename=doc.filename,
            length=payload.length,
            language=payload.language,
            narrate=payload.narrate,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Summarization failed: {exc}")


@router.get("/audio/{filename}")
def get_narration_audio(
    filename: str, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    safe_name = os.path.basename(filename)
    mine = owned_doc_ids(db, user.tenant_id, user.id)
    if not any(safe_name.startswith(f"{user.tenant_id}_{d}_") for d in mine):
        log_event("forbidden", user.tenant_id, user.id,
                  {"reason": "cross_user_audio", "file": safe_name}, db=db)
        raise HTTPException(status_code=404, detail="Audio file not found.")
    path = os.path.join(AUDIO_DIR, safe_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Audio file not found.")
    return FileResponse(path, media_type="audio/mpeg", filename=safe_name)