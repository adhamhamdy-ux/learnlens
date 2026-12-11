from typing import List, Optional
from sqlalchemy.orm import Session
from app.db.models import Document


def owned_doc_ids(db: Session, tenant_id: str, user_id: str) -> List[str]:
    rows = db.query(Document.id).filter(
        Document.tenant_id == tenant_id, Document.owner_id == user_id
    ).all()
    return [r[0] for r in rows]


def get_owned_document(db: Session, tenant_id: str, user_id: str, doc_id: str) -> Optional[Document]:
    return db.query(Document).filter(
        Document.id == doc_id, Document.tenant_id == tenant_id, Document.owner_id == user_id
    ).first()