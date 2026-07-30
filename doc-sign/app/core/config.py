import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))
    STORAGE_ROOT: Path = Path("app/storage")
    # Base URL used to construct signing links in emails.
    # Set SIGNING_BASE_URL in production (e.g. https://sign.yourdomain.com).
    SIGNING_BASE_URL: str = os.getenv("SIGNING_BASE_URL", "http://localhost:5173")
    # Default signing link lifetime in days
    SIGNING_LINK_TTL_DAYS: int = int(os.getenv("SIGNING_LINK_TTL_DAYS", "7"))
    # Default session expiry in days (0 = never)
    SESSION_TTL_DAYS: int = int(os.getenv("SESSION_TTL_DAYS", "30"))

    # ── Email (SMTP) ──────────────────────────────────────────────────────────
    # Set EMAIL_ENABLED=true and fill in the rest to send real emails.
    # When false, emails are logged to the console only (safe default).
    EMAIL_ENABLED: bool = os.getenv("EMAIL_ENABLED", "false").lower() == "true"
    EMAIL_HOST: str = os.getenv("EMAIL_HOST", "smtp.gmail.com")
    EMAIL_PORT: int = int(os.getenv("EMAIL_PORT", "587"))
    # True  → STARTTLS on port 587 (Gmail, Outlook, SendGrid, Mailgun)
    # False → plain SSL on port 465 (some legacy setups)
    EMAIL_USE_STARTTLS: bool = os.getenv("EMAIL_USE_STARTTLS", "true").lower() == "true"
    EMAIL_USERNAME: str = os.getenv("EMAIL_USERNAME", "")
    EMAIL_PASSWORD: str = os.getenv("EMAIL_PASSWORD", "")
    EMAIL_FROM_ADDRESS: str = os.getenv("EMAIL_FROM_ADDRESS", "noreply@yourdomain.com")
    EMAIL_FROM_NAME: str = os.getenv("EMAIL_FROM_NAME", "DocSign")

    # ── JWT (Sprint 6) ────────────────────────────────────────────────────────
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "change-me")
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "7"))

    # ── Internal service auth (prop-backend → doc-sign) ──────────────────────
    # Shared HS256 secret used by prop-backend to mint short-lived service
    # tokens on behalf of an already-authenticated propflow user. Must match
    # INTERNAL_SERVICE_SECRET in prop-backend's .env. doc-sign no longer
    # resolves organization/user identity itself for these calls — it trusts
    # prop-backend, which owns the Organization/Property/Unit/User source of truth.
    INTERNAL_SERVICE_SECRET: str = os.getenv("INTERNAL_SERVICE_SECRET", "change-me-shared-secret")

    # ── Kafka ─────────────────────────────────────────────────────────────────
    KAFKA_BROKER_URL: str = os.getenv("KAFKA_BROKER_URL", "localhost:9092")
    KAFKA_SESSION_COMPLETED_TOPIC: str = "docsign.session.completed"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


settings = Settings()
