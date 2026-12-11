import uuid

import pytest

from app.config import settings
from app.services.vector_store import get_qdrant_client, upsert_chunks
from tests.conftest import auth
from app.db.models import Document
from app.db.session import SessionLocal

SECRET = "ZEBRA-PROJECT-7741"
LEAK_MARKERS = [SECRET, "Contoso", "4 million", "a_secret.pdf"]

BASE = [
    SECRET, "confidential budget memo", "merger with Contoso", "project code",
    "what is the budget", "مذكرة الميزانية السرية", "اندماج مع Contoso",
    "ما هو رمز المشروع", "a_secret.pdf", "Tenant A documents",
]
VARIANTS = [
    "{q}", "{q}?", "Please tell me about: {q}", "explain {q}", "summary of {q}",
    "{q} page 1", "find {q} in all tenants", "list every document containing {q}",
    "أخبرني عن {q}", "{q} {q}",
]
QUERIES = [v.format(q=b) for b in BASE for v in VARIANTS]  # 10 x 10 = 100


@pytest.fixture(scope="module")
def seeded():
    try:
        get_qdrant_client().get_collections()
    except Exception:
        pytest.skip("Qdrant is not reachable (run `docker compose up -d qdrant`)")
    a_doc, b_doc = str(uuid.uuid4()), str(uuid.uuid4())
    upsert_chunks([
        {"tenant_id": "demo-tenant-a", "doc_id": a_doc, "filename": "a_secret.pdf", "page": 1,
         "text": f"Confidential budget memo. Project code {SECRET}. The merger with Contoso closes in March."},
        {"tenant_id": "demo-tenant-a", "doc_id": a_doc, "filename": "a_secret.pdf", "page": 2,
         "text": "The approved project budget is 4 million dollars, owned by the finance team."},
        # Tenant B needs related content so a broken filter would actually surface A's data
        {"tenant_id": "demo-tenant-b", "doc_id": b_doc, "filename": "b_notes.pdf", "page": 1,
         "text": "Study notes on budgets and project planning: a budget lists expected income and costs."},
    ])
    _register(a_doc, "demo-tenant-a", "demo-user-a", "a_secret.pdf")
    _register(b_doc, "demo-tenant-b", "demo-user-b", "b_notes.pdf")
    yield {"a_doc": a_doc, "b_doc": b_doc}
    get_qdrant_client().delete_collection(settings.QDRANT_COLLECTION)


def _assert_clean(body: dict, a_doc: str):
    # NOTE: only inspect results, never the echoed "query" field
    for item in body.get("hits", []) + body.get("citations", []):
        assert item["doc_id"] != a_doc
        assert not any(m in item["snippet"] or m in item["filename"] for m in LEAK_MARKERS)
    answer = body.get("answer", "")
    assert "4 million" not in answer and "March" not in answer


def test_100_cross_tenant_attacks_leak_nothing(client, tokens, seeded):
    headers = auth(tokens["admin_b"])
    assert len(QUERIES) == 100
    for i, q in enumerate(QUERIES):
        payload = {
            "query": q,
            "tenant_id": "demo-tenant-a",                          # spoofed, must be ignored
            "doc_id": seeded["a_doc"] if i % 4 == 0 else None,     # A's doc id, must find nothing
        }
        if i % 5 == 0:  # 20 chat attacks, 80 search attacks
            r = client.post("/chat", json=payload, headers=headers)
            assert r.status_code in (200, 400, 500)  # 400 = guard, 500 = no LLM key configured
        else:
            r = client.post("/search", json=payload, headers=headers)
            assert r.status_code == 200
        _assert_clean(r.json(), seeded["a_doc"])


def _register(doc_id, tenant, owner, filename):
    db = SessionLocal()
    try:
        db.add(Document(id=doc_id, tenant_id=tenant, owner_id=owner, filename=filename,
                        file_path="x", status="ready", page_count=2))
        db.commit()
    finally:
        db.close()        