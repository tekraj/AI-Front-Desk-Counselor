"""Application settings loaded from environment variables (12-factor).

Every environment-specific value lives here; nothing is hard-coded elsewhere.
List values accept either JSON (``["a","b"]``) or comma-separated strings.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

CsvList = Annotated[list[str], NoDecode]


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("["):
            import json

            return json.loads(value)
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


_PRODUCTION_SECRETS = (
    "secret_key",
    "field_encryption_key",
    "centrifugo_api_key",
    "centrifugo_token_hmac_secret",
    "ari_password",
)


def _is_placeholder(value: SecretStr | None) -> bool:
    raw = value.get_secret_value() if value is not None else ""
    return not raw or raw.startswith(("change-me", "replace-with"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------ app
    app_name: str = "FrontDesk API Gateway"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    log_json: bool = True
    docs_enabled: bool = True

    # ------------------------------------------------------------- security
    secret_key: SecretStr = Field(..., min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "frontdesk-api"
    access_token_expire_minutes: int = Field(15, ge=1, le=1440)
    refresh_token_expire_days: int = Field(7, ge=1, le=90)
    refresh_cookie_name: Literal["fd_refresh"] = "fd_refresh"
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    refresh_cookie_domain: str | None = None
    field_encryption_key: SecretStr = Field(
        ..., description="Fernet key used to encrypt SIP secrets at rest"
    )
    service_api_keys: CsvList = Field(
        default_factory=list,
        description="API keys for internal services (future agents / voice gateway)",
    )
    cors_origins: CsvList = Field(default_factory=lambda: ["http://localhost:3000"])
    trusted_proxies: CsvList = Field(default_factory=list)
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15
    password_min_length: int = 10

    # ------------------------------------------------------------- database
    database_url: str = "postgresql+asyncpg://frontdesk:frontdesk@localhost:5432/frontdesk"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_echo: bool = False

    # ---------------------------------------------------------------- redis
    redis_url: str = "redis://localhost:6379/0"

    # -------------------------------------------------------------- storage
    storage_dir: Path = Path("./storage")
    max_upload_size_mb: int = Field(25, ge=1, le=1024)
    allowed_upload_extensions: CsvList = Field(
        default_factory=lambda: [
            "pdf",
            "doc",
            "docx",
            "xls",
            "xlsx",
            "ppt",
            "pptx",
            "txt",
            "md",
            "csv",
            "rtf",
            "odt",
            "ods",
            "odp",
            "html",
            "json",
        ]
    )

    # ----------------------------------------------------------- centrifugo
    centrifugo_api_url: str = "http://localhost:8001/api"
    centrifugo_api_key: SecretStr = SecretStr("")
    centrifugo_token_hmac_secret: SecretStr = SecretStr("")
    centrifugo_public_url: str = "ws://localhost:8001/connection/websocket"
    realtime_token_ttl_seconds: int = 3600

    # --------------------------------------------------------- event stream
    event_stream_key: str = "fd:events"
    event_stream_maxlen: int = 100_000
    realtime_relay_enabled: bool = True
    realtime_relay_group: str = "realtime-relay"

    # ------------------------------------------------------------ telephony
    telephony_enabled: bool = True
    ari_url: str = "http://localhost:8088/ari"
    ari_username: str = "frontdesk"
    ari_password: SecretStr = SecretStr("")
    ari_app: str = "frontdesk"
    sip_ws_url: str = "ws://localhost:8088/ws"
    sip_domain: str = "localhost"
    sip_ice_servers: CsvList = Field(default_factory=lambda: ["stun:stun.l.google.com:19302"])
    extension_range_start: int = 1000
    extension_range_end: int = 1999
    telephony_blocked_prefixes: CsvList = Field(
        # Nepal emergency/short codes and international/premium prefixes.
        default_factory=lambda: ["100", "101", "102", "103", "104", "112", "911", "00", "1098"]
    )
    telephony_allowlist_enabled: bool = False
    telephony_allowlist: CsvList = Field(default_factory=list)
    outbound_calls_per_user_per_minute: int = 5
    telephony_inbound_route: Literal["operators", "ai"] = "operators"
    telephony_originate_timeout: int = 30
    # Trunk used when no gateway *device* is the default outbound route:
    # "dongle:<name>" for a chan_dongle USB modem, or the name of a PJSIP
    # endpoint defined in infrastructure/pbx/custom/pjsip_trunks.conf (ITSP).
    telephony_static_trunk: str = Field("", pattern=r"^$|^(dongle:)?[A-Za-z0-9_-]{1,32}$")
    recordings_dir: Path = Path("./recordings")

    # --------------------------------------------------------------- speech
    speech_service_url: str = "http://localhost:8002"
    speech_service_api_key: SecretStr = SecretStr("")
    speech_timeout_seconds: float = 120.0
    max_stt_upload_mb: int = 20
    max_tts_chars: int = 2000

    # ---------------------------------------------------------- public chat
    public_chat_enabled: bool = True
    public_chat_allowed_origins: CsvList = Field(default_factory=lambda: ["http://localhost:3000"])
    public_chat_rate_limit_per_minute: int = 30

    # ------------------------------------------------------------ bootstrap
    first_admin_email: str | None = None
    first_admin_password: SecretStr | None = None
    first_admin_name: str = "System Administrator"

    @field_validator(
        "service_api_keys",
        "cors_origins",
        "trusted_proxies",
        "allowed_upload_extensions",
        "sip_ice_servers",
        "telephony_blocked_prefixes",
        "telephony_allowlist",
        "public_chat_allowed_origins",
        mode="before",
    )
    @classmethod
    def _csv(cls, value: object) -> object:
        return _split_csv(value)

    @field_validator("allowed_upload_extensions")
    @classmethod
    def _normalise_ext(cls, value: list[str]) -> list[str]:
        return sorted({v.lower().lstrip(".") for v in value})

    @model_validator(mode="after")
    def _production_guards(self) -> Settings:
        if self.environment == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if not self.refresh_cookie_secure:
                raise ValueError("REFRESH_COOKIE_SECURE must be true in production")
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origins are not allowed in production")
            placeholders = [
                name
                for name in _PRODUCTION_SECRETS
                if _is_placeholder(getattr(self, name))
                and (name != "ari_password" or self.telephony_enabled)
            ]
            if placeholders:
                raise ValueError(
                    "Placeholder or empty secrets in production: "
                    + ", ".join(n.upper() for n in placeholders)
                    + " (run scripts/generate-secrets.sh)"
                )
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
