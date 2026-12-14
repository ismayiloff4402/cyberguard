from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UsageEvent


def record_usage(db: Session, kind: str, *, org_id=None, user_id=None, details: dict | None = None) -> None:
    """Usage metering (plan limits) and product analytics share one append-only table."""
    db.add(UsageEvent(org_id=org_id, user_id=user_id, kind=kind, details=details or {}))
