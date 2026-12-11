import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app.config import settings
from app.db.models import AuditLog, Document
from app.db.session import SessionLocal
from app.services.summary_service import AUDIO_DIR
from tests.conftest import USERS, auth


def test_no_token_is_401(client):
    for path in ("/documents", "/admin/overview", "/auth/me"):
        assert client.get(path).status_code == 401
    assert client.post("/search", json={"query": "x"}).status_code == 401


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


def test_login_and_me(client, tokens):
    r = client.get("/auth/me", headers=auth(tokens["member_a"]))
    assert r.status_code == 200
    assert r.json()["tenant_id"] == "demo-tenant-a"
    assert r.json()["role"] == "member"


def test_bad_password_is_logged(client):
    r = client.post("/auth/login", json={"email": USERS["admin_a"], "password": "wrong"})
    assert r.status_code == 401
    db = SessionLocal()
    try:
        assert db.query(AuditLog).filter(AuditLog.event_type == "auth_fail").count() >= 1
    finally:
        db.close()


def test_forged_and_expired_tokens_rejected(client):
    forged = jwt.encode(
        {"sub": "x", "tenant_id": "demo-tenant-b", "role": "admin",
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "wrong-secret-wrong-secret-wrong-secret!", algorithm="HS256",
    )
    assert client.get("/documents", headers=auth(forged)).status_code == 401
    expired = jwt.encode(
        {"sub": "x", "tenant_id": "demo-tenant-a", "role": "admin",
         "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.JWT_SECRET, algorithm="HS256",
    )
    assert client.get("/documents", headers=auth(expired)).status_code == 401


def test_member_cannot_use_admin_routes(client, tokens):
    assert client.get("/admin/overview", headers=auth(tokens["member_a"])).status_code == 403
    assert client.get("/admin/audit", headers=auth(tokens["member_a"])).status_code == 403
    assert client.get("/admin/overview", headers=auth(tokens["admin_a"])).status_code == 200


def _add_doc(tenant_id: str) -> str:
    db = SessionLocal()
    try:
        doc_id = str(uuid.uuid4())
        db.add(Document(id=doc_id, tenant_id=tenant_id, filename="secret.pdf",
                        file_path="x", status="ready", page_count=1))
        db.commit()
        return doc_id
    finally:
        db.close()


def test_client_supplied_tenant_is_ignored(client, tokens):
    b_doc = _add_doc("demo-tenant-b")
    r = client.get("/documents", params={"tenant_id": "demo-tenant-b"},
                   headers=auth(tokens["admin_a"]))
    assert r.status_code == 200
    assert b_doc not in [d["id"] for d in r.json()]


def test_cross_tenant_document_access_is_404(client, tokens):
    b_doc = _add_doc("demo-tenant-b","demo-user-b")
    h = auth(tokens["admin_a"])
    assert client.post("/summarize", json={"doc_id": b_doc, "tenant_id": "demo-tenant-b"},
                       headers=h).status_code == 404
    assert client.post("/quiz/generate", json={"doc_id": b_doc, "tenant_id": "demo-tenant-b"},
                       headers=h).status_code == 404
    # The owner gets past the 404 check (later fails on missing Qdrant/LLM, which is not a 404)
    r = client.post("/summarize", json={"doc_id": b_doc}, headers=auth(tokens["admin_b"]))
    assert r.status_code != 404


def test_audio_is_tenant_scoped(client, tokens):
    b_doc = _add_doc("demo-tenant-b", "demo-user-b")
    name = f"demo-tenant-b_{b_doc}_medium_en.mp3"
    os.makedirs(AUDIO_DIR, exist_ok=True)
    name = "demo-tenant-b_doc_medium_en.mp3"
    with open(os.path.join(AUDIO_DIR, name), "wb") as f:
        f.write(b"ID3")
    assert client.get(f"/summarize/audio/{name}", headers=auth(tokens["admin_a"])).status_code == 404
    assert client.get(f"/summarize/audio/{name}", headers=auth(tokens["admin_b"])).status_code == 200


def test_admin_creates_user_only_in_own_tenant(client, tokens):
    r = client.post("/auth/users",
                    json={"email": "new_a@learnlens.local", "password": "longenough1"},
                    headers=auth(tokens["admin_a"]))
    assert r.status_code == 201 and r.json()["tenant_id"] == "demo-tenant-a"
    assert client.post("/auth/users", json={"email": "x@y.z", "password": "longenough1"},
                       headers=auth(tokens["member_a"])).status_code == 403


def _add_doc(tenant_id: str, owner_id: str = None) -> str:
    db = SessionLocal()
    try:
        doc_id = str(uuid.uuid4())
        db.add(Document(id=doc_id, tenant_id=tenant_id, owner_id=owner_id, filename="secret.pdf",
                        file_path="x", status="ready", page_count=1))
        db.commit()
        return doc_id
    finally:
        db.close()    