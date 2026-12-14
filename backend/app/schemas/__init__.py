"""Request bodies. All user input is validated here (types, lengths, enums)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.scanner.email_checks import valid_selector


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DomainCreate(_Model):
    hostname: str = Field(min_length=3, max_length=300)
    label: str = Field(default="", max_length=120)
    authorization_confirmed: bool

    @field_validator("authorization_confirmed")
    @classmethod
    def must_confirm(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must confirm that you own or are authorized to assess this domain.")
        return v


class DomainUpdate(_Model):
    label: str | None = Field(default=None, max_length=120)
    monitoring_enabled: bool | None = None
    monitoring_interval_hours: int | None = Field(default=None, ge=1, le=720)
    dkim_selectors: list[str] | None = Field(default=None, max_length=10)

    @field_validator("dkim_selectors")
    @classmethod
    def check_selectors(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        cleaned = []
        for s in v:
            s = s.strip().lower()
            if not s:
                continue
            if not valid_selector(s):
                raise ValueError(f"Invalid DKIM selector: {s[:40]}")
            if s not in cleaned:
                cleaned.append(s)
        return cleaned


class VerifyRequest(_Model):
    method: Literal["dns", "http"]


class MeUpdate(_Model):
    full_name: str | None = Field(default=None, max_length=120)
    language: Literal["en", "az"] | None = None
    email_notifications: bool | None = None


class OrgUpdate(_Model):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    notify_new_critical: bool | None = None
    notify_score_drop: bool | None = None
    notify_cert_expiry: bool | None = None
    notify_scan_completed: bool | None = None
    score_drop_threshold: int | None = Field(default=None, ge=1, le=50)


class CheckoutRequest(_Model):
    plan_code: str = Field(min_length=1, max_length=32)
    cycle: Literal["monthly", "yearly"] = "monthly"
    company_name: str = Field(default="", max_length=200)
    tax_id: str = Field(default="", max_length=32, pattern=r"^[0-9A-Za-z\- ]*$")


class SupportRequest(_Model):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    company: str = Field(default="", max_length=160)
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=5000)
    website: str = Field(default="", max_length=200)  # honeypot: must stay empty


class PublicEmailCheck(_Model):
    domain: str = Field(min_length=3, max_length=300)


class AdminOrgUpdate(_Model):
    plan_code: str | None = Field(default=None, max_length=32)
    subscription_status: Literal["active", "trialing", "past_due", "canceled"] | None = None
    current_period_end: datetime | None = None
    name: str | None = Field(default=None, max_length=120)


class AdminPlanUpdate(_Model):
    name: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    price_monthly: Decimal | None = Field(default=None, ge=0, le=100000)
    price_yearly: Decimal | None = Field(default=None, ge=0, le=1000000)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    max_domains: int | None = Field(default=None, ge=1, le=1000)
    manual_scans_per_month: int | None = Field(default=None, ge=0, le=100000)
    monitoring_enabled: bool | None = None
    min_monitoring_interval_hours: int | None = Field(default=None, ge=1, le=720)
    email_notifications: bool | None = None
    report_level: Literal["basic", "detailed"] | None = None
    history_comparison: bool | None = None
    history_retention_days: int | None = Field(default=None, ge=1, le=3650)
    priority_support: bool | None = None
    is_active: bool | None = None
    features: list[str] | None = Field(default=None, max_length=15)


class BillingDecision(_Model):
    note: str = Field(default="", max_length=1000)
    invoice_number: str | None = Field(default=None, max_length=64)


class TicketUpdate(_Model):
    status: Literal["open", "in_progress", "closed"]


class AdminUserUpdate(_Model):
    is_disabled: bool | None = None
    is_platform_admin: bool | None = None
