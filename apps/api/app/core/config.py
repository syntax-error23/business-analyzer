from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Café Growth Analyser"
    environment: str = "development"

    # Runtime DB URL uses NOBYPASSRLS role (cafe_app); migrations use owner role (cafe_admin)
    database_url: str = "postgresql+psycopg://cafe_app:change_me_app_password@localhost:5432/cafe_analyzer"
    database_migration_url: str = "postgresql+psycopg://cafe_admin:change_me_admin_password@localhost:5432/cafe_analyzer"

    jwt_secret: str = "dev_local_secret_replace_in_production_32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days
    cookie_name: str = "cga_session"
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:3000"

    # Optional Gemini LLM Adapter (empty => pure deterministic templates)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # File storage & retention defaults
    storage_root: str = "/app/storage"
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB compressed limit
    max_expanded_xlsx_bytes: int = 50 * 1024 * 1024  # 50 MB zip-bomb cap
    max_upload_rows: int = 100_000
    default_raw_retention_days: int = 7
    failed_upload_retention_hours: int = 48

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_root)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
