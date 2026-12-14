"""Current user, organization settings, alerts, account deletion."""
from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import delete, func, select

from app.api.deps import Context, get_context, require_owner, user_rate_limit
from app.api.routes.public import create_ticket
from app.api.serializers import iso, plan_out
from app.core.config import get_settings
from app.models import Membership, Notification, Organization, User
from app.schemas import MeUpdate, OrgUpdate, SupportRequest
from app.services.audit import audit
from app.services.plans import usage_summary

router = APIRouter()


def me_payload(ctx: Context) -> dict:
    org = ctx.org
    return {
        "user": {
            "id": str(ctx.user.id), "email": ctx.user.email, "full_name": ctx.user.full_name,
            "language": ctx.user.language, "email_notifications": ctx.user.email_notifications,
            "is_platform_admin": ctx.user.is_platform_admin, "created_at": iso(ctx.user.created_at),
        },
        "organization": {
            "id": str(org.id), "name": org.name, "role": ctx.membership.role,
            "plan_code": org.plan_code, "subscription_status": org.subscription_status,
            "billing_cycle": org.billing_cycle, "current_period_end": iso(org.current_period_end),
            "notify_new_critical": org.notify_new_critical, "notify_score_drop": org.notify_score_drop,
            "notify_cert_expiry": org.notify_cert_expiry, "notify_scan_completed": org.notify_scan_completed,
            "score_drop_threshold": org.score_drop_threshold,
        },
        "plan": plan_out(ctx.plan),
        "usage": usage_summary(ctx.db, org),
        "smtp_configured": get_settings().smtp_configured,
    }


@router.get("/me")
def get_me(ctx: Context = Depends(get_context)) -> dict:
    return me_payload(ctx)


@router.patch("/me")
def update_me(body: MeUpdate, request: Request, ctx: Context = Depends(get_context)) -> dict:
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(ctx.user, k, v)
    audit(ctx.db, "user.updated", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          details={"fields": list(changes)})
    ctx.db.commit()
    return me_payload(ctx)


@router.patch("/org")
def update_org(body: OrgUpdate, request: Request, ctx: Context = Depends(require_owner)) -> dict:
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(ctx.org, k, v)
    audit(ctx.db, "org.updated", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          details={"fields": list(changes)})
    ctx.db.commit()
    return me_payload(ctx)


@router.get("/notifications")
def list_notifications(ctx: Context = Depends(get_context), limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    rows = ctx.db.scalars(select(Notification).where(Notification.org_id == ctx.org.id)
                          .order_by(Notification.created_at.desc()).limit(limit)).all()
    return [{"id": str(n.id), "kind": n.kind, "title": n.title, "domain_id": str(n.domain_id) if n.domain_id else None,
             "scan_id": str(n.scan_id) if n.scan_id else None, "email_status": n.email_status,
             "details": n.details, "created_at": iso(n.created_at)} for n in rows]


@router.post("/support", status_code=201)
def support(body: SupportRequest, request: Request,
            ctx: Context = Depends(user_rate_limit("support-auth", "rate_limit_support_per_hour", 3600))) -> dict:
    ticket = create_ticket(ctx.db, request, body, org_id=ctx.org.id, user_id=ctx.user.id,
                           priority="high" if ctx.plan.priority_support else "normal")
    ctx.db.commit()
    return {"status": "received", "ticket_id": str(ticket.id), "priority": ticket.priority}


@router.delete("/me", status_code=204)
def delete_account(request: Request, ctx: Context = Depends(get_context)) -> None:
    """Delete the user's data. If they are the only owner, the whole organization is deleted."""
    db = ctx.db
    settings = get_settings()
    owners = db.scalar(select(func.count()).select_from(Membership).where(
        Membership.org_id == ctx.org.id, Membership.role == "owner")) or 0
    members = db.scalar(select(func.count()).select_from(Membership).where(Membership.org_id == ctx.org.id)) or 0
    audit(db, "user.deleted", request=request, org_id=None, user_id=None, actor_email=ctx.user.email,
          details={"org_deleted": members == 1 or (owners == 1 and ctx.membership.role == "owner")})
    if members == 1:
        db.execute(delete(Organization).where(Organization.id == ctx.org.id))
    db.execute(delete(User).where(User.id == ctx.user.id))
    db.commit()
    if settings.supabase_service_role_key and settings.supabase_url:
        try:
            httpx.delete(f"{settings.supabase_url}/auth/v1/admin/users/{ctx.user.id}",
                         headers={"apikey": settings.supabase_service_role_key,
                                  "Authorization": f"Bearer {settings.supabase_service_role_key}"}, timeout=10)
        except httpx.HTTPError:
            pass
