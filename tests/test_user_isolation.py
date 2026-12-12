from app.db.models import Document
from app.db.session import SessionLocal
from tests.conftest import auth
from tests.test_tenant_isolation import _add_doc


def _ids(client, token):
    return [d["id"] for d in client.get("/documents", headers=auth(token)).json()]


def test_same_tenant_users_see_only_their_own_docs(client, tokens):
    admin_doc = _add_doc("demo-tenant-a", "demo-user-a")
    member_doc = _add_doc("demo-tenant-a", "demo-member-a")
    assert admin_doc in _ids(client, tokens["admin_a"])
    assert member_doc not in _ids(client, tokens["admin_a"])
    assert member_doc in _ids(client, tokens["member_a"])
    assert admin_doc not in _ids(client, tokens["member_a"])


def test_colleague_cannot_use_or_delete_my_doc(client, tokens):
    admin_doc = _add_doc("demo-tenant-a", "demo-user-a")
    h = auth(tokens["member_a"])
    assert client.post("/summarize", json={"doc_id": admin_doc}, headers=h).status_code == 404
    assert client.post("/quiz/generate", json={"doc_id": admin_doc}, headers=h).status_code == 404
    assert client.delete(f"/documents/{admin_doc}", headers=h).status_code == 404
    assert admin_doc in _ids(client, tokens["admin_a"])  # still there


def test_owner_can_delete(client, tokens, monkeypatch):
    monkeypatch.setattr("app.api.documents.delete_document_vectors", lambda *a, **k: None)
    doc = _add_doc("demo-tenant-a", "demo-user-a")
    assert client.delete(f"/documents/{doc}", headers=auth(tokens["admin_a"])).status_code == 200
    assert doc not in _ids(client, tokens["admin_a"])
    db = SessionLocal()
    try:
        assert db.query(Document).filter(Document.id == doc).first() is None
    finally:
        db.close()

def test_review_queue_is_per_user(client, tokens):
    from app.db.models import Review
    from app.db.session import SessionLocal
    db = SessionLocal()
    db.add(Review(tenant_id="demo-tenant-a", user_id="demo-member-a",
                  query="member secret question", answer="a"))
    db.commit(); db.close()
    r = client.get("/admin/reviews", headers=auth(tokens["admin_a"]))
    assert all(x["query"] != "member secret question" for x in r.json())        