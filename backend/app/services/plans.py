"""Plan catalogue defaults and limit enforcement.

Plans are stored in the ``plans`` table (seeded by the initial migration) so prices and limits
can be changed by an administrator without a deployment. ``DEFAULT_PLANS`` is the seed.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Domain, Organization, Plan, UsageEvent

DEFAULT_PLANS: list[dict] = [
    {
        "code": "free", "name": "Free", "sort_order": 0, "currency": "AZN",
        "description": "Check one domain and learn where you stand.",
        "price_monthly": Decimal("0"), "price_yearly": Decimal("0"),
        "max_domains": 1, "manual_scans_per_month": 10,
        "monitoring_enabled": False, "min_monitoring_interval_hours": None,
        "email_notifications": False, "report_level": "basic", "history_comparison": False,
        "history_retention_days": 30, "priority_support": False,
        "features": ["1 domain", "10 manual scans per month", "Website, TLS, DNS and e-mail checks", "Basic PDF report (EN/AZ)"],
    },
    {
        "code": "business", "name": "Business", "sort_order": 1, "currency": "AZN",
        "description": "Continuous monitoring for small businesses.",
        "price_monthly": Decimal("29"), "price_yearly": Decimal("290"),
        "max_domains": 5, "manual_scans_per_month": 150,
        "monitoring_enabled": True, "min_monitoring_interval_hours": 24,
        "email_notifications": True, "report_level": "detailed", "history_comparison": False,
        "history_retention_days": 365, "priority_support": False,
        "features": ["Up to 5 domains", "Daily or weekly scheduled monitoring", "E-mail alerts on important changes",
                     "Detailed PDF reports (EN/AZ)", "Previous vs current comparison", "1 year history"],
    },
    {
        "code": "pro", "name": "Pro", "sort_order": 2, "currency": "AZN",
        "description": "Frequent monitoring and full history for growing companies and agencies.",
        "price_monthly": Decimal("79"), "price_yearly": Decimal("790"),
        "max_domains": 20, "manual_scans_per_month": 600,
        "monitoring_enabled": True, "min_monitoring_interval_hours": 6,
        "email_notifications": True, "report_level": "detailed", "history_comparison": True,
        "history_retention_days": 730, "priority_support": True,
        "features": ["Up to 20 domains", "Monitoring every 6 hours", "E-mail alerts", "Detailed PDF reports (EN/AZ)",
                     "Historical comparisons between any scans", "2 years history", "Priority support"],
    },
]

MONITORING_INTERVALS = [6, 12, 24, 72, 168]


class LimitError(Exception):
    """Raised when an action exceeds the organization's plan."""

    def __init__(self, message: str, code: str = "plan_limit"):
        super().__init__(message)
        self.code = code


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def domain_count(db: Session, org_id) -> int:
    return db.scalar(select(func.count()).select_from(Domain).where(Domain.org_id == org_id)) or 0


def manual_scans_this_month(db: Session, org_id) -> int:
    """Manual assessments this calendar month. Failed assessments are refunded and do not count."""
    def count(kind: str) -> int:
        return db.scalar(
            select(func.count()).select_from(UsageEvent).where(
                UsageEvent.org_id == org_id, UsageEvent.kind == kind, UsageEvent.created_at >= month_start()
            )
        ) or 0

    return max(0, count("scan.manual") - count("scan.manual_refunded"))


def effective_plan(db: Session, org: Organization) -> Plan:
    """Plan in force: falls back to Free if a paid period has lapsed."""
    plan = org.plan
    if plan.code != "free" and org.current_period_end and org.current_period_end < datetime.now(UTC):
        free = db.get(Plan, "free")
        if free:
            return free
    if org.subscription_status not in ("active", "trialing"):
        free = db.get(Plan, "free")
        if free:
            return free
    return plan


def ensure_can_add_domain(db: Session, org: Organization) -> None:
    plan = effective_plan(db, org)
    if domain_count(db, org.id) >= plan.max_domains:
        raise LimitError(f"Your {plan.name} plan allows {plan.max_domains} domain(s). Upgrade to add more.")


def ensure_can_scan_manually(db: Session, org: Organization) -> None:
    plan = effective_plan(db, org)
    if manual_scans_this_month(db, org.id) >= plan.manual_scans_per_month:
        raise LimitError(f"You have used all {plan.manual_scans_per_month} manual scans included in your {plan.name} plan this month.")


def validate_monitoring_interval(plan: Plan, hours: int) -> None:
    if not plan.monitoring_enabled:
        raise LimitError("Scheduled monitoring is available on the Business and Pro plans.")
    if hours not in MONITORING_INTERVALS:
        raise LimitError("Unsupported monitoring interval.", code="invalid")
    if plan.min_monitoring_interval_hours and hours < plan.min_monitoring_interval_hours:
        raise LimitError(f"Your {plan.name} plan allows monitoring at most every {plan.min_monitoring_interval_hours} hours.")


def usage_summary(db: Session, org: Organization) -> dict:
    plan = effective_plan(db, org)
    return {
        "domains_used": domain_count(db, org.id),
        "domains_limit": plan.max_domains,
        "manual_scans_used": manual_scans_this_month(db, org.id),
        "manual_scans_limit": plan.manual_scans_per_month,
        "period_start": month_start().isoformat(),
    }
