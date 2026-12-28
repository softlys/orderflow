from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)
    app_env: Literal["local", "demo", "test", "production"] = "local"
    app_url: str = "http://localhost:3000"
    database_url: str = Field(
        default="postgresql+asyncpg://orderflow@127.0.0.1/orderflow", repr=False
    )
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", repr=False)
    registration_enabled: bool = True
    session_hours: int = Field(default=12, ge=1, le=168)
    demo_password: str = Field(default="", repr=False)
    smtp_host: str = ""
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_sender: str = "orderflow@example.com"
    smtp_starttls: bool = True
    telegram_token: str = Field(default="", repr=False)
    telegram_org_id: UUID | None = None
    telegram_webhook_secret: str = Field(default="", repr=False)
    telegram_webhook_url: str = ""
    ai_provider: Literal["local", "disabled", "openai", "anthropic"] = "local"
    ai_org_id: UUID | None = None
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-4-6"
    ai_daily_limit: int = Field(default=100, ge=1, le=10000)
    ai_timeout: float = Field(default=15, ge=1, le=60)
    crm_provider: Literal["local", "disabled", "bitrix24"] = "local"
    bitrix24_webhook: SecretStr | None = None
    bitrix24_event_token: SecretStr | None = None
    bitrix24_member_id: str | None = None
    bitrix24_org_id: UUID | None = None
    sentry_dsn: str = Field(default="", repr=False)
    metrics_token: str = Field(default="", repr=False)
    max_requests_per_minute: int = Field(default=600, ge=10)
    worker_attempts: int = Field(default=5, ge=1, le=12)

    @property
    def demo(self) -> bool:
        return self.app_env == "demo"

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def validate_settings(self) -> "Settings":
        db = make_url(self.database_url)
        if db.drivername != "postgresql+asyncpg":
            raise ValueError("DATABASE_URL requires PostgreSQL and asyncpg")
        if self.demo:
            if not (db.database or "").endswith("_demo"):
                raise ValueError("Demo requires a separate database ending in _demo")
            if (
                self.telegram_token
                or self.ai_provider not in {"local", "disabled"}
                or self.crm_provider not in {"local", "disabled"}
            ):
                raise ValueError("Demo permits only local integrations")
            if self.smtp_host not in {"", "localhost", "127.0.0.1", "mailpit"} or self.sentry_dsn:
                raise ValueError("Use a local mail sink and disable external telemetry in demo")
        if self.production:
            url = urlsplit(self.app_url)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.hostname in ("localhost", "127.0.0.1")
            ):
                raise ValueError("Set APP_URL to the public HTTPS origin")
            if self.demo_password or (db.database or "").endswith(("_demo", "_test")):
                raise ValueError("Demo credentials and databases are prohibited")
            secrets = [db.password, urlsplit(self.redis_url).password, self.metrics_token]
            if any(
                not secret
                or len(set(secret)) < 10
                or len(secret) < 24
                or any(
                    t in secret.lower()
                    for t in ("changeme", "example", "replace_me", "demopassword")
                )
                for secret in secrets
            ):
                raise ValueError("Generate independent database, Redis and metrics credentials")
            if len(set(secrets)) != len(secrets):
                raise ValueError("Secrets cannot be reused across services")
            if self.smtp_host and not self.smtp_starttls:
                raise ValueError("Production mail requires STARTTLS")
            if self.telegram_token and (
                len(self.telegram_webhook_secret) < 32
                or not self.telegram_webhook_url.startswith("https://")
                or not self.telegram_org_id
            ):
                raise ValueError(
                    "Telegram needs an organization, HTTPS and a strong webhook secret"
                )
        return self


settings = Settings()
