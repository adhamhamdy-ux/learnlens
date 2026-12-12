from app.core.injection_guard import guard_query
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.api.deps import get_current_user
from app.core.injection_guard import guard_query
from app.core.security import AuthUser
from app.db.session import get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.rag_service import answer_with_rag
from app.db.models import Review

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
def chat_with_docs( payload: ChatRequest, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):    
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    guard_query(payload.query, user.tenant_id, user.id, db)
    try:
         return answer_with_rag(
            query=payload.query,
            tenant_id=user.tenant_id,
            db=db,
            doc_id=payload.doc_id,
            top_k=min(max(payload.top_k, 1), 20),
            history=payload.history,
            user_id=user.id,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Chat failed: {exc}")


@router.get("/history")
def chat_history(limit: int = 50, user: AuthUser = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    rows = (db.query(Review)
              .filter(Review.tenant_id == user.tenant_id, Review.user_id == user.id)
              .order_by(Review.created_at.desc()).limit(min(limit, 200)).all())
    out = []
    for r in reversed(rows):
        out.append({"role": "user", "content": r.query})
        out.append({"role": "assistant", "content": r.answer, "citations": [
            {"filename": c["filename"], "page": c["page"], "snippet": c["text"], "score": 0.0}
            for c in (r.contexts or [])
        ]})
    return out        
