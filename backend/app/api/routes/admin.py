"""Platform administration: analytics, customers, plans, billing approvals, support, audit log."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import Date, cast, func, select

from app.api.deps import Context, require_admin
from app.api.routes.billing import request_out
from app.api.serializers import iso, plan_out
from app.i18n import email_strings
from app.models import (
    AuditLog,
    BillingRequest,
    Domain,
    EmailLog,
    Membership,
    Organization,
    Plan,
    Scan,
    SupportTicket,
    UsageEvent,
    User,
)
from app.schemas import AdminOrgUpdate, AdminPlanUpdate, AdminUserUpdate, BillingDecision, TicketUpdate
from app.services.audit import audit
from app.services.billing.base import approve_request
from app.services.mailer import render_html, send_email

router = APIRouter(prefix="/admin")


def _daily(ctx: Context, column, model, since, *filters) -> list[dict]:
    day = cast(column, Date)
    rows = ctx.db.execute(select(day, func.count()).select_from(model).where(column >= since, *filters)
                          .group_by(day).order_by(day)).all()
    return [{"date": r[0].isoformat() if hasattr(r[0], "isoformat") else str(r[0]), "count": r[1]} for r in rows]


@router.get("/stats")
def stats(ctx: Context = Depends(require_admin), days: int = Query(30, ge=1, le=365)) -> dict:
    db = ctx.db
    since = datetime.now(UTC) - timedelta(days=days)
    plan_rows = db.execute(select(Organization.plan_code, func.count()).group_by(Organization.plan_code)).all()
    plans = {p.code: p for p in db.scalars(select(Plan)).all()}
    paid_active = db.execute(
        select(Organization.plan_code, Organization.billing_cycle, func.count())
        .where(Organization.plan_code != "free", Organization.subscription_status == "active")
        .group_by(Organization.plan_code, Organization.billing_cycle)
    ).all()
    mrr = 0.0
    for code, cycle, count in paid_active:
        p = plans.get(code)
        if p:
            mrr += float(p.price_yearly) / 12 * count if cycle == "yearly" else float(p.price_monthly) * count
    active_orgs = db.scalar(select(func.count(func.distinct(UsageEvent.org_id))).where(UsageEvent.created_at >= since)) or 0
    event_rows = db.execute(select(UsageEvent.kind, func.count()).where(UsageEvent.created_at >= since)
                            .group_by(UsageEvent.kind)).all()
    return {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "organizations": db.scalar(select(func.count()).select_from(Organization)) or 0,
        "domains": db.scalar(select(func.count()).select_from(Domain)) or 0,
        "verified_domains": db.scalar(select(func.count()).select_from(Domain).where(Domain.verified_at.is_not(None))) or 0,
        "monitored_domains": db.scalar(select(func.count()).select_from(Domain).where(Domain.monitoring_enabled.is_(True))) or 0,
        "scans_period": db.scalar(select(func.count()).select_from(Scan).where(Scan.created_at >= since)) or 0,
        "failed_scans_period": db.scalar(select(func.count()).select_from(Scan).where(Scan.created_at >= since, Scan.status == "failed")) or 0,
        "active_organizations_period": active_orgs,
        "plan_distribution": {code: count for code, count in plan_rows},
        "estimated_mrr": round(mrr, 2),
        "currency": next((p.currency for p in plans.values()), "AZN"),
        "pending_billing_requests": db.scalar(select(func.count()).select_from(BillingRequest).where(BillingRequest.status == "pending")) or 0,
        "open_tickets": db.scalar(select(func.count()).select_from(SupportTicket).where(SupportTicket.status != "closed")) or 0,
        "events": {k: c for k, c in event_rows},
        "signups_daily": _daily(ctx, User.created_at, User, since),
        "scans_daily": _daily(ctx, Scan.created_at, Scan, since),
        "period_days": days,
    }


@router.get("/organizations")
def organizations(ctx: Context = Depends(require_admin), q: str = Query("", max_length=100),
                  limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)) -> list[dict]:
    db = ctx.db
    query = select(Organization).order_by(Organization.created_at.desc())
    if q:
        like = f"%{q.lower()}%"
        query = query.where(func.lower(Organization.name).like(like) | Organization.id.in_(
            select(Membership.org_id).join(User, User.id == Membership.user_id).where(func.lower(User.email).like(like))))
    out = []
    for org in db.scalars(query.offset(offset).limit(limit)).all():
        owner = db.scalar(select(User).join(Membership, Membership.user_id == User.id)
                          .where(Membership.org_id == org.id).order_by(Membership.created_at).limit(1))
        out.append({
            "id": str(org.id), "name": org.name, "plan_code": org.plan_code, "subscription_status": org.subscription_status,
            "billing_cycle": org.billing_cycle, "current_period_end": iso(org.current_period_end), "created_at": iso(org.created_at),
            "owner_email": owner.email if owner else None, "owner_id": str(owner.id) if owner else None,
            "owner_disabled": owner.is_disabled if owner else None,
            "domains": db.scalar(select(func.count()).select_from(Domain).where(Domain.org_id == org.id)) or 0,
            "scans": db.scalar(select(func.count()).select_from(Scan).where(Scan.org_id == org.id)) or 0,
        })
    return out


@router.patch("/organizations/{org_id}")
def update_organization(org_id: uuid.UUID, body: AdminOrgUpdate, request: Request, ctx: Context = Depends(require_admin)) -> dict:
    org = ctx.db.get(Organization, org_id)
    if org is None:
        raise HTTPException(404, "Organization not found")
    changes = body.model_dump(exclude_none=True)
    if "plan_code" in changes and ctx.db.get(Plan, changes["plan_code"]) is None:
        raise HTTPException(422, "Unknown plan")
    for k, v in changes.items():
        setattr(org, k, v)
    audit(ctx.db, "admin.org_updated", request=request, org_id=org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="organization", target_id=org.id, details={k: str(v) for k, v in changes.items()})
    ctx.db.commit()
    return {"id": str(org.id), "plan_code": org.plan_code, "subscription_status": org.subscription_status,
            "current_period_end": iso(org.current_period_end)}


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: AdminUserUpdate, request: Request, ctx: Context = Depends(require_admin)) -> dict:
    user = ctx.db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if user.id == ctx.user.id:
        raise HTTPException(409, "You cannot change your own administrator account here.")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(user, k, v)
    audit(ctx.db, "admin.user_updated", request=request, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="user", target_id=user.id, details=changes)
    ctx.db.commit()
    return {"id": str(user.id), "is_disabled": user.is_disabled, "is_platform_admin": user.is_platform_admin}


@router.get("/plans")
def plans(ctx: Context = Depends(require_admin)) -> list[dict]:
    return [{**plan_out(p), "is_active": p.is_active} for p in ctx.db.scalars(select(Plan).order_by(Plan.sort_order)).all()]


@router.patch("/plans/{code}")
def update_plan(code: str, body: AdminPlanUpdate, request: Request, ctx: Context = Depends(require_admin)) -> dict:
    plan = ctx.db.get(Plan, code)
    if plan is None:
        raise HTTPException(404, "Plan not found")
    changes = body.model_dump(exclude_none=True)
    if code == "free" and changes.get("is_active") is False:
        raise HTTPException(409, "The Free plan cannot be deactivated.")
    for k, v in changes.items():
        setattr(plan, k, v)
    audit(ctx.db, "admin.plan_updated", request=request, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="plan", target_id=code, details={k: str(v) for k, v in changes.items()})
    ctx.db.commit()
    return {**plan_out(plan), "is_active": plan.is_active}


@router.get("/billing-requests")
def billing_requests(ctx: Context = Depends(require_admin), status: str | None = Query(None, pattern="^(pending|approved|rejected|canceled)$")) -> list[dict]:
    q = select(BillingRequest, Organization.name).join(Organization, Organization.id == BillingRequest.org_id)
    if status:
        q = q.where(BillingRequest.status == status)
    rows = ctx.db.execute(q.order_by(BillingRequest.created_at.desc()).limit(200)).all()
    return [{**request_out(r), "organization": name, "org_id": str(r.org_id), "admin_note": r.admin_note} for r, name in rows]


def _decide(ctx: Context, request_id: uuid.UUID, body: BillingDecision, request: Request, approve: bool) -> dict:
    req = ctx.db.get(BillingRequest, request_id)
    if req is None:
        raise HTTPException(404, "Request not found")
    if req.status != "pending":
        raise HTTPException(409, "Request is not pending")
    org = ctx.db.get(Organization, req.org_id)
    req.admin_note = body.note
    if body.invoice_number:
        req.invoice_number = body.invoice_number
    if approve:
        approve_request(ctx.db, req, org, ctx.user.id)
        requester = ctx.db.get(User, req.requested_by) if req.requested_by else None
        plan = ctx.db.get(Plan, req.plan_code)
        if requester and plan:
            s = email_strings(requester.language)
            subject = s["billing_approved_subject"].format(plan=plan.name)
            body_text = s["billing_approved_body"].format(plan=plan.name)
            send_email(ctx.db, to=requester.email, subject=subject, text=body_text,
                       html_body=render_html(subject, [body_text]), template="billing.approved", org_id=org.id)
    else:
        req.status = "rejected"
        req.decided_at = datetime.now(UTC)
        req.decided_by = ctx.user.id
    audit(ctx.db, "admin.billing_approved" if approve else "admin.billing_rejected", request=request, org_id=org.id,
          user_id=ctx.user.id, actor_email=ctx.user.email, target_type="billing_request", target_id=req.id)
    ctx.db.commit()
    return {**request_out(req), "admin_note": req.admin_note}


@router.post("/billing-requests/{request_id}/approve")
def approve(request_id: uuid.UUID, body: BillingDecision, request: Request, ctx: Context = Depends(require_admin)) -> dict:
    return _decide(ctx, request_id, body, request, True)


@router.post("/billing-requests/{request_id}/reject")
def reject(request_id: uuid.UUID, body: BillingDecision, request: Request, ctx: Context = Depends(require_admin)) -> dict:
    return _decide(ctx, request_id, body, request, False)


@router.get("/support-tickets")
def tickets(ctx: Context = Depends(require_admin), status: str | None = Query(None, pattern="^(open|in_progress|closed)$")) -> list[dict]:
    q = select(SupportTicket)
    if status:
        q = q.where(SupportTicket.status == status)
    rows = ctx.db.scalars(q.order_by(SupportTicket.priority.asc(), SupportTicket.created_at.desc()).limit(200)).all()
    return [{"id": str(t.id), "name": t.name, "email": t.email, "company": t.company, "subject": t.subject,
             "message": t.message, "priority": t.priority, "status": t.status, "org_id": str(t.org_id) if t.org_id else None,
             "created_at": iso(t.created_at)} for t in rows]


@router.patch("/support-tickets/{ticket_id}")
def update_ticket(ticket_id: uuid.UUID, body: TicketUpdate, request: Request, ctx: Context = Depends(require_admin)) -> dict:
    t = ctx.db.get(SupportTicket, ticket_id)
    if t is None:
        raise HTTPException(404, "Ticket not found")
    t.status = body.status
    audit(ctx.db, "admin.ticket_updated", request=request, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="ticket", target_id=t.id, details={"status": body.status})
    ctx.db.commit()
    return {"id": str(t.id), "status": t.status}


@router.get("/audit-logs")
def audit_logs(ctx: Context = Depends(require_admin), action: str = Query("", max_length=64),
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)) -> list[dict]:
    q = select(AuditLog)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    rows = ctx.db.scalars(q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)).all()
    return [{"id": str(a.id), "action": a.action, "actor_email": a.actor_email, "org_id": str(a.org_id) if a.org_id else None,
             "target_type": a.target_type, "target_id": a.target_id, "ip": a.ip, "details": a.details,
             "created_at": iso(a.created_at)} for a in rows]


@router.get("/email-log")
def email_log(ctx: Context = Depends(require_admin), limit: int = Query(100, ge=1, le=500)) -> list[dict]:
    rows = ctx.db.scalars(select(EmailLog).order_by(EmailLog.created_at.desc()).limit(limit)).all()
    return [{"id": str(e.id), "recipient": e.recipient, "subject": e.subject, "template": e.template, "status": e.status,
             "error": e.error, "created_at": iso(e.created_at)} for e in rows]
