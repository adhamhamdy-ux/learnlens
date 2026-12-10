from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import AuthUser
from app.db.models import Document
from app.db.session import get_db
from app.schemas.quiz import QuizGenerateRequest, QuizOut, QuizSubmitRequest, QuizSubmitResponse
from app.services.quiz_service import generate_quiz, grade_quiz

router = APIRouter(prefix="/quiz", tags=["Quiz"])


@router.post("/generate", response_model=QuizOut)
def create_quiz(
    payload: QuizGenerateRequest, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    doc = (
        db.query(Document)
        .filter(Document.id == payload.doc_id, Document.tenant_id == user.tenant_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found for this tenant.")
    if doc.status != "ready":
        raise HTTPException(status_code=400, detail=f"Document is not ready (status={doc.status}).")

    try:
        return generate_quiz(
            db=db,
            tenant_id=user.tenant_id,
            doc_id=payload.doc_id,
            num_questions=payload.num_questions,
            difficulty=payload.difficulty,
            language=payload.language,
            page_start=payload.page_start,
            page_end=payload.page_end,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Quiz generation failed: {exc}")


@router.post("/submit", response_model=QuizSubmitResponse)
def submit_quiz(
    payload: QuizSubmitRequest, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    try:
        return grade_quiz(db=db, tenant_id=user.tenant_id,
                          quiz_id=payload.quiz_id, answers=payload.answers)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Quiz grading failed: {exc}")