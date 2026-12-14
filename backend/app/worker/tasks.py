"""Background tasks: scan execution, monitoring scheduler, retention, subscription expiry."""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.logging import log_event
from app.core.ratelimit import get_limiter
from app.db.session import session_scope
from app.models import Domain, Organization, Plan, Scan
from app.services.plans import effective_plan
from app.services.scans import create_scan, has_active_scan, process_scan, refund_manual_scan
from app.services.usage import record_usage
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="cyberguard.run_scan", bind=True, max_retries=0)
def run_scan_task(self, scan_id: str) -> None:
    process_scan(scan_id)


def enqueue_due_scans_impl(now: datetime | None = None, limit: int = 50) -> list[str]:
    """Queue scheduled scans for verified, monitored domains whose next run is due."""
    now = now or datetime.now(UTC)
    queued: list[str] = []
    with session_scope() as db:
        domains = db.scalars(
            select(Domain).where(
                Domain.monitoring_enabled.is_(True), Domain.verified_at.is_not(None),
                Domain.next_scan_at.is_not(None), Domain.next_scan_at <= now,
            ).order_by(Domain.next_scan_at).limit(limit).with_for_update(skip_locked=True)
        ).all()
        for domain in domains:
            org = db.get(Organization, domain.org_id)
            plan = effective_plan(db, org)
            if not plan.monitoring_enabled:
                domain.monitoring_enabled = False
                domain.next_scan_at = None
                continue
            interval = max(domain.monitoring_interval_hours, plan.min_monitoring_interval_hours or 24)
            domain.monitoring_interval_hours = interval
            if has_active_scan(db, domain.id):
                domain.next_scan_at = now + timedelta(minutes=30)
                continue
            # Same global per-target cooldown as manual scans: a site is never assessed in quick succession,
            # even when several accounts monitor it.
            if not get_limiter().acquire_lock(f"target:{domain.hostname}", get_settings().scan_domain_cooldown_seconds):
                domain.next_scan_at = now + timedelta(minutes=5)
                continue
            scan = create_scan(db, domain, trigger="scheduled")
            # provisional next run; finalised when the scan completes
            domain.next_scan_at = now + timedelta(hours=interval)
            record_usage(db, "scan.scheduled", org_id=org.id, details={"domain_id": str(domain.id)})
            queued.append(str(scan.id))
    for scan_id in queued:
        run_scan_task.delay(scan_id)
    if queued:
        log_event(logger, "monitoring.enqueued", count=len(queued))
    return queued


@celery_app.task(name="cyberguard.enqueue_due_scans")
def enqueue_due_scans() -> int:
    return len(enqueue_due_scans_impl())


@celery_app.task(name="cyberguard.retention_cleanup")
def retention_cleanup() -> int:
    """Delete scans older than the organization's plan retention window."""
    removed = 0
    now = datetime.now(UTC)
    with session_scope() as db:
        for org in db.scalars(select(Organization)).all():
            plan: Plan = effective_plan(db, org)
            cutoff = now - timedelta(days=plan.history_retention_days)
            res = db.execute(delete(Scan).where(Scan.org_id == org.id, Scan.created_at < cutoff))
            removed += res.rowcount or 0
        # stuck scans (worker crash) are marked failed after 30 minutes
        stuck = db.scalars(select(Scan).where(Scan.status.in_(("queued", "running")),
                                              Scan.created_at < now - timedelta(minutes=30))).all()
        for scan in stuck:
            scan.status, scan.error, scan.finished_at = "failed", "The assessment timed out.", now
            refund_manual_scan(db, scan)
    log_event(logger, "retention.cleanup", removed=removed)
    return removed


@celery_app.task(name="cyberguard.expire_subscriptions")
def expire_subscriptions() -> int:
    """Downgrade organizations whose paid period ended; disable monitoring beyond plan limits."""
    now = datetime.now(UTC)
    changed = 0
    with session_scope() as db:
        orgs = db.scalars(select(Organization).where(Organization.plan_code != "free",
                                                     Organization.current_period_end.is_not(None),
                                                     Organization.current_period_end < now)).all()
        for org in orgs:
            org.plan_code = "free"
            org.billing_cycle = None
            for d in db.scalars(select(Domain).where(Domain.org_id == org.id)).all():
                d.monitoring_enabled = False
                d.next_scan_at = None
            changed += 1
    return changed
