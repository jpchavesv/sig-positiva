from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "SIG Positiva"
    app_env: str = "development"
    app_timezone: str = "America/Bogota"
    database_url: str = (
        "postgresql+psycopg://sig_positiva:change-me-for-local-development"
        "@localhost:5432/sig_positiva"
    )
    jwt_secret: str = "local-only-secret-change-before-sharing"
    jwt_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173"
    storage_path: Path = Path("storage")
    max_upload_mb: int = 20

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
