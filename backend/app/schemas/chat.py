from typing import List, Optional, Dict, Any
from pydantic import BaseModel


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    query: str
    tenant_id: str = "demo-tenant-a"
    doc_id: Optional[str] = None
    top_k: int = 5
    history: List[ChatMessage] = []


class Citation(BaseModel):
    doc_id: str
    filename: str
    page: int
    snippet: str
    score: float


class ChatResponse(BaseModel):
    answer: str
    citations: List[Citation]
    found_in_docs: bool
    metrics: Dict[str, Any] = {}
