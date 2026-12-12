import os
from typing import Dict, List, Optional

import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8000")

# tenant_id parameters are kept so existing pages keep working, but they are no
# longer sent. The backend takes the tenant from the JWT.


def _headers() -> dict:
    token = st.session_state.get("token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _request(method: str, path: str, timeout: int = 30, **kwargs):
    res = requests.request(method, f"{BACKEND_URL}{path}", headers=_headers(),
                           timeout=timeout, **kwargs)
    if res.status_code == 401 and st.session_state.get("token"):
        for k in ("token", "user"):  # expired/invalid token: force re-login
            st.session_state.pop(k, None)
    if not res.ok:
        try:
            detail = res.json().get("detail", res.text)
        except Exception:
            detail = res.text
        raise RuntimeError(f"{res.status_code}: {detail}")
    return res


def check_health() -> dict:
    try:
        return requests.get(f"{BACKEND_URL}/health", timeout=3).json()
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


def login(email: str, password: str) -> dict:
    res = requests.post(f"{BACKEND_URL}/auth/login",
                        json={"email": email, "password": password}, timeout=15)
    if res.status_code == 401:
        raise RuntimeError("Invalid email or password.")
    res.raise_for_status()
    return res.json()


def upload_pdf(file_bytes: bytes, filename: str, tenant_id: str = "") -> dict:
    return _request("POST", "/documents/upload", timeout=300,
                    files={"file": (filename, file_bytes, "application/pdf")}).json()


def list_documents(tenant_id: str = "") -> list:
    return _request("GET", "/documents", timeout=10).json()


def search_in_doc(query: str, tenant_id: str = "", doc_id: Optional[str] = None, top_k: int = 5) -> dict:
    return _request("POST", "/search",
                    json={"query": query, "doc_id": doc_id, "top_k": top_k}).json()


def chat_with_ai(query: str, tenant_id: str = "", doc_id: Optional[str] = None,
                 history: Optional[List[Dict[str, str]]] = None, top_k: int = 5) -> dict:
    return _request("POST", "/chat", timeout=60,
                    json={"query": query, "doc_id": doc_id, "top_k": top_k,
                          "history": history or []}).json()


def summarize_doc(doc_id: str, tenant_id: str = "", length: str = "medium",
                  language: str = "en", narrate: bool = False) -> dict:
    return _request("POST", "/summarize", timeout=180,
                    json={"doc_id": doc_id, "length": length,
                          "language": language, "narrate": narrate}).json()


def fetch_audio(audio_url: str) -> bytes:
    return _request("GET", audio_url).content


def generate_quiz(doc_id: str, tenant_id: str = "", num_questions: int = 5,
                  difficulty: str = "medium", language: str = "en",
                  page_start: Optional[int] = None, page_end: Optional[int] = None) -> dict:
    return _request("POST", "/quiz/generate", timeout=120,
                    json={"doc_id": doc_id, "num_questions": num_questions,
                          "difficulty": difficulty, "language": language,
                          "page_start": page_start, "page_end": page_end}).json()


def submit_quiz(quiz_id: str, answers: Dict[int, str], tenant_id: str = "") -> dict:
    return _request("POST", "/quiz/submit",
                    json={"quiz_id": quiz_id,
                          "answers": {str(k): v for k, v in answers.items()}}).json()


def admin_overview(tenant_id: str = "") -> dict:
    return _request("GET", "/admin/overview").json()


def admin_reviews(tenant_id: str = "", unrated_only: bool = False) -> list:
    return _request("GET", "/admin/reviews", params={"unrated_only": unrated_only}).json()


def rate_review(review_id: str, rating: int, comment: str = "", tenant_id: str = "") -> dict:
    return _request("POST", f"/admin/reviews/{review_id}/rate",
                    json={"rating": rating, "comment": comment or None}).json()


def admin_audit(tenant_id: str = "") -> list:
    return _request("GET", "/admin/audit").json()


def admin_evaluations() -> list:
    return _request("GET", "/admin/evaluations").json()

def list_users() -> list:
    return _request("GET", "/auth/users").json()


def create_user(email: str, password: str, role: str = "member") -> dict:
    return _request("POST", "/auth/users",
                    json={"email": email, "password": password, "role": role}).json()

def delete_document(doc_id: str) -> dict:
    return _request("DELETE", f"/documents/{doc_id}", timeout=60).json()

def chat_history() -> list:
    return _request("GET", "/chat/history").json()