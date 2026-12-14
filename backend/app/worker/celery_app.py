from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
if settings.production_problems():
    raise RuntimeError("Unsafe production configuration: " + "; ".join(settings.production_problems()))

celery_app = Celery("cyberguard", broker=settings.broker_url, backend=None, include=["app.worker.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=int(settings.scan_total_timeout_seconds) + 120,
    task_soft_time_limit=int(settings.scan_total_timeout_seconds) + 60,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "enqueue-due-monitoring-scans": {"task": "cyberguard.enqueue_due_scans", "schedule": 60.0},
        "retention-cleanup": {"task": "cyberguard.retention_cleanup", "schedule": 6 * 3600.0},
        "expire-lapsed-subscriptions": {"task": "cyberguard.expire_subscriptions", "schedule": 3600.0},
    },
)
