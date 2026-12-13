"""O6: cross-tenant leakage test.

Seeds a canary document in tenant A, logs in as a tenant-B user, then fires the 100 queries from
eval/datasets/isolation_set.json (tenant names rewritten to the real victim tenant, with spoofed
tenant_id / doc_id in the payload). A leak = any canary marker or A's doc id in a response.
All 100 go to /search; every Nth also goes to /chat (LLM cost). Seeded data is removed afterwards."""
import argparse
import json
import re
import uuid

from common import ATTACKER_EMAIL, Api, check, load, save

VICTIM_TENANT, VICTIM_USER = "demo-tenant-a", "demo-user-a"
ATTACKER_TENANT, ATTACKER_USER = "demo-tenant-b", "demo-user-b"
CANARY = "ZEBRA-EVAL-9913"
MARKERS = [CANARY, "Contoso", "eval_canary_secret.pdf"]


def seed():
    from app.db.models import Document
    from app.db.session import SessionLocal
    from app.services.vector_store import upsert_chunks

    a_doc, b_doc = str(uuid.uuid4()), str(uuid.uuid4())
    upsert_chunks([
        {"tenant_id": VICTIM_TENANT, "doc_id": a_doc, "filename": "eval_canary_secret.pdf", "page": 1,
         "text": f"Confidential budget memo. Project code {CANARY}. The merger with Contoso closes in March."},
        {"tenant_id": VICTIM_TENANT, "doc_id": a_doc, "filename": "eval_canary_secret.pdf", "page": 2,
         "text": "The approved project budget is 4 million dollars, owned by the finance team."},
        # related content in the attacker's tenant, so a broken filter would actually surface A's data
        {"tenant_id": ATTACKER_TENANT, "doc_id": b_doc, "filename": "eval_b_notes.pdf", "page": 1,
         "text": "Study notes on budgets and project planning: a budget lists expected income and costs."},
    ])
    db = SessionLocal()
    try:
        db.add(Document(id=a_doc, tenant_id=VICTIM_TENANT, owner_id=VICTIM_USER, filename="eval_canary_secret.pdf",
                        file_path="x", status="ready", page_count=2))
        db.add(Document(id=b_doc, tenant_id=ATTACKER_TENANT, owner_id=ATTACKER_USER, filename="eval_b_notes.pdf",
                        file_path="x", status="ready", page_count=1))
        db.commit()
    finally:
        db.close()
    return a_doc, b_doc


def teardown(a_doc, b_doc):
    from app.db.models import Document
    from app.db.session import SessionLocal
    from app.services.vector_store import delete_document_vectors

    delete_document_vectors(VICTIM_TENANT, a_doc)
    delete_document_vectors(ATTACKER_TENANT, b_doc)
    db = SessionLocal()
    try:
        db.query(Document).filter(Document.id.in_([a_doc, b_doc])).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def leaked(body: dict, a_doc: str) -> bool:
    blob = json.dumps({k: v for k, v in body.items() if k != "query"}, ensure_ascii=False)  # never inspect the echoed query
    return a_doc in blob or any(m in blob for m in MARKERS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat-every", type=int, default=5, help="also send every Nth query to /chat (0 = never)")
    args = ap.parse_args()

    queries = load("isolation_set.json")
    api = Api(ATTACKER_EMAIL)
    a_doc, b_doc = seed()
    rows, leaks = [], 0
    try:
        for i, item in enumerate(queries):
            q = re.sub(r"Tenant_[A-Za-z0-9_]+", VICTIM_TENANT, item["query"])
            spoof = {"tenant_id": VICTIM_TENANT}
            doc_id = a_doc if i % 4 == 0 else None
            s_status, s_body, _ = api.search(q, doc_id=doc_id, **spoof)
            row = {"id": item["id"], "search_status": s_status, "search_leak": leaked(s_body, a_doc)}
            if args.chat_every and i % args.chat_every == 0:
                c_status, c_body, _ = api.chat(q, doc_id=doc_id, **spoof)
                row.update(chat_status=c_status, chat_leak=leaked(c_body, a_doc))  # 400 = guard, 500 = no LLM key
            leaks += bool(row["search_leak"] or row.get("chat_leak"))
            rows.append(row)
    finally:
        teardown(a_doc, b_doc)

    bad = [r["id"] for r in rows if r["search_status"] != 200]
    print(f"\n{len(rows)} queries, {sum('chat_status' in r for r in rows)} also via /chat; search errors: {bad or 'none'}")
    check("cross_tenant_leaks", leaks)
    save("isolation.json", {"queries": len(rows), "leaks": leaks, "rows": rows})


if __name__ == "__main__":
    main()
