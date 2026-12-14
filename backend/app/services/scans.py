"""Scan lifecycle: queueing, dispatch to the worker, execution and persistence."""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import log_event
from app.db.session import session_scope
from app.models import Domain, Finding, Organization, Scan
from app.scanner.netguard import TargetValidationError
from app.scanner.orchestrator import execute_scan
from app.services.comparison import compare_findings
from app.services.notifications import process_scan_notifications
from app.services.usage import record_usage

logger = logging.getLogger(__name__)


def scan_profile_for(domain: Domain) -> str:
    return "extended" if domain.verified_at else "baseline"


def create_scan(db: Session, domain: Domain, *, trigger: str, user_id=None) -> Scan:
    scan = Scan(
        org_id=domain.org_id,
        domain_id=domain.id,
        hostname=domain.hostname,
        trigger=trigger,
        profile=scan_profile_for(domain),
        requested_by=user_id,
        status="queued",
    )
    db.add(scan)
    db.flush()
    return scan


def has_active_scan(db: Session, domain_id) -> bool:
    cutoff = datetime.now(UTC) - timedelta(minutes=15)
    return db.scalar(
        select(Scan.id).where(Scan.domain_id == domain_id, Scan.status.in_(("queued", "running")), Scan.created_at >= cutoff).limit(1)
    ) is not None


def dispatch_scan(scan_id: uuid.UUID) -> None:
    settings = get_settings()
    if settings.scan_dispatch == "celery":
        from app.worker.tasks import run_scan_task

        run_scan_task.delay(str(scan_id))
    else:
        threading.Thread(target=process_scan, args=(scan_id,), daemon=True, name=f"scan-{scan_id}").start()


def previous_completed_scan(db: Session, scan: Scan) -> Scan | None:
    return db.scalar(
        select(Scan).where(
            Scan.domain_id == scan.domain_id, Scan.status == "completed", Scan.id != scan.id,
            Scan.created_at < scan.created_at,
        ).order_by(Scan.created_at.desc()).limit(1)
    )


def process_scan(scan_id: uuid.UUID | str, executor=None) -> None:
    executor = executor or execute_scan
    scan_id = uuid.UUID(str(scan_id))
    with session_scope() as db:
        scan = db.get(Scan, scan_id)
        if scan is None or scan.status != "queued":
            return
        domain = db.get(Domain, scan.domain_id)
        if domain is None:
            scan.status, scan.error = "failed", "Domain was removed"
            return
        scan.status = "running"
        scan.started_at = datetime.now(UTC)
        hostname, profile, selectors = scan.hostname, scan.profile, list(domain.dkim_selectors or [])

    log_event(logger, "scan.started", scan_id=str(scan_id), profile=profile)
    try:
        outcome = executor(hostname, extended=(profile == "extended"), dkim_selectors=selectors)
    except TargetValidationError as exc:
        _fail(scan_id, f"Invalid target: {exc}")
        return
    except Exception as exc:  # noqa: BLE001 - never expose internals to customers
        logger.exception("scan failed", extra={"fields": {"scan_id": str(scan_id), "error": type(exc).__name__}})
        _fail(scan_id, "The assessment could not be completed. Please try again later.")
        return

    with session_scope() as db:
        scan = db.get(Scan, scan_id)
        if scan is None:
            return
        domain = db.get(Domain, scan.domain_id)
        org = db.get(Organization, scan.org_id)
        previous = previous_completed_scan(db, scan)
        for f in outcome.findings:
            db.add(Finding(
                scan_id=scan.id, org_id=scan.org_id, key=f.key, check=f.check, category=f.category,
                status=f.status, severity=f.severity, deduction=f.deduction, sort_key=f.sort_key,
                params=f.params, evidence=f.evidence,
            ))
        scan.score = outcome.score.score
        scan.grade = outcome.score.grade
        scan.severity_counts = outcome.score.severity_counts
        scan.score_breakdown = outcome.score.breakdown
        summary = dict(outcome.summary)
        summary["duration_seconds"] = outcome.duration_seconds
        scan.summary = summary
        if previous is not None:
            scan.previous_scan_id = previous.id
            scan.comparison = compare_findings(previous.findings, outcome.findings, previous.score, outcome.score.score)
        else:
            scan.comparison = {"previous_score": None, "score_delta": None, "new_issues": [], "resolved_issues": []}
        scan.status = "completed"
        scan.finished_at = datetime.now(UTC)
        if domain is not None:
            domain.last_scan_at = scan.finished_at
            domain.last_score = scan.score
            if scan.trigger == "scheduled" and domain.monitoring_enabled:
                domain.next_scan_at = scan.finished_at + timedelta(hours=domain.monitoring_interval_hours)
            db.flush()
            if org is not None:
                try:
                    process_scan_notifications(db, scan, domain, org)
                except Exception:  # noqa: BLE001 - alerts must not lose scan results
                    logger.exception("notification processing failed", extra={"fields": {"scan_id": str(scan_id)}})
    log_event(logger, "scan.completed", scan_id=str(scan_id), score=outcome.score.score)


def refund_manual_scan(db, scan: Scan) -> None:
    """A failed manual assessment does not count towards the monthly limit."""
    if scan.trigger == "manual":
        record_usage(db, "scan.manual_refunded", org_id=scan.org_id, user_id=scan.requested_by,
                     details={"scan_id": str(scan.id)})


def _fail(scan_id: uuid.UUID, message: str) -> None:
    with session_scope() as db:
        scan = db.get(Scan, scan_id)
        if scan is not None:
            scan.status = "failed"
            scan.error = message
            scan.finished_at = datetime.now(UTC)
            refund_manual_scan(db, scan)
            domain = db.get(Domain, scan.domain_id)
            if domain is not None and scan.trigger == "scheduled" and domain.monitoring_enabled:
                domain.next_scan_at = datetime.now(UTC) + timedelta(hours=1)
