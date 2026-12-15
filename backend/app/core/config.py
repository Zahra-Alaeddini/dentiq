"""
Central application settings.
All secrets/config are loaded from environment variables (.env in dev,
real secret manager in production). Nothing sensitive is hardcoded.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- App ---
    APP_NAME: str = "Dental AI Platform"
    ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    # --- CORS ---
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:3001", "http://127.0.0.1:3000", "http://127.0.0.1:3001"]

    # --- Database ---
    DATABASE_URL: str = "postgresql+asyncpg://dental:dental@localhost:5432/dental_ai"

    # --- Redis / Celery ---
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # --- Object storage (S3-compatible / MinIO) ---
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET: str = "dental-ai-uploads"
    S3_REGION: str = "us-east-1"

    # --- LLM provider ---
    LLM_PROVIDER: str = "ollama"  # ollama | rules | gemini | anthropic

    ANTHROPIC_API_KEY: str = ""
    LLM_MODEL: str = "claude-sonnet-5"
    LLM_MAX_TOKENS: int = 1500

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # --- Ollama (local, free, good for 16GB RAM) ---
    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    VISION_PROVIDER: str = "ollama"  # ollama | local_classifier
    OLLAMA_VISION_MODEL: str = "qwen2.5vl:3b"  # 3B fits 16GB with headroom; alternatives: llama3.2:3b, phi3:mini

    # --- Literature search (Europe PMC, free) ---
    LITERATURE_ENABLED: bool = True
    LITERATURE_MAX_RESULTS: int = 3

    # --- Speech-to-text ---
    STT_PROVIDER: str = "whisper_api"  # or "faster_whisper_local"
    WHISPER_API_KEY: str = ""

    # --- Email ---
    SMTP_HOST: str = "smtp.sendgrid.net"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "no-reply@dentalai.om"
    EMAIL_FROM_NAME: str = "Dental AI Assistant"

    # --- i18n ---
    SUPPORTED_LANGUAGES: list[str] = ["fa", "en", "ar"]
    DEFAULT_LANGUAGE: str = "en"

    # Comma-separated emails allowed to open /admin stats
    ADMIN_EMAILS: str = "admin@dentalai.om"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
