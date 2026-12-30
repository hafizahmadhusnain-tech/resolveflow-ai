from typing import Literal, Self
from uuid import UUID

from pydantic import AnyHttpUrl, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )
    database_url: SecretStr
    tenant_id: UUID | None = None
    requests_per_minute: int = Field(default=240, ge=1, le=10000)
    uploads_per_minute: int = Field(default=12, ge=1, le=1000)
    auth_mode: Literal["demo", "supabase", "showcase"] = "supabase"
    demo_token: SecretStr | None = None
    gmail_access_token: SecretStr | None = None
    supabase_url: AnyHttpUrl | None = None
    supabase_publishable_key: str | None = None

    @model_validator(mode="after")
    def validate_config(self) -> Self:
        url = make_url(self.database_url.get_secret_value())
        if url.drivername != "postgresql+psycopg" or not url.database:
            raise ValueError("Use postgresql+psycopg and specify a database")
        if self.auth_mode == "showcase":
            if any(
                (
                    self.tenant_id,
                    self.demo_token,
                    self.gmail_access_token,
                    self.supabase_url,
                    self.supabase_publishable_key,
                )
            ):
                raise ValueError(
                    "Showcase requires a dedicated synthetic database and no integrations"
                )
            if url.host not in {"localhost", "127.0.0.1", "db"} and url.query.get(
                "sslmode"
            ) not in {"require", "verify-ca", "verify-full"}:
                raise ValueError("Cloud demo requires TLS")
            return self
        if self.auth_mode == "demo":
            if self.tenant_id is not None:
                raise ValueError("Demo databases cannot be assigned a tenant")
            if not self.demo_token or len(self.demo_token.get_secret_value()) < 32:
                raise ValueError(
                    "Demo requires a random token of at least 32 characters"
                )
        elif not self.tenant_id or not self.tenant_id.int:
            raise ValueError("Set TENANT_ID to a nonzero organization UUID")
        elif (
            not self.supabase_url
            or self.supabase_url.scheme != "https"
            or self.supabase_url.path != "/"
            or self.supabase_url.query
            or self.supabase_url.fragment
            or self.supabase_url.username
            or self.supabase_url.password
        ):
            raise ValueError("Expected HTTPS Supabase project origin")
        return self

    @property
    def workspace(self) -> str:
        return self.auth_mode if self.auth_mode != "supabase" else str(self.tenant_id)
