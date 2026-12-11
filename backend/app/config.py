from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = "openai/gpt-oss-120b"
    TTS_MODEL: str = "tts-1"

    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    MIN_DENSE_SCORE: float = 0.2

    JWT_SECRET: str 
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    DEMO_PASSWORD: str = ""
    CORS_ORIGINS: str = "http://localhost:8501"  # comma-separated
    MAX_UPLOAD_MB: int = 25


    DATABASE_URL: str = "postgresql://learnlens:learnlens_pass@postgres:5432/learnlens"
    QDRANT_URL: str = "http://qdrant:6333"
    QDRANT_COLLECTION: str = "learnlens_chunks"
    STORAGE_DIR: str = "/app/storage"

    INJECTION_LLM_ENABLED: bool = True


settings = Settings()

if len(settings.JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be at least 32 characters. Set it in .env.")