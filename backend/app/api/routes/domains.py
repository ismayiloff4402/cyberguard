"""Domain management, ownership verification, scan requests and score history."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import Context, get_context, user_rate_limit
from app.api.routes import public as public_routes
from app.api.serializers import domain_out, scan_brief
from app.core.config import get_settings
from app.core.ratelimit import get_limiter
from app.models import Domain, Scan
from app.scanner.netguard import TargetValidationError, normalize_hostname, registrable_domain
from app.schemas import DomainCreate, DomainUpdate, VerifyRequest
from app.services import verification
from app.services.audit import audit
from app.services.plans import (
    LimitError,
    ensure_can_add_domain,
    ensure_can_scan_manually,
    validate_monitoring_interval,
)
from app.services.scans import create_scan, dispatch_scan, has_active_scan
from app.services.usage import record_usage

router = APIRouter(prefix="/domains")



def get_owned_domain(ctx: Context, domain_id: uuid.UUID) -> Domain:
    domain = ctx.db.get(Domain, domain_id)
    if domain is None or domain.org_id != ctx.org.id:
        raise HTTPException(404, "Domain not found")
    return domain


def latest_scan(ctx: Context, domain_id) -> Scan | None:
    return ctx.db.scalar(select(Scan).where(Scan.domain_id == domain_id, Scan.org_id == ctx.org.id)
                         .order_by(Scan.created_at.desc()).limit(1))


@router.get("")
def list_domains(ctx: Context = Depends(get_context)) -> list[dict]:
    domains = ctx.db.scalars(select(Domain).where(Domain.org_id == ctx.org.id).order_by(Domain.created_at)).all()
    return [domain_out(d, latest_scan(ctx, d.id)) for d in domains]


@router.post("", status_code=201)
def add_domain(body: DomainCreate, request: Request, ctx: Context = Depends(get_context)) -> dict:
    try:
        hostname = normalize_hostname(body.hostname)
    except TargetValidationError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        ensure_can_add_domain(ctx.db, ctx.org)
    except LimitError as exc:
        raise HTTPException(402, str(exc)) from None
    if public_routes.domain_exists(registrable_domain(hostname)) is False:
        raise HTTPException(422, "This domain does not exist in public DNS. Check the spelling.")
    if ctx.db.scalar(select(Domain.id).where(Domain.org_id == ctx.org.id, Domain.hostname == hostname)):
        raise HTTPException(409, "This domain is already in your account.")
    now = datetime.now(UTC)
    domain = Domain(
        org_id=ctx.org.id, hostname=hostname, label=body.label, verification_token=verification.new_token(),
        authorization_attested_by=ctx.user.id, authorization_attested_at=now,
        monitoring_interval_hours=168,
    )
    ctx.db.add(domain)
    try:
        ctx.db.flush()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "This domain is already in your account.") from None
    audit(ctx.db, "domain.added", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="domain", target_id=domain.id, details={"hostname": hostname, "authorization_attested": True})
    record_usage(ctx.db, "domain.added", org_id=ctx.org.id, user_id=ctx.user.id)
    ctx.db.commit()
    return domain_out(domain, include_verification=True)


@router.get("/{domain_id}")
def get_domain(domain_id: uuid.UUID, ctx: Context = Depends(get_context)) -> dict:
    domain = get_owned_domain(ctx, domain_id)
    return domain_out(domain, latest_scan(ctx, domain.id), include_verification=True)


@router.patch("/{domain_id}")
def update_domain(domain_id: uuid.UUID, body: DomainUpdate, request: Request, ctx: Context = Depends(get_context)) -> dict:
    domain = get_owned_domain(ctx, domain_id)
    changes = body.model_dump(exclude_none=True)
    if "monitoring_interval_hours" in changes or changes.get("monitoring_enabled"):
        interval = changes.get("monitoring_interval_hours", domain.monitoring_interval_hours)
        try:
            validate_monitoring_interval(ctx.plan, interval)
        except LimitError as exc:
            raise HTTPException(402 if exc.code == "plan_limit" else 422, str(exc)) from None
    if changes.get("monitoring_enabled") and domain.verified_at is None:
        raise HTTPException(409, "Verify domain ownership before enabling scheduled monitoring.")
    for k, v in changes.items():
        setattr(domain, k, v)
    if "monitoring_enabled" in changes or "monitoring_interval_hours" in changes:
        if domain.monitoring_enabled:
            base = domain.last_scan_at or datetime.now(UTC)
            domain.next_scan_at = max(base + timedelta(hours=domain.monitoring_interval_hours),
                                      datetime.now(UTC) + timedelta(minutes=1))
        else:
            domain.next_scan_at = None
    audit(ctx.db, "domain.updated", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="domain", target_id=domain.id, details={"fields": list(changes)})
    ctx.db.commit()
    return domain_out(domain, latest_scan(ctx, domain.id), include_verification=True)


@router.delete("/{domain_id}", status_code=204)
def delete_domain(domain_id: uuid.UUID, request: Request, ctx: Context = Depends(get_context)) -> None:
    domain = get_owned_domain(ctx, domain_id)
    audit(ctx.db, "domain.deleted", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="domain", target_id=domain.id, details={"hostname": domain.hostname})
    ctx.db.delete(domain)
    ctx.db.commit()


@router.post("/{domain_id}/verify")
def verify_domain(domain_id: uuid.UUID, body: VerifyRequest, request: Request,
                  ctx: Context = Depends(user_rate_limit("verify", "rate_limit_verify_per_hour", 3600))) -> dict:
    domain = get_owned_domain(ctx, domain_id)
    if domain.verified_at:
        return {"verified": True, "method": domain.verification_method, "detail": "Already verified",
                "domain": domain_out(domain, latest_scan(ctx, domain.id), include_verification=True)}
    if body.method == "dns":
        result = verification.verify_dns(domain.hostname, domain.verification_token)
    else:
        result = verification.verify_http(domain.hostname, domain.verification_token)
    domain.last_verification_attempt_at = datetime.now(UTC)
    if result.verified:
        domain.verified_at = datetime.now(UTC)
        domain.verification_method = result.method
    audit(ctx.db, "domain.verification_succeeded" if result.verified else "domain.verification_failed", request=request,
          org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email, target_type="domain", target_id=domain.id,
          details={"method": body.method})
    ctx.db.commit()
    return {"verified": result.verified, "method": result.method, "detail": result.detail,
            "domain": domain_out(domain, latest_scan(ctx, domain.id), include_verification=True)}


@router.post("/{domain_id}/scans", status_code=202)
def request_scan(domain_id: uuid.UUID, request: Request,
                 ctx: Context = Depends(user_rate_limit("scan", "rate_limit_scans_per_hour", 3600))) -> dict:
    domain = get_owned_domain(ctx, domain_id)
    if domain.authorization_attested_at is None:
        raise HTTPException(409, "Confirm that you are authorized to assess this domain first.")
    if has_active_scan(ctx.db, domain.id):
        raise HTTPException(409, "An assessment of this domain is already running.")
    try:
        ensure_can_scan_manually(ctx.db, ctx.org)
    except LimitError as exc:
        raise HTTPException(402, str(exc)) from None
    # Global per-target cooldown across all tenants: CyberGuard must never be usable to flood a site.
    settings = get_settings()
    if not get_limiter().acquire_lock(f"target:{domain.hostname}", settings.scan_domain_cooldown_seconds):
        raise HTTPException(429, "This domain was assessed moments ago. Please wait a minute and try again.",
                            headers={"Retry-After": str(settings.scan_domain_cooldown_seconds)})
    scan = create_scan(ctx.db, domain, trigger="manual", user_id=ctx.user.id)
    record_usage(ctx.db, "scan.manual", org_id=ctx.org.id, user_id=ctx.user.id, details={"domain_id": str(domain.id)})
    audit(ctx.db, "scan.requested", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="scan", target_id=scan.id, details={"hostname": domain.hostname, "profile": scan.profile})
    ctx.db.commit()
    dispatch_scan(scan.id)
    return scan_brief(scan)


@router.get("/{domain_id}/scans")
def domain_scans(domain_id: uuid.UUID, ctx: Context = Depends(get_context),
                 limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)) -> list[dict]:
    domain = get_owned_domain(ctx, domain_id)
    scans = ctx.db.scalars(select(Scan).where(Scan.domain_id == domain.id, Scan.org_id == ctx.org.id)
                           .order_by(Scan.created_at.desc()).offset(offset).limit(limit)).all()
    return [scan_brief(s) for s in scans]


@router.get("/{domain_id}/history")
def domain_history(domain_id: uuid.UUID, ctx: Context = Depends(get_context), days: int = Query(180, ge=1, le=3650)) -> dict:
    domain = get_owned_domain(ctx, domain_id)
    since = datetime.now(UTC) - timedelta(days=days)
    scans = ctx.db.scalars(select(Scan).where(Scan.domain_id == domain.id, Scan.status == "completed",
                                              Scan.created_at >= since).order_by(Scan.created_at)).all()
    return {
        "domain_id": str(domain.id),
        "points": [{
            "scan_id": str(s.id), "date": s.finished_at.isoformat() if s.finished_at else s.created_at.isoformat(),
            "score": s.score, "categories": {k: v.get("score") for k, v in (s.score_breakdown or {}).get("categories", {}).items()},
            "severity_counts": s.severity_counts,
        } for s in scans],
    }
