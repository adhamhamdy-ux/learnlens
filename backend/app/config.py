from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = "openai/gpt-oss-120b"
    TTS_MODEL: str = "tts-1"

    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    MIN_DENSE_SCORE: float = 0.35

    JWT_SECRET: str = "5d6afb04064ead7c083955d6863038fe1c12f6c1eab3f856d4517876d2dfd257"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = "postgresql://learnlens:learnlens_pass@postgres:5432/learnlens"
    QDRANT_URL: str = "http://qdrant:6333"
    QDRANT_COLLECTION: str = "learnlens_chunks"
    STORAGE_DIR: str = "/app/storage"


settings = Settings()
