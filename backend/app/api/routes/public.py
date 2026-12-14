"""Unauthenticated endpoints: health, plans, free e-mail spoofing check, contact form."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import ip_rate_limit
from app.api.serializers import plan_out
from app.core.config import get_settings
from app.db.session import get_db
from app.i18n import check_name, finding_text, labels, normalize_lang
from app.models import Plan, SupportTicket
from app.scanner.email_checks import run_email_checks
from app.scanner.http_client import SafeHttpClient
from app.scanner.netguard import PublicResolver, TargetValidationError, normalize_hostname, registrable_domain
from app.schemas import PublicEmailCheck, SupportRequest
from app.scoring.engine import materialize
from app.services.audit import audit
from app.services.mailer import send_email
from app.services.usage import record_usage

router = APIRouter()


def domain_exists(name: str) -> bool | None:
    """NXDOMAIN check used to reject typos before storing or checking a domain."""
    return PublicResolver().domain_exists(name)


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


@router.get("/public/plans")
def public_plans(db: Session = Depends(get_db)) -> list[dict]:
    plans = db.scalars(select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.sort_order)).all()
    return [plan_out(p) for p in plans]


@router.post("/public/email-check", dependencies=[Depends(ip_rate_limit("public-email", "rate_limit_public_check_per_hour", 3600))])
def public_email_check(body: PublicEmailCheck, db: Session = Depends(get_db), lang: str = Query("en", max_length=2)) -> dict:
    """Free e-mail spoofing check from public DNS only. Nothing about the domain is stored."""
    lang = normalize_lang(lang)
    try:
        hostname = normalize_hostname(body.domain)
    except TargetValidationError as exc:
        raise HTTPException(422, str(exc)) from None
    if domain_exists(registrable_domain(hostname)) is False:
        raise HTTPException(422, "This domain does not exist in public DNS.")
    out = run_email_checks(hostname, PublicResolver(), [], SafeHttpClient())
    findings = materialize(out.results)
    lab = labels(lang)
    record_usage(db, "public.email_check")
    db.commit()
    return {
        "domain": hostname,
        "spoofing_protection": out.summary.get("spoofing_protection"),
        "spoofing_label": lab["spoofing"].get(out.summary.get("spoofing_protection"), ""),
        "spf": (out.summary.get("spf") or {}).get("record"),
        "dmarc": (out.summary.get("dmarc") or {}).get("record"),
        "findings": [
            {"key": f.key, "check_name": check_name(f.check, lang), "status": f.status, "severity": f.severity,
             "severity_label": lab["severity"][f.severity], **finding_text(f.key, f.params, lang)}
            for f in findings if f.check in ("email.spf", "email.dmarc", "email.dkim")
        ],
    }


def create_ticket(db: Session, request: Request, body: SupportRequest, *, org_id=None, user_id=None, priority="normal") -> SupportTicket:
    ticket = SupportTicket(org_id=org_id, user_id=user_id, name=body.name, email=str(body.email), company=body.company,
                           subject=body.subject, message=body.message, priority=priority)
    db.add(ticket)
    db.flush()
    settings = get_settings()
    if settings.support_email:
        send_email(db, to=settings.support_email, subject=f"[CyberGuard support/{priority}] {body.subject}",
                   text=f"From: {body.name} <{body.email}>\nCompany: {body.company}\nTicket: {ticket.id}\n\n{body.message}",
                   template="support.internal", org_id=org_id)
    audit(db, "support.ticket_created", request=request, org_id=org_id, user_id=user_id, target_type="ticket", target_id=ticket.id)
    return ticket


@router.post("/public/support", status_code=201,
             dependencies=[Depends(ip_rate_limit("support", "rate_limit_support_per_hour", 3600))])
def public_support(body: SupportRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    if body.website:  # honeypot field filled in by bots
        return {"status": "received"}
    create_ticket(db, request, body)
    record_usage(db, "support.contact")
    db.commit()
    return {"status": "received"}
