"""Application settings loaded from environment variables (see .env.example)."""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _csv(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [v.strip() for v in value if v and v.strip()]
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "CyberGuard"
    log_level: str = "INFO"

    # --- Database / queue -------------------------------------------------------------
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/cyberguard"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    # "celery": scans run in the Celery worker (production). "inline": run in an API
    # background thread (local development without a worker, tests).
    scan_dispatch: Literal["celery", "inline"] = "celery"

    # --- Auth (Supabase) --------------------------------------------------------------
    supabase_url: str = ""
    # Legacy projects sign JWTs with HS256 using the project JWT secret. Newer projects use
    # asymmetric keys published at <SUPABASE_URL>/auth/v1/.well-known/jwks.json.
    supabase_jwt_secret: str = ""
    supabase_jwt_audience: str = "authenticated"
    supabase_service_role_key: str = ""  # optional: enables deleting the auth user on account deletion
    admin_emails: str = ""

    # --- Web ----------------------------------------------------------------------------
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"
    trusted_proxy_count: int = 0  # number of reverse proxies in front of the API
    # Header that carries the visitor's IP, set and overwritten by the edge proxy on every
    # request (e.g. CF-Connecting-IP on Render). Takes precedence over TRUSTED_PROXY_COUNT.
    # Leave empty unless every request reaches the API through that proxy.
    client_ip_header: str = ""
    expose_api_docs: bool = False

    # --- E-mail ----------------------------------------------------------------------
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "CyberGuard <no-reply@localhost>"
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    support_email: str = ""

    # --- Scanner ----------------------------------------------------------------------
    dns_resolvers: str = "1.1.1.1,8.8.8.8,9.9.9.9"
    dns_timeout_seconds: float = 4.0
    http_connect_timeout_seconds: float = 6.0
    http_read_timeout_seconds: float = 10.0
    http_total_timeout_seconds: float = 25.0
    http_max_body_bytes: int = 768 * 1024
    http_max_redirects: int = 5
    tls_scan_timeout_seconds: float = 60.0
    scan_total_timeout_seconds: float = 150.0
    # Optional egress proxy for scanner HTTP traffic (e.g. Smokescreen). When set, IP
    # pinning is delegated to the proxy, which must itself enforce public-only egress.
    scanner_http_proxy: str = ""
    # Optional CA bundle for a TLS-inspecting egress proxy. Leave empty in production.
    scanner_ca_bundle: str = ""
    scanner_extra_blocked_cidrs: str = ""
    scanner_user_agent: str = "CyberGuardScanner/1.0 (+security assessment; authorized by domain owner)"
    scan_domain_cooldown_seconds: int = 90

    # --- Rate limits (requests per window) ---------------------------------------------
    rate_limit_scans_per_hour: int = 30
    rate_limit_public_check_per_hour: int = 15
    rate_limit_support_per_hour: int = 5
    rate_limit_verify_per_hour: int = 30
    rate_limit_api_per_minute: int = 240

    # --- Billing ------------------------------------------------------------------------
    billing_provider: str = "manual"
    billing_manual_instructions: str = (
        "An invoice will be issued to your company details. Payment by bank transfer. "
        "Your plan is activated as soon as payment is confirmed."
    )

    # --- Monitoring ------------------------------------------------------------------
    notify_score_drop_threshold: int = 10
    cert_expiry_alert_days: int = 14

    @field_validator("supabase_url", "frontend_url")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        # Hosting providers (Render, Heroku, Supabase) hand out postgres:// or postgresql://
        # URLs; SQLAlchemy needs the driver named to use psycopg 3.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("client_ip_header")
    @classmethod
    def _header_name(cls, v: str) -> str:
        v = v.strip()
        if v and not re.fullmatch(r"[A-Za-z0-9-]{1,64}", v):
            raise ValueError("CLIENT_IP_HEADER must be a plain HTTP header name")
        return v.lower()

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def cors_origin_list(self) -> list[str]:
        return _csv(self.cors_origins)

    @property
    def admin_email_list(self) -> list[str]:
        return [e.lower() for e in _csv(self.admin_emails)]

    @property
    def dns_resolver_list(self) -> list[str]:
        return _csv(self.dns_resolvers)

    @property
    def extra_blocked_cidr_list(self) -> list[str]:
        return _csv(self.scanner_extra_blocked_cidrs)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    supabase_jwks_cache_seconds: int = Field(default=600)

    def production_problems(self) -> list[str]:
        """Settings that make a production deployment unsafe or non-functional. Names only, never values."""
        if not self.is_production:
            return []
        problems: list[str] = []
        if not self.supabase_url:
            problems.append("SUPABASE_URL is required (sign-in and token verification)")
        if not self.frontend_url.startswith("https://"):
            problems.append("FRONTEND_URL must be an https:// URL")
        if any(not o.startswith("https://") for o in self.cors_origin_list) or not self.cors_origin_list:
            problems.append("CORS_ORIGINS must list only https:// origins")
        if "postgres:postgres@" in self.database_url or "change-me" in self.database_url:
            problems.append("DATABASE_URL still uses a default or example password")
        if self.scan_dispatch != "celery":
            problems.append("SCAN_DISPATCH must be 'celery' (run the worker and beat services)")
        if self.supabase_jwt_secret and len(self.supabase_jwt_secret) < 32:
            problems.append("SUPABASE_JWT_SECRET is too short: use the project's real JWT secret or leave it empty")
        if self.scanner_ca_bundle:
            problems.append("SCANNER_CA_BUNDLE must be empty: certificate checks would trust a non-public CA")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
