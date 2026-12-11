from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """All configuration, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    app_env: str = "development"
    database_url: str
    secret_key: str
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:3000"

    # Frontend pages the payment provider redirects the customer to.
    frontend_url: str = "http://localhost:3000"

    # Payments (Stripe Checkout). Leave unset in development; checkout then fails with 503.
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None

    currency: str = "usd"
    shipping_fee: Decimal = Decimal("5.00")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
