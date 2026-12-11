from app.core.injection_guard import guard_query
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.injection_guard import guard_query
from app.core.security import AuthUser
from app.db.session import get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.rag_service import answer_with_rag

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
