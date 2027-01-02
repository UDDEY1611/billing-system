"""Application settings loaded from environment / .env file."""

import logging
import os as _os_env
import secrets as _secrets
from functools import lru_cache
from typing import List, Optional

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("snack_city.settings")

_INSECURE_SECRET_KEYS = {
    "",
    "change-me",
    "change-me-in-production-use-a-long-random-string",
    "change-me-to-a-long-random-string",
    "replace-with-a-64-char-random-secret-key",
    "your-super-secret-key-change-in-production",
}

# ---------------------------------------------------------------------------
# Database location
#   - On Render with a persistent disk mounted at /data, we use that path
#     so the DB survives restarts. Render sets DATA_DIR=/data via env var.
#   - Everywhere else (local dev), use snack_city.db unless DATABASE_URL is set.
# ---------------------------------------------------------------------------
_data_dir = _os_env.environ.get("DATA_DIR", "").strip()
if _data_dir and _os_env.path.isdir(_data_dir):
    _DEFAULT_DB_URL = f"sqlite:///{_data_dir}/snack_city.db"
else:
    _DEFAULT_DB_URL = "sqlite:///./snack_city.db"


class Settings(BaseSettings):
    DATABASE_URL: str = _DEFAULT_DB_URL
    APP_DATABASE_URL: str = ""
    RLS_CONTEXT_SIGNING_KEY: str = ""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENV: str = "dev"
    HOST: str = "127.0.0.1"
    PORT: int = 8080
    APP_NAME: str = "Bizflow"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = False

    OPENAI_API_KEY: SecretStr = SecretStr("")
    OPENAI_MODEL: str = "gpt-6.1-terra"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_API_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    AI_CHAT_TIMEOUT_SECONDS: int = Field(default=20, ge=5, le=90)

    SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, gt=0, le=365)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: SecretStr = SecretStr("")
    GOOGLE_REDIRECT_URI: str = ""
    ALLOWED_ORIGINS: str = "http://localhost:8080,http://127.0.0.1:8080,http://localhost:8001,http://127.0.0.1:8001"
    COOKIE_SECURE: Optional[bool] = None
    ALLOW_SELF_REGISTRATION: bool = True
    REQUIRE_EMAIL_VERIFICATION: bool = False
    REDIS_URL: str = ""

    @property
    def is_production(self) -> bool:
        return (self.ENV or "dev").strip().lower() in ("prod", "production")

    @property
    def cors_origins(self) -> List[str]:
        raw = (self.ALLOWED_ORIGINS or "").strip()
        if not raw:
            return []
        return [o.strip() for o in raw.split(",") if o.strip()]

    def model_post_init(self, __context) -> None:
        # Allows hosts with integration-managed DATABASE_URL values to provide
        # the application connection separately.
        app_database_url = (self.APP_DATABASE_URL or "").strip()
        if app_database_url:
            self.DATABASE_URL = app_database_url

        key = (self.SECRET_KEY or "").strip()
        if key in _INSECURE_SECRET_KEYS or len(key) < 32:
            if self.is_production:
                raise RuntimeError(
                    "SECURITY ERROR: SECRET_KEY must be set to a strong random value (>= 32 chars) in production."
                )
            logger.warning(
                "Insecure or missing SECRET_KEY detected in non-production environment; using ephemeral runtime key."
            )
            self.SECRET_KEY = _secrets.token_urlsafe(48)
        database_url = (self.DATABASE_URL or "").strip().lower()
        if database_url.startswith(("postgres://", "postgresql://", "postgresql+")):
            context_key = (self.RLS_CONTEXT_SIGNING_KEY or "").strip()
            if len(context_key.encode("utf-8")) < 32:
                raise RuntimeError(
                    "SECURITY ERROR: RLS_CONTEXT_SIGNING_KEY must contain at least 32 bytes for PostgreSQL."
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
