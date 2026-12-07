from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class OverviewOut(BaseModel):
    documents: int
    docs_by_status: Dict[str, int]
    quizzes: int
    avg_quiz_score: Optional[float] = None
    chat_traces: int
    rated_answers: int
    avg_rating: Optional[float] = None
    rating_distribution: Dict[int, int]
    security_events: int


class ReviewOut(BaseModel):
    id: str
    query: str
    answer: str
    contexts: Optional[List[Dict[str, Any]]] = None
    rating: Optional[int] = None
    comment: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RateRequest(BaseModel):
    tenant_id: str = "demo-tenant-a"
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = None


class AuditOut(BaseModel):
    id: str
    user_id: Optional[str] = None
    event_type: str
    details: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class EvaluationRunOut(BaseModel):
    id: str
    metrics_json: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True