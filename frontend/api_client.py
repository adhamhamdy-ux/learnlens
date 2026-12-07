import os
from typing import Optional, List, Dict
import requests

BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8000")


def check_health() -> dict:
    try:
        res = requests.get(f"{BACKEND_URL}/health", timeout=3)
        return res.json()
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


def upload_pdf(file_bytes: bytes, filename: str, tenant_id: str = "demo-tenant-a") -> dict:
    res = requests.post(
        f"{BACKEND_URL}/documents/upload",
        files={"file": (filename, file_bytes, "application/pdf")},
        data={"tenant_id": tenant_id},
        timeout=120,
    )
    res.raise_for_status()
    return res.json()


def list_documents(tenant_id: str = "demo-tenant-a") -> list:
    res = requests.get(
        f"{BACKEND_URL}/documents",
        params={"tenant_id": tenant_id},
        timeout=10,
    )
    res.raise_for_status()
    return res.json()


def search_in_doc(
    query: str,
    tenant_id: str = "demo-tenant-a",
    doc_id: Optional[str] = None,
    top_k: int = 5,
) -> dict:
    res = requests.post(
        f"{BACKEND_URL}/search",
        json={
            "query": query,
            "tenant_id": tenant_id,
            "doc_id": doc_id,
            "top_k": top_k,
        },
        timeout=30,
    )
    res.raise_for_status()
    return res.json()


def chat_with_ai(
    query: str,
    tenant_id: str = "demo-tenant-a",
    doc_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
    top_k: int = 5,
) -> dict:
    res = requests.post(
        f"{BACKEND_URL}/chat",
        json={
            "query": query,
            "tenant_id": tenant_id,
            "doc_id": doc_id,
            "top_k": top_k,
            "history": history or [],
        },
        timeout=60,
    )
    res.raise_for_status()
    return res.json()


def summarize_doc(
    doc_id: str,
    tenant_id: str = "demo-tenant-a",
    length: str = "medium",
    language: str = "en",
    narrate: bool = False,
) -> dict:
    res = requests.post(
        f"{BACKEND_URL}/summarize",
        json={
            "doc_id": doc_id,
            "tenant_id": tenant_id,
            "length": length,
            "language": language,
            "narrate": narrate,
        },
        timeout=120,
    )
    res.raise_for_status()
    return res.json()


def fetch_audio(audio_url: str) -> bytes:
    res = requests.get(f"{BACKEND_URL}{audio_url}", timeout=30)
    res.raise_for_status()
    return res.content


def generate_quiz(
    doc_id: str,
    tenant_id: str = "demo-tenant-a",
    num_questions: int = 5,
    difficulty: str = "medium",
    language: str = "en",
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
) -> dict:
    res = requests.post(
        f"{BACKEND_URL}/quiz/generate",
        json={
            "doc_id": doc_id,
            "tenant_id": tenant_id,
            "num_questions": num_questions,
            "difficulty": difficulty,
            "language": language,
            "page_start": page_start,
            "page_end": page_end,
        },
        timeout=120,
    )
    res.raise_for_status()
    return res.json()


def submit_quiz(
    quiz_id: str,
    answers: Dict[int, str],
    tenant_id: str = "demo-tenant-a",
) -> dict:
    res = requests.post(
        f"{BACKEND_URL}/quiz/submit",
        json={
            "quiz_id": quiz_id,
            "tenant_id": tenant_id,
            "answers": {str(k): v for k, v in answers.items()},
        },
        timeout=30,
    )
    res.raise_for_status()
    return res.json()

def admin_overview(tenant_id: str = "demo-tenant-a") -> dict:
    res = requests.get(f"{BACKEND_URL}/admin/overview", params={"tenant_id": tenant_id}, timeout=10)
    res.raise_for_status()
    return res.json()


def admin_reviews(tenant_id: str = "demo-tenant-a", unrated_only: bool = False) -> list:
    res = requests.get(
        f"{BACKEND_URL}/admin/reviews",
        params={"tenant_id": tenant_id, "unrated_only": unrated_only},
        timeout=10,
    )
    res.raise_for_status()
    return res.json()


def rate_review(review_id: str, rating: int, comment: str = "", tenant_id: str = "demo-tenant-a") -> dict:
    res = requests.post(
        f"{BACKEND_URL}/admin/reviews/{review_id}/rate",
        json={"tenant_id": tenant_id, "rating": rating, "comment": comment or None},
        timeout=10,
    )
    res.raise_for_status()
    return res.json()


def admin_audit(tenant_id: str = "demo-tenant-a") -> list:
    res = requests.get(f"{BACKEND_URL}/admin/audit", params={"tenant_id": tenant_id}, timeout=10)
    res.raise_for_status()
    return res.json()


def admin_evaluations() -> list:
    res = requests.get(f"{BACKEND_URL}/admin/evaluations", timeout=10)
    res.raise_for_status()
    return res.json()