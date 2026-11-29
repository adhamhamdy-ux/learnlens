from app.db.session import Base, engine, SessionLocal
from app.db import models  # noqa: F401
from app.db.models import Tenant


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # Seed default demo tenants for Week 1 testing (expanded with auth in Week 3)
        for tid, name in [("demo-tenant-a", "Tenant A"), ("demo-tenant-b", "Tenant B")]:
            if not db.query(Tenant).filter(Tenant.id == tid).first():
                db.add(Tenant(id=tid, name=name))
        db.commit()
    finally:
        db.close()
