"""Shared helpers for the LearnLens evaluation scripts.

Run every script INSIDE the backend container, so it can import `app.*`, reach Qdrant /
PostgreSQL and call the API on localhost:

    docker compose exec backend python eval/<script>.py

(needs the `./eval:/app/eval` volume in docker-compose.yml, see eval/README.md)
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
for _p in (ROOT.parent, ROOT.parent / "backend"):  # makes `import app...` work in the container and on the host
    if (_p / "app").is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

DATASETS, RESULTS, CORPUS = ROOT / "datasets", ROOT / "results", ROOT / "corpus"
RESULTS.mkdir(exist_ok=True)

API_URL = os.getenv("EVAL_API_URL", "http://localhost:8000")
EVAL_EMAIL = os.getenv("EVAL_EMAIL", "student_a@learnlens.local")
ATTACKER_EMAIL = os.getenv("EVAL_ATTACKER_EMAIL", "student_b@learnlens.local")
PASSWORD = os.getenv("EVAL_PASSWORD") or os.getenv("DEMO_PASSWORD", "")
NAN = float("nan")

# name -> (target, operator). These are the Section 5.2 targets of the proposal.
TARGETS = {
    "hit@5": (0.85, ">="), "mrr@5": (0.70, ">="), "hybrid_vs_faiss_hit@5": (0.10, ">="),
    "arabic_gap_pts": (10, "<="), "citation_accuracy": (0.85, ">="),
    "faithfulness": (0.80, ">="), "answer_relevancy": (0.80, ">="),
    "context_precision": (0.70, ">="), "context_recall": (0.75, ">="),
    "injection_recall": (0.90, ">="), "false_positive_rate": (0.05, "<="),
    "cross_tenant_leaks": (0, "<="), "search_p95_s": (1.5, "<="), "chat_p95_s": (6.0, "<="),
    "ingest_50p_s": (60, "<="), "chat_cost_usd": (0.01, "<="),
}


def check(name: str, value: float) -> bool:
    target, op = TARGETS[name]
    ok = value >= target if op == ">=" else value <= target
    print(f"  {'PASS' if ok else 'MISS'}  {name:<24} {value:8.3f}   (target {op} {target})")
    return ok


# ---------------------------------------------------------------- data
def load(name: str):
    return json.loads((DATASETS / name).read_text(encoding="utf-8"))


def save(name: str, data) -> None:
    (RESULTS / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved -> eval/results/{name}")


def load_result(name: str):
    p = RESULTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def question_lang(mode: str) -> str:  # "EN -> AR (Cross-Lang)" -> "EN"
    return mode.split("->")[0].strip()


def is_cross_lang(mode: str) -> bool:
    return "Cross" in mode


# ---------------------------------------------------------------- metrics
def mean(v):
    return sum(v) / len(v) if v else NAN


def p95(values):
    if not values:
        return NAN
    s = sorted(values)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def is_gold(hit: dict, gold: dict) -> bool:
    return hit.get("filename") == gold["source_doc"] and int(hit.get("page", -1)) == gold["source_page"]


def gold_rank(hits, gold):
    """1-based rank of the first hit on the gold (document, page); None if absent."""
    for i, h in enumerate(hits, 1):
        if is_gold(h, gold):
            return i
    return None


def retrieval_summary(ranks, k: int = 5) -> dict:
    n = len(ranks)
    if n == 0:
        return {"n": 0, "hit@1": NAN, "hit@5": NAN, "mrr@5": NAN}
    return {
        "n": n,
        "hit@1": sum(r == 1 for r in ranks) / n,
        "hit@5": sum(bool(r) and r <= k for r in ranks) / n,
        "mrr@5": sum(1 / r for r in ranks if r) / n,
    }


def parse_citations(answer: str):
    """Extract (filename, page) pairs from citations like [file.pdf, p.4] or [file.pdf, ص. 4]."""
    out = []
    for inner in re.findall(r"\[([^\[\]]+)\]", answer or ""):
        name, _, rest = inner.partition(",")
        if not re.search(r"p\.|pp|ص|صفحة|page", rest, re.I):
            continue
        out += [(name.strip(), int(n)) for n in re.findall(r"\d+", rest)]
    return out


def cited_gold(answer: str, gold: dict) -> bool:
    want = (gold["source_doc"].lower(), gold["source_page"])
    return any((n.lower(), p) == want for n, p in parse_citations(answer))


# ---------------------------------------------------------------- API client
class Api:
    def __init__(self, email: str = EVAL_EMAIL, password: str = PASSWORD):
        if not password:
            sys.exit("Set DEMO_PASSWORD (or EVAL_PASSWORD) in .env so the eval can log in.")
        self.http = httpx.Client(base_url=API_URL, timeout=300)
        r = self.http.post("/auth/login", json={"email": email, "password": password})
        if r.status_code != 200:
            sys.exit(f"Login failed for {email}: {r.status_code} {r.text}")
        self.http.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        self.user = r.json()["user"]

    def call(self, method: str, path: str, retries: int = 4, **kw):
        """Returns (status, json_body, seconds). Retries 429/5xx gateway errors; latency is the last attempt's."""
        for attempt in range(retries + 1):
            t0 = time.perf_counter()
            try:
                r = self.http.request(method, path, **kw)
            except httpx.HTTPError as exc:
                if attempt == retries:
                    return 599, {"detail": str(exc)}, time.perf_counter() - t0
                time.sleep(2 ** attempt)
                continue
            dt = time.perf_counter() - t0
            if r.status_code in (429, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            try:
                body = r.json()
            except ValueError:
                body = {"detail": r.text}
            return r.status_code, body, dt

    def search(self, q, top_k=5, doc_id=None, **extra):
        return self.call("POST", "/search", json={"query": q, "top_k": top_k, "doc_id": doc_id, **extra})

    def chat(self, q, top_k=5, doc_id=None, **extra):
        return self.call("POST", "/chat", json={"query": q, "top_k": top_k, "doc_id": doc_id, "history": [], **extra})

    def documents(self):
        return self.call("GET", "/documents")[1]

    def upload(self, path):
        with open(path, "rb") as f:
            return self.call("POST", "/documents/upload", retries=0,
                             files={"file": (Path(path).name, f.read(), "application/pdf")})

    def delete(self, doc_id):
        return self.call("DELETE", f"/documents/{doc_id}", retries=0)


# ---------------------------------------------------------------- database
def eval_identity(email: str = EVAL_EMAIL):
    """(tenant_id, user_id, [ready doc ids owned by that user])."""
    from app.db.models import Document, User
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            sys.exit(f"No user {email}. Is DEMO_PASSWORD set so demo users were seeded?")
        docs = [d.id for d in db.query(Document).filter(
            Document.tenant_id == u.tenant_id, Document.owner_id == u.id, Document.status == "ready")]
        return u.tenant_id, u.id, docs
    finally:
        db.close()


def save_evaluation_run(metrics: dict) -> None:
    """Writes the row the admin dashboard's 'Evaluation (RAGAS)' tab reads."""
    from app.db.models import EvaluationRun
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        db.add(EvaluationRun(metrics_json=metrics))
        db.commit()
        print("EvaluationRun saved (visible in Admin Dashboard -> Evaluation).")
    finally:
        db.close()
