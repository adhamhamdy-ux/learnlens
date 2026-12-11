from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import admin, auth, chat, documents, quiz, search, summarize
from app.db.init_db import init_db
from app.config import settings
from app.core.tenant_middleware import TenantAuthMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="LearnLens API",
    version="0.2.0",
    description="Multi-Tenant Bilingual (EN/AR) AI Study Assistant",
    lifespan=lifespan,
)

# Added first = inner. CORS is added last so it is outermost and 401s still get CORS headers.
app.add_middleware(TenantAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS","DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(documents.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(summarize.router)
app.include_router(quiz.router)
app.include_router(admin.router)
app.include_router(auth.router)

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "learnlens-backend"}
