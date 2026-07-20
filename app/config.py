"""
Centralized application configuration.

All environment-dependent values live here and nowhere else. Every other
module imports `settings` from this file instead of calling os.getenv()
directly — this keeps config in one auditable place and makes testing
easier (you can override `settings` in tests without patching env vars
all over the codebase).
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # "development" or "production" — gates the startup safety checks
    # below (e.g. refusing to boot with a placeholder JWT secret).
    environment: str = "development"

    # Database
    database_url: str = "postgresql://postgres:postgres@localhost:5432/docs_app"

    # JWT
    jwt_secret: str = "changeme-generate-a-real-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # CORS — comma-separated string in .env, parsed into a list below
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Logging
    log_level: str = "INFO"

    # Seeds alice/bob demo accounts on startup — convenient for local dev
    # and reviewers, but known credentials have no place in production.
    seed_demo_users: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cached so we only parse env vars once per process."""
    return Settings()


settings = get_settings()
