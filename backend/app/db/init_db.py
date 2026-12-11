import logging

from app.config import settings
from app.core.security import hash_password,verify_password
from app.db import models  # noqa: F401
from app.db.models import Tenant, User
from app.db.session import Base, SessionLocal, engine
from sqlalchemy import inspect, text

logger = logging.getLogger("learnlens.db")

DEMO_USERS = [
    # id, tenant, email, role
    ("demo-user-a", "demo-tenant-a", "student_a@learnlens.local", "admin"),
    ("demo-member-a", "demo-tenant-a", "member_a@learnlens.local", "member"),
    ("demo-user-b", "demo-tenant-b", "student_b@learnlens.local", "admin"),
    ("demo-member-b", "demo-tenant-b", "member_b@learnlens.local", "member"),
]


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for tid, name in [("demo-tenant-a", "Tenant A"), ("demo-tenant-b", "Tenant B")]:
            if not db.query(Tenant).filter(Tenant.id == tid).first():
                db.add(Tenant(id=tid, name=name))
        db.flush()

        if not settings.DEMO_PASSWORD:
            logger.warning("DEMO_PASSWORD not set: demo users were not seeded.")
        else:
            pw_hash = hash_password(settings.DEMO_PASSWORD)
            for uid, tid, email, role in DEMO_USERS:
                user = db.query(User).filter(User.id == uid).first()
                if not user:
                    db.add(User(id=uid, tenant_id=tid, email=email,
                                password_hash=pw_hash, role=role))
                elif not verify_password(settings.DEMO_PASSWORD, user.password_hash):
                    user.password_hash = pw_hash
        db.commit()
    finally:
        db.close()
    _migrate()



def _migrate():
    cols = [c["name"] for c in inspect(engine).get_columns("documents")]
    with engine.begin() as conn:
        if "owner_id" not in cols:
            conn.execute(text("ALTER TABLE documents ADD COLUMN owner_id VARCHAR"))
        conn.execute(text(
            "UPDATE documents SET owner_id = ("
            " SELECT u.id FROM users u WHERE u.tenant_id = documents.tenant_id"
            " AND u.role = 'admin' ORDER BY u.created_at LIMIT 1)"
            " WHERE owner_id IS NULL"
        ))        