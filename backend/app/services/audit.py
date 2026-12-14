"""Security-relevant activity log (who did what, from where)."""
from __future__ import annotations

import logging

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.logging import log_event
from app.core.net import client_ip
from app.models import AuditLog

logger = logging.getLogger("audit")


def audit(
    db: Session,
    action: str,
    *,
    request: Request | None = None,
    org_id=None,
    user_id=None,
    actor_email: str | None = None,
    target_type: str | None = None,
    target_id=None,
    details: dict | None = None,
    commit: bool = False,
) -> None:
    entry = AuditLog(
        org_id=org_id,
        user_id=user_id,
        actor_email=actor_email,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        ip=client_ip(request) if request is not None else None,
        user_agent=(request.headers.get("user-agent", "")[:300] if request is not None else None),
        details=details or {},
    )
    db.add(entry)
    log_event(logger, action, org_id=str(org_id) if org_id else None, user_id=str(user_id) if user_id else None,
              target=f"{target_type}:{target_id}" if target_type else None)
    if commit:
        db.commit()
