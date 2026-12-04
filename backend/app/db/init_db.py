from app.db.session import Base, engine, SessionLocal
from app.db import models  # noqa: F401
from app.db.models import Tenant, User


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # Seed default demo tenants and placeholder users (auth added in Week 3)
        for tid, name in [("demo-tenant-a", "Tenant A"), ("demo-tenant-b", "Tenant B")]:
            if not db.query(Tenant).filter(Tenant.id == tid).first():
                db.add(Tenant(id=tid, name=name))
        db.flush()

        for uid, tid, email in [
            ("demo-user-a", "demo-tenant-a", "student_a@learnlens.local"),
            ("demo-user-b", "demo-tenant-b", "student_b@learnlens.local"),
        ]:
            if not db.query(User).filter(User.id == uid).first():
                db.add(User(id=uid, tenant_id=tid, email=email, password_hash="demo", role="admin"))
        db.commit()
    finally:
        db.close()
