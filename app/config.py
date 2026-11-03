from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "BudgetManager"
    frontend_url: str
    smtp_host: str
    smtp_port: int = 587
    smtp_security: Literal["ssl", "starttls", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: str
    mail_from_name: str = "BudgetManager"

    database_url: str
    redis_url: str
    secret_key: str
    debug: bool = False

    celery_broker_url: str

    jwt_algorithm: str = "RS256"
    access_token_expires_minutes: int = 15
    refresh_token_expires_days: int = 7

    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "strict"
    refresh_cookie_max_age: int = 60 * 60 * 24 * 7

    cors_origins: str = "http://localhost"

    @property
    def private_key(self) -> str:
        return Path("certs/private.pem").read_text()

    @property
    def public_key(self) -> str:
        return Path("certs/public.pem").read_text()

    @property
    def cors_origins_list(self):
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @model_validator(mode="after")
    def _check_smtp(self):
        if self.smtp_security == "none" and self.smtp_username:
            raise ValueError("SMTP credentials require starttls or ssl")
        return self

settings = Settings()
