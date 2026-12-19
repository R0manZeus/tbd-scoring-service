"""Environment-backed service configuration."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_env: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    database_url: str

    # Keycloak / OIDC. Token validation is performed in the service as well as at ingress.
    auth_enabled: bool = True
    oidc_issuer: str = ""
    oidc_jwks_url: str = ""
    oidc_audience: str = ""

    # Dapr pub/sub. Outbox rows are committed with macro data, then relayed separately.
    events_backend: Literal["dapr", "log"] = "dapr"
    dapr_host: str = "127.0.0.1"
    dapr_http_port: int = 3500
    pubsub_name: str = "kafka-pubsub"
    outbox_poll_seconds: float = 2.0
    gemini_app_id: str = "tbd-gemini-service"
    gemini_method: str = "v1/analyze/pair"

    @model_validator(mode="after")
    def validate_security(self):
        if self.app_env in {"staging", "production"}:
            if not self.auth_enabled:
                raise ValueError("AUTH_ENABLED must be true outside development/test")
            if not (self.oidc_issuer and self.oidc_jwks_url and self.oidc_audience):
                raise ValueError(
                    "OIDC_ISSUER, OIDC_JWKS_URL and OIDC_AUDIENCE are required outside development/test"
                )
            if self.events_backend != "dapr":
                raise ValueError("EVENTS_BACKEND must be dapr outside development/test")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
