"""Application settings loaded from environment / .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


# ---------------------------------------------------------------------------
# Database location
#   - On Render with a persistent disk mounted at /data, we use that path
#     so the DB survives restarts. Render sets DATA_DIR=/data via env var.
#   - Everywhere else (local dev), use snack_city.db in the project folder.
# ---------------------------------------------------------------------------
import os as _os_env

_data_dir = _os_env.environ.get("DATA_DIR", "").strip()
if _data_dir and _os_env.path.isdir(_data_dir):
    _DEFAULT_DB_URL = f"sqlite:///{_data_dir}/snack_city.db"
else:
    _DEFAULT_DB_URL = "sqlite:///./snack_city.db"


class Settings(BaseSettings):
    DATABASE_URL: str = _DEFAULT_DB_URL
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "UH Billing System"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    



@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()