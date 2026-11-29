from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"
    TTS_MODEL: str = "tts-1"

    EMBEDDING_MODEL: str = "BAAI/bge-m3"

    JWT_SECRET: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = "postgresql://learnlens:learnlens_pass@postgres:5432/learnlens"
    QDRANT_URL: str = "http://qdrant:6333"
    QDRANT_COLLECTION: str = "learnlens_chunks"
    STORAGE_DIR: str = "/app/storage"


settings = Settings()
