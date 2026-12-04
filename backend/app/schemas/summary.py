from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SummaryRequest(BaseModel):
    doc_id: str
    tenant_id: str = "demo-tenant-a"
    length: str = "medium"  # short | medium | detailed
    language: str = "en"  # en | ar
    narrate: bool = False


class SummaryResult(BaseModel):
    overview: str = Field(..., description="Concise overview of the document")
    key_points: List[str] = Field(..., description="Bullet points of key takeaways")
    page_references: List[str] = Field(..., description="Important topics mapped to page numbers, e.g. 'Topic (p. 3)'")


class SummaryResponse(BaseModel):
    doc_id: str
    filename: str
    language: str
    length: str
    summary: SummaryResult
    audio_url: Optional[str] = None
    cached: bool = False
    metrics: Dict[str, Any] = {}
