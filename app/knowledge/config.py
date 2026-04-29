import secrets
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Knowledge service settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Aplicación
    APP_ENV: Literal["development", "staging", "production"] = "development"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "DEBUG"

    # KAG / OpenSPG Integration
    KAG_ENABLED: bool = True
    KAG_MODE: Literal["http", "toolkit", "mcp"] = "http"
    KAG_BASE_URL: str = "http://openspg-server:8887"
    KAG_PUBLIC_URL: str = "http://localhost:8887"
    KAG_USERNAME: str = "openspg"
    KAG_PASSWORD: str = "openspg@kag"
    KAG_PROJECT_NAME: str = "documentador"
    KAG_KNOWLEDGE_BASE_NAME: str = "documentador-kb"
    KAG_APPLICATION_NAME: str = "documentador-app"
    KAG_TIMEOUT_SECONDS: float = 60.0
    KAG_RETRY_ATTEMPTS: int = 3
    KAG_RETRY_BACKOFF_SECONDS: float = 2.0
    KAG_USE_MCP: bool = False
    KAG_MCP_URL: str | None = None
    KAG_HTTP_API_DISCOVERY: bool = True
    KAG_FALLBACK_TO_LLM_CONTEXT: bool = True

    # Documentación Knowledge Ingestion
    DOC_INGESTION_ENABLED: bool = True
    DOC_SOURCE_ROOT: str = "."
    DOC_ALLOWED_EXTENSIONS: str = ".py,.md,.txt,.yml,.yaml,.toml,.json,.tex,.pdf,.doc,.docx,.html,.css,.js,.ts,.tsx"
    DOC_EXCLUDED_DIRS: str = ".git,.venv,venv,__pycache__,node_modules,.mypy_cache,.pytest_cache,tests"
    DOC_CHUNK_MAX_CHARS: int = 2500
    DOC_CHUNK_OVERLAP_CHARS: int = 250
    DOC_STORE_ORIGINALS_IN_MINIO: bool = True
    DOC_MINIO_PREFIX: str = "kag-sources/"
    DOC_INDEX_ON_STARTUP: bool = False

    # Reutilizar infraestructura existente
    # RabbitMQ para indexación asíncrona
    RABBITMQ_ENABLED: bool = False
    RABBITMQ_URL: str = "amqp://guest:guest@rabbitmq:5672/"
    RABBITMQ_INDEX_EXCHANGE: str = "kag.index"
    RABBITMQ_INDEX_QUEUE: str = "kag.index.queue"
    RABBITMQ_INDEX_ROUTING_KEY: str = "kag.index.requested"
    RABBITMQ_INDEX_RETRY_EXCHANGE: str = "kag.index.retry"
    RABBITMQ_INDEX_RETRY_QUEUE: str = "kag.index.retry.queue"
    RABBITMQ_INDEX_DLQ_EXCHANGE: str = "kag.index.dlq"
    RABBITMQ_INDEX_DLQ_QUEUE: str = "kag.index.dlq.queue"
    RABBITMQ_INDEX_MAX_RETRIES: int = 5
    RABBITMQ_INDEX_BASE_RETRY_DELAY_MS: int = 1000

    # Redis para estado de jobs KAG
    REDIS_URL: str = "redis://redis:6379/0"
    KAG_JOB_KEY_PREFIX: str = "kag:job"
    KAG_JOB_TTL_SECONDS: int = 86400  # 24 horas

    # MinIO para documentos originales
    MINIO_ENDPOINT: str = "http://minio:9000"
    MINIO_ROOT_USER: str = "minioadmin"
    MINIO_ROOT_PASSWORD: str = "changeme-minio-strong-password"
    MINIO_DOCS_BUCKET: str = "atlas-documentacion"


@lru_cache
def get_settings() -> Settings:
    """Return cached knowledge service settings (singleton)."""
    return Settings()
