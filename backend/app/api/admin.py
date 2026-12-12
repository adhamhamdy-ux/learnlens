from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.security import AuthUser
from app.db.models import AuditLog, Document, EvaluationRun, Quiz, Review
from app.db.session import get_db
from app.schemas.admin import AuditOut, EvaluationRunOut, OverviewOut, RateRequest, ReviewOut

# Every route needs the admin role; tenant always comes from the token.
router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


@router.get("/overview", response_model=OverviewOut)
def overview(admin: AuthUser = Depends(require_admin), db: Session = Depends(get_db)):
    tenant_id, user_id = admin.tenant_id, admin.id

    # Documents owned by this user only
    status_rows = (
        db.query(Document.status, func.count(Document.id))
        .filter(Document.tenant_id == tenant_id, Document.owner_id == user_id)
        .group_by(Document.status)
        .all()
    )
    docs_by_status = {s: c for s, c in status_rows}

    # Quizzes have no user column, so scope them through the user's own documents
    my_doc_ids = db.query(Document.id).filter(
        Document.tenant_id == tenant_id, Document.owner_id == user_id
    )
    quiz_filter = (Quiz.tenant_id == tenant_id, Quiz.doc_id.in_(my_doc_ids))
    quizzes = db.query(func.count(Quiz.id)).filter(*quiz_filter).scalar() or 0
    avg_quiz = (
        db.query(func.avg(Quiz.score))
        .filter(*quiz_filter, Quiz.score.isnot(None))
        .scalar()
    )

    # Chat answers and ratings by this user only
    review_filter = (Review.tenant_id == tenant_id, Review.user_id == user_id)
    traces = db.query(func.count(Review.id)).filter(*review_filter).scalar() or 0
    rated = (
        db.query(func.count(Review.id))
        .filter(*review_filter, Review.rating.isnot(None))
        .scalar()
        or 0
    )
    avg_rating = (
        db.query(func.avg(Review.rating))
        .filter(*review_filter, Review.rating.isnot(None))
        .scalar()
    )
    dist_rows = (
        db.query(Review.rating, func.count(Review.id))
        .filter(*review_filter, Review.rating.isnot(None))
        .group_by(Review.rating)
        .all()
    )
    distribution = {i: 0 for i in range(1, 6)}
    for r, c in dist_rows:
        distribution[int(r)] = c

    # Security events caused by this user only
    events = (
        db.query(func.count(AuditLog.id))
        .filter(AuditLog.tenant_id == tenant_id, AuditLog.user_id == user_id)
        .scalar()
        or 0
    )

    return OverviewOut(
        documents=sum(docs_by_status.values()),
        docs_by_status=docs_by_status,
        quizzes=quizzes,
        avg_quiz_score=round(float(avg_quiz), 1) if avg_quiz is not None else None,
        chat_traces=traces,
        rated_answers=rated,
        avg_rating=round(float(avg_rating), 2) if avg_rating is not None else None,
        rating_distribution=distribution,
        security_events=events,
    )

@router.get("/reviews", response_model=List[ReviewOut])
def list_reviews(
    unrated_only: bool = False,
    limit: int = 50,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Review).filter(Review.tenant_id == admin.tenant_id,Review.user_id == admin.id)
    if unrated_only:
        q = q.filter(Review.rating.is_(None))
    return q.order_by(Review.created_at.desc()).limit(min(limit, 200)).all()


@router.post("/reviews/{review_id}/rate", response_model=ReviewOut)
def rate_review(
    review_id: str,
    payload: RateRequest,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    review = (
        db.query(Review)
        .filter(Review.id == review_id, Review.tenant_id == admin.tenant_id,Review.user_id == admin.id)
        .first()
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review not found for this tenant.")
    review.rating = payload.rating
    review.comment = payload.comment
    db.commit()
    db.refresh(review)
    return review


@router.get("/audit", response_model=List[AuditOut])
def audit_log(
    limit: int = 100, admin: AuthUser = Depends(require_admin), db: Session = Depends(get_db)
):
    return (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == admin.tenant_id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 500))
        .all()
    )


@router.get("/evaluations", response_model=List[EvaluationRunOut])
def evaluations(limit: int = 20, db: Session = Depends(get_db)):
    # Evaluation runs are system-wide (not tenant data), visible to any tenant admin.
    return (
        db.query(EvaluationRun)
        .order_by(EvaluationRun.created_at.desc())
        .limit(min(limit, 100))
        .all()
    )
