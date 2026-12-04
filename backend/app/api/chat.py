from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.rag_service import answer_with_rag

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
def chat_with_docs(payload: ChatRequest, db: Session = Depends(get_db)):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    user_id = "demo-user-b" if payload.tenant_id == "demo-tenant-b" else "demo-user-a"
    try:
        return answer_with_rag(
            query=payload.query,
            tenant_id=payload.tenant_id,
            db=db,
            doc_id=payload.doc_id,
            top_k=payload.top_k,
            history=payload.history,
            user_id=user_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Chat failed: {exc}")
