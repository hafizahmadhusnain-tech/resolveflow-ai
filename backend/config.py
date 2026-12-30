from typing import Literal, Self

from pydantic import AnyHttpUrl, SecretStr, model_validator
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
    auth_mode: Literal["demo", "supabase"] = "supabase"
    demo_token: SecretStr | None = None
    gmail_access_token: SecretStr | None = None
    supabase_url: AnyHttpUrl | None = None
    supabase_publishable_key: str | None = None

    @model_validator(mode="after")
    def validate_config(self) -> Self:
        url = make_url(self.database_url.get_secret_value())
        if url.drivername != "postgresql+psycopg" or not url.database:
            raise ValueError("Use postgresql+psycopg and specify a database")
        if self.auth_mode == "demo":
            if not self.demo_token or len(self.demo_token.get_secret_value()) < 32:
                raise ValueError(
                    "Demo requires a random token of at least 32 characters"
                )
        elif (
            not self.supabase_url
            or self.supabase_url.scheme != "https"
            or self.supabase_url.path != "/"
            or self.supabase_url.query
            or self.supabase_url.fragment
            or self.supabase_url.username
        ):
            raise ValueError("Expected HTTPS Supabase project origin")
        return self
