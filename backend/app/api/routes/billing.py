"""Subscription status, plan change requests and provider webhooks."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import Context, get_context, require_owner
from app.api.serializers import iso, plan_out
from app.db.session import get_db
from app.models import BillingRequest, Plan
from app.schemas import CheckoutRequest
from app.services.audit import audit
from app.services.billing.registry import get_provider
from app.services.plans import domain_count, usage_summary
from app.services.usage import record_usage

router = APIRouter(prefix="/billing")


def request_out(r: BillingRequest) -> dict:
    return {"id": str(r.id), "plan_code": r.plan_code, "billing_cycle": r.billing_cycle, "amount": str(r.amount),
            "currency": r.currency, "provider": r.provider, "status": r.status, "invoice_number": r.invoice_number,
            "company_name": r.company_name, "tax_id": r.tax_id, "created_at": iso(r.created_at), "decided_at": iso(r.decided_at)}


@router.get("")
def billing_overview(ctx: Context = Depends(get_context)) -> dict:
    plans = ctx.db.scalars(select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.sort_order)).all()
    reqs = ctx.db.scalars(select(BillingRequest).where(BillingRequest.org_id == ctx.org.id)
                          .order_by(BillingRequest.created_at.desc()).limit(20)).all()
    provider = get_provider()
    return {
        "current_plan": plan_out(ctx.plan),
        "subscribed_plan_code": ctx.org.plan_code,
        "subscription_status": ctx.org.subscription_status,
        "billing_cycle": ctx.org.billing_cycle,
        "current_period_end": iso(ctx.org.current_period_end),
        "usage": usage_summary(ctx.db, ctx.org),
        "plans": [plan_out(p) for p in plans],
        "requests": [request_out(r) for r in reqs],
        "provider": provider.describe(),
    }


@router.post("/checkout")
def checkout(body: CheckoutRequest, request: Request, ctx: Context = Depends(require_owner)) -> dict:
    plan = ctx.db.get(Plan, body.plan_code)
    if plan is None or not plan.is_active or plan.code == "free":
        raise HTTPException(422, "Choose a paid plan.")
    if domain_count(ctx.db, ctx.org.id) > plan.max_domains:
        raise HTTPException(409, f"Remove domains first: the {plan.name} plan allows {plan.max_domains}.")
    provider = get_provider()
    result = provider.start_checkout(ctx.db, ctx.org, ctx.user, plan, body.cycle, body.company_name, body.tax_id)
    audit(ctx.db, "billing.checkout_started", request=request, org_id=ctx.org.id, user_id=ctx.user.id,
          actor_email=ctx.user.email, details={"plan": plan.code, "cycle": body.cycle, "provider": provider.code})
    record_usage(ctx.db, "billing.checkout_started", org_id=ctx.org.id, user_id=ctx.user.id, details={"plan": plan.code})
    ctx.db.commit()
    return {"kind": result.kind, "billing_request_id": result.billing_request_id,
            "redirect_url": result.redirect_url, "message": result.message}


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: uuid.UUID, request: Request, ctx: Context = Depends(require_owner)) -> dict:
    req = ctx.db.get(BillingRequest, request_id)
    if req is None or req.org_id != ctx.org.id:
        raise HTTPException(404, "Request not found")
    if req.status != "pending":
        raise HTTPException(409, "Only pending requests can be cancelled.")
    req.status = "canceled"
    audit(ctx.db, "billing.request_canceled", request=request, org_id=ctx.org.id, user_id=ctx.user.id,
          actor_email=ctx.user.email, target_type="billing_request", target_id=req.id)
    ctx.db.commit()
    return request_out(req)


@router.post("/webhooks/{provider_code}")
async def webhook(provider_code: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """Entry point for payment provider webhooks. Each provider verifies its own signature."""
    try:
        provider = get_provider(provider_code)
    except RuntimeError:
        raise HTTPException(404, "Not found") from None
    payload = await request.body()
    try:
        await run_in_threadpool(provider.handle_webhook, db, request, payload)
    except NotImplementedError:
        raise HTTPException(404, "Not found") from None
    await run_in_threadpool(db.commit)
    return {"received": True}
