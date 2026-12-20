"""
Hill Talks — Application Configuration
Pydantic Settings with .env file support.
"""

from typing import List
from pydantic_settings import BaseSettings
from pydantic import field_validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # ---- App ----
    APP_NAME: str = "Hill Talks"
    APP_ENV: str = "development"
    APP_PUBLIC_URL: str = "http://localhost"
    DEBUG: bool = True

    # ---- Database ----
    DATABASE_URL: str = "postgresql+asyncpg://hilltalks:hilltalks_dev_password_change_me@localhost:5432/hilltalks"

    # ---- Redis ----
    REDIS_URL: str = "redis://localhost:6379/0"

    # ---- S3-Compatible Storage (MinIO / AWS S3 / Oracle) ----
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin_change_me"
    S3_BUCKET_NAME: str = "hilltalks"
    S3_REGION: str = "us-east-1"

    # ---- JWT ----
    JWT_SECRET_KEY: str = "super-secret-jwt-key-change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ENCRYPTION_KEY: str = ""  # Optional 32-byte Fernet key; derived from JWT_SECRET_KEY if empty

    # ---- Agent Scheduler ----
    AGENT_SCHEDULER_ENABLED: bool = True
    AGENT_SCHEDULER_INTERVAL_SECONDS: int = 60
    AGENT_AUTO_SCAN_INTERVAL_MINUTES: int = 30

    # ---- Admin Bootstrap ----
    ADMIN_EMAILS: str = ""  # Comma-separated emails automatically granted admin role

    @property
    def admin_emails_set(self) -> set[str]:
        return {e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()}

    # ---- OAuth ----
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/oauth/google/callback"
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    MICROSOFT_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/oauth/microsoft/callback"

    # ---- Email ----
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@hilltalks.edu"

    # ---- AI Service ----
    AI_SERVICE_URL: str = "http://ai-service:8001"
    AI_MODERATION_ENABLED: bool = True

    # ---- CORS ----
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:8000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    # ---- Graphic Era Hill University Campuses ----
    CAMPUSES: List[str] = [
        "Graphic Era Deemed University",
        "Graphic Era Hill University, Dehradun",
        "Graphic Era Hill University, Bhimtal",
        "Graphic Era Hill University, Haldwani",
    ]

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
    }


settings = Settings()
