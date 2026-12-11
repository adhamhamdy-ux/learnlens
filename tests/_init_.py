import os
import sys
import tempfile

_TMP = tempfile.mkdtemp()
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["DEMO_PASSWORD"] = "demo-pass-123"
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["STORAGE_DIR"] = _TMP
os.environ.setdefault("QDRANT_URL", "http://localhost:6333")  
os.environ["QDRANT_COLLECTION"] = "learnlens_test"          
os.environ["INJECTION_LLM_ENABLED"] = "false"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASSWORD = "demo-pass-123"
USERS = {
    "admin_a": "student_a@learnlens.local",
    "member_a": "member_a@learnlens.local",
    "admin_b": "student_b@learnlens.local",
    "member_b": "member_b@learnlens.local",
}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs lifespan -> init_db -> seeds demo users
        yield c


@pytest.fixture(scope="session")
def tokens(client):
    out = {}
    for name, email in USERS.items():
        r = client.post("/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        out[name] = r.json()["access_token"]
    return out


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}