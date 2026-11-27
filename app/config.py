"""Environment-driven settings (no third-party settings library needed)."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

# Used only when SECRET_KEY is unset (dev): sessions and stored Twilio tokens won't survive a restart.
_EPHEMERAL_SECRET = secrets.token_hex(32)


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _num(name: str, default, cast):
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return cast(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # database
    database_url: str = "sqlite:///./bot.db"
    auto_create_tables: bool = True

    # azure openai
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_deployment: str = ""
    llm_temperature: float = 0.3
    llm_max_tokens: int = 450

    # twilio
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    validate_twilio_signature: bool = True
    public_base_url: str = ""
    default_business_slug: str = ""
    dry_run: bool = False

    # admin api
    admin_api_key: str = ""

    # crm
    crm_provider: str = "none"  # none | webhook | hubspot
    crm_webhook_url: str = ""
    crm_webhook_secret: str = ""
    hubspot_token: str = ""

    # accounts / website
    secret_key: str = ""
    signup_enabled: bool = True
    demo_enabled: bool = True
    demo_messages_per_hour: int = 40
    max_businesses_per_account: int = 5

    # behaviour
    history_window: int = 12
    faq_fast_path_threshold: float = 0.9
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.getenv
        return cls(
            database_url=e("DATABASE_URL", cls.database_url),
            auto_create_tables=_bool("AUTO_CREATE_TABLES", True),
            azure_openai_endpoint=e("AZURE_OPENAI_ENDPOINT", ""),
            azure_openai_api_key=e("AZURE_OPENAI_API_KEY", ""),
            azure_openai_api_version=e("AZURE_OPENAI_API_VERSION", cls.azure_openai_api_version),
            azure_openai_deployment=e("AZURE_OPENAI_DEPLOYMENT", ""),
            llm_temperature=_num("LLM_TEMPERATURE", 0.3, float),
            llm_max_tokens=_num("LLM_MAX_TOKENS", 450, int),
            twilio_account_sid=e("TWILIO_ACCOUNT_SID", ""),
            twilio_auth_token=e("TWILIO_AUTH_TOKEN", ""),
            validate_twilio_signature=_bool("VALIDATE_TWILIO_SIGNATURE", True),
            public_base_url=e("PUBLIC_BASE_URL", ""),
            default_business_slug=e("DEFAULT_BUSINESS_SLUG", ""),
            dry_run=_bool("DRY_RUN", False),
            admin_api_key=e("ADMIN_API_KEY", ""),
            crm_provider=e("CRM_PROVIDER", "none").strip().lower(),
            crm_webhook_url=e("CRM_WEBHOOK_URL", ""),
            crm_webhook_secret=e("CRM_WEBHOOK_SECRET", ""),
            hubspot_token=e("HUBSPOT_TOKEN", ""),
            secret_key=e("SECRET_KEY", ""),
            signup_enabled=_bool("SIGNUP_ENABLED", True),
            demo_enabled=_bool("DEMO_ENABLED", True),
            demo_messages_per_hour=_num("DEMO_MESSAGES_PER_HOUR", 40, int),
            max_businesses_per_account=_num("MAX_BUSINESSES_PER_ACCOUNT", 5, int),
            history_window=_num("HISTORY_WINDOW", 12, int),
            faq_fast_path_threshold=_num("FAQ_FAST_PATH_THRESHOLD", 0.9, float),
            log_level=e("LOG_LEVEL", "INFO").upper(),
        )

    @property
    def secret(self) -> str:
        return self.secret_key or _EPHEMERAL_SECRET

    @property
    def llm_configured(self) -> bool:
        return bool(
            self.azure_openai_endpoint
            and self.azure_openai_api_key
            and self.azure_openai_deployment
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
