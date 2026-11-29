from fastapi import APIRouter, HTTPException
from app.schemas.document import SearchRequest, SearchResponse, SearchHit
from app.services.vector_store import hybrid_search

router = APIRouter(prefix="/search", tags=["Search"])


@router.post("", response_model=SearchResponse)
def search_documents(payload: SearchRequest):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    hits = hybrid_search(
        query=payload.query,
        tenant_id=payload.tenant_id,
        doc_id=payload.doc_id,
        top_k=payload.top_k,
    )
    return SearchResponse(
        query=payload.query,
        hits=[SearchHit(**h) for h in hits],
    )
