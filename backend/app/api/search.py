from fastapi import APIRouter, HTTPException,Depends
from app.api.deps import get_current_user
from app.schemas.document import SearchRequest, SearchResponse, SearchHit
from app.services.vector_store import hybrid_search
from app.core.security import AuthUser
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.services.access import owned_doc_ids


router = APIRouter(prefix="/search", tags=["Search"])


@router.post("", response_model=SearchResponse)
def search_documents(payload: SearchRequest, user: AuthUser = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    hits = hybrid_search(
        query=payload.query,
        tenant_id=user.tenant_id,
        doc_id=payload.doc_id,
        top_k=payload.top_k,
        doc_ids=owned_doc_ids(db, user.tenant_id, user.id),
    )
    return SearchResponse(
        query=payload.query,
        hits=[SearchHit(**h) for h in hits],
    )
