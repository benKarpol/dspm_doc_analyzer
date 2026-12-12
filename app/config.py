"""Runtime configuration, read from environment variables."""

import os
from dataclasses import dataclass, field


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    detector: str = field(default_factory=lambda: os.getenv("DETECTOR", "hybrid").lower())
    ollama_base_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5:7b"))
    ollama_timeout: int = field(default_factory=lambda: int(os.getenv("OLLAMA_TIMEOUT", "120")))
    storage_path: str = field(default_factory=lambda: os.getenv("STORAGE_PATH", "output"))
    retention_hours: int = field(default_factory=lambda: int(os.getenv("RETENTION_HOURS", "24")))
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_SIZE_MB", "25")))
    report_include_values: bool = field(default_factory=lambda: _bool("REPORT_INCLUDE_VALUES"))
    api_key: str = field(default_factory=lambda: os.getenv("API_KEY", ""))
    cors_origins: tuple = field(
        default_factory=lambda: tuple(o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip())
    )


def get_settings() -> Settings:
    """Settings are re-read on each call so tests and deployments can override env vars."""
    return Settings()
