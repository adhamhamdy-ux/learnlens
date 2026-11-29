from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: str
    tenant_id: str
    filename: str
    status: str
    page_count: int
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SearchRequest(BaseModel):
    query: str
    tenant_id: str = "demo-tenant-a"
    doc_id: Optional[str] = None
    top_k: int = 5


class SearchHit(BaseModel):
    doc_id: str
    filename: str
    page: int
    snippet: str
    score: float


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]
