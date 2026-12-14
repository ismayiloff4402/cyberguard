"""ORM models. Every tenant-owned table has an ``org_id`` column used for isolation."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, new_uuid, utcnow

SEVERITIES = ("critical", "high", "medium", "low", "info")
FINDING_STATUSES = ("pass", "fail", "info", "not_assessed")
SCAN_STATUSES = ("queued", "running", "completed", "failed")


class Plan(Base):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="AZN", nullable=False)
    price_monthly: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    price_yearly: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    max_domains: Mapped[int] = mapped_column(Integer, nullable=False)
    manual_scans_per_month: Mapped[int] = mapped_column(Integer, nullable=False)
    monitoring_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_monitoring_interval_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    report_level: Mapped[str] = mapped_column(String(16), default="basic", nullable=False)  # basic|detailed
    history_comparison: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    history_retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    priority_support: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    features: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)  # marketing bullets
    provider_price_ids: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (CheckConstraint("report_level in ('basic','detailed')", name="report_level"),)


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    plan_code: Mapped[str] = mapped_column(ForeignKey("plans.code"), default="free", nullable=False)
    subscription_status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    billing_cycle: Mapped[str | None] = mapped_column(String(16), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    billing_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Notification preferences (organization-wide)
    notify_new_critical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_score_drop: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_cert_expiry: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_scan_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    score_drop_threshold: Mapped[int] = mapped_column(Integer, default=10, nullable=False)

    plan: Mapped[Plan] = relationship(lazy="joined")
    memberships: Mapped[list[Membership]] = relationship(back_populates="organization", cascade="all, delete-orphan")


class User(TimestampMixin, Base):
    __tablename__ = "users"

    # Equal to Supabase auth.users.id (JWT "sub").
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_disabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (CheckConstraint("language in ('en','az')", name="language"),)


class Membership(TimestampMixin, Base):
    __tablename__ = "memberships"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), default="owner", nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")

    __table_args__ = (
        UniqueConstraint("org_id", "user_id", name="uq_membership_org_user"),
        CheckConstraint("role in ('owner','admin','member')", name="role"),
    )


class Domain(TimestampMixin, Base):
    __tablename__ = "domains"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    hostname: Mapped[str] = mapped_column(String(253), nullable=False)
    label: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    verification_token: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_verification_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    authorization_attested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    authorization_attested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    monitoring_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    monitoring_interval_hours: Mapped[int] = mapped_column(Integer, default=168, nullable=False)
    next_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dkim_selectors: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)

    __table_args__ = (UniqueConstraint("org_id", "hostname", name="uq_domain_org_hostname"),)


class Scan(TimestampMixin, Base):
    __tablename__ = "scans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    domain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("domains.id", ondelete="CASCADE"), nullable=False)
    hostname: Mapped[str] = mapped_column(String(253), nullable=False)
    trigger: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)  # manual|scheduled
    profile: Mapped[str] = mapped_column(String(16), default="baseline", nullable=False)  # baseline|extended
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grade: Mapped[str | None] = mapped_column(String(2), nullable=True)
    score_breakdown: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    severity_counts: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    summary: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    comparison: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    previous_scan_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    findings: Mapped[list[Finding]] = relationship(back_populates="scan", cascade="all, delete-orphan", order_by="Finding.sort_key")

    __table_args__ = (
        Index("ix_scans_domain_created", "domain_id", "created_at"),
        Index("ix_scans_org_created", "org_id", "created_at"),
        CheckConstraint("status in ('queued','running','completed','failed')", name="status"),
    )


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(64), nullable=False)  # outcome key, e.g. web.hsts.missing
    check: Mapped[str] = mapped_column(String(48), nullable=False)  # check group, e.g. web.hsts
    category: Mapped[str] = mapped_column(String(16), nullable=False)  # web|tls|dns|email
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    deduction: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sort_key: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    params: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)

    scan: Mapped[Scan] = relationship(back_populates="findings")


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    domain_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("domains.id", ondelete="CASCADE"), nullable=True)
    scan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scans.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    details: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    email_status: Mapped[str] = mapped_column(String(24), default="not_sent", nullable=False)


class EmailLog(TimestampMixin, Base):
    __tablename__ = "email_log"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    recipient: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    template: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # sent|failed|skipped_unconfigured
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class UsageEvent(TimestampMixin, Base):
    __tablename__ = "usage_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    details: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)

    __table_args__ = (Index("ix_usage_org_kind_created", "org_id", "kind", "created_at"),)


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
    details: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)


class SupportTicket(TimestampMixin, Base):
    __tablename__ = "support_tickets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    company: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)  # open|in_progress|closed


class BillingRequest(TimestampMixin, Base):
    __tablename__ = "billing_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    plan_code: Mapped[str] = mapped_column(ForeignKey("plans.code"), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False)  # monthly|yearly
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)  # pending|approved|rejected|canceled
    company_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    tax_id: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    invoice_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    admin_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


__all__ = [
    "Plan", "Organization", "User", "Membership", "Domain", "Scan", "Finding", "Notification",
    "EmailLog", "UsageEvent", "AuditLog", "SupportTicket", "BillingRequest",
    "SEVERITIES", "FINDING_STATUSES", "SCAN_STATUSES",
]
