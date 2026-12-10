import logging
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.db.models import AuditLog
from app.db.session import SessionLocal

logger = logging.getLogger("learnlens.audit")


def log_event(
    event_type: str,
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    db: Optional[Session] = None,
) -> None:
    """Write a security event. Never raises: auditing must not break a request."""
    session = db or SessionLocal()
    try:
        session.add(
            AuditLog(event_type=event_type, tenant_id=tenant_id, user_id=user_id, details=details)
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("Could not write audit event %s", event_type)
    finally:
        if db is None:
            session.close()