from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import documents, search, chat, summarize, quiz, admin
from app.db.init_db import init_db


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(summarize.router)
app.include_router(quiz.router)
app.include_router(admin.router)

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "learnlens-backend"}
