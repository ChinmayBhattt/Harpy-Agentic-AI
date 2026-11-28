from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "PulseMail Email Automation"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"

    # Database & Redis
    DATABASE_URL: str = "sqlite+aiosqlite:///./email_automation.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security
    SECRET_KEY: str = "dev-secret-key-change-in-production-32bytes"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Resend (server-side only; never exposed to frontend)
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "PulseMail <onboarding@resend.dev>"
    RESEND_WEBHOOK_SECRET: str = ""
    RESEND_RATE_LIMIT_PER_SEC: int = 2
    RESEND_DAILY_QUOTA: int = 10000

    # App URLs (on Vercel, VERCEL_PROJECT_PRODUCTION_URL / VERCEL_URL are used if unset)
    PUBLIC_APP_URL: str = ""
    PUBLIC_API_URL: str = ""
    VERCEL_PROJECT_PRODUCTION_URL: str = ""
    VERCEL_URL: str = ""

    @property
    def resolved_public_app_url(self) -> str:
        if self.PUBLIC_APP_URL:
            return self.PUBLIC_APP_URL.rstrip("/")
        if self.VERCEL_PROJECT_PRODUCTION_URL:
            return f"https://{self.VERCEL_PROJECT_PRODUCTION_URL}"
        if self.VERCEL_URL:
            return f"https://{self.VERCEL_URL}"
        return "http://localhost:3000"

    @property
    def resolved_public_api_url(self) -> str:
        if self.PUBLIC_API_URL:
            return self.PUBLIC_API_URL.rstrip("/")
        if self.VERCEL_PROJECT_PRODUCTION_URL:
            return f"https://{self.VERCEL_PROJECT_PRODUCTION_URL}"
        if self.VERCEL_URL:
            return f"https://{self.VERCEL_URL}"
        return "http://localhost:8000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def async_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("postgresql+asyncpg://"):
            return url.replace("postgresql+asyncpg://", "postgresql+psycopg2://", 1)
        if url.startswith("sqlite+aiosqlite://"):
            return url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
