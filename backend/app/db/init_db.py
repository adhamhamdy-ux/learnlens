import logging

from app.config import settings
from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import Tenant, User
from app.db.session import Base, SessionLocal, engine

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
                    db.add(User(id=uid, tenant_id=tid, email=email, password_hash=pw_hash, role=role))
                elif not user.password_hash.startswith("$2"):
                    user.password_hash = pw_hash  # replace the old "demo" placeholder
        db.commit()
    finally:
        db.close()