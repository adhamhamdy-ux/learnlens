import os
from typing import Optional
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
