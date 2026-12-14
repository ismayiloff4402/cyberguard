"""Request dependencies: authentication, tenant context, admin guard, rate limits."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthError, decode_token
from app.core.config import get_settings
from app.core.net import client_ip
from app.core.ratelimit import RateLimitExceeded, get_limiter
from app.db.session import get_db
from app.models import Membership, Organization, Plan, User
from app.services.audit import audit
from app.services.plans import effective_plan
from app.services.usage import record_usage

bearer = HTTPBearer(auto_error=False)


@dataclass
class Context:
    user: User
    org: Organization
    membership: Membership
    plan: Plan
    db: Session

    @property
    def is_owner(self) -> bool:
        return self.membership.role in ("owner", "admin")


def _signup_metadata(raw: dict) -> dict:
    """Profile fields the user typed at sign-up (Supabase user_metadata). Treated as untrusted input."""
    meta = raw.get("user_metadata") if isinstance(raw.get("user_metadata"), dict) else {}

    def clean(value, limit: int) -> str:
        text = value if isinstance(value, str) else ""
        return " ".join(text.split())[:limit]

    lang = meta.get("language")
    return {
        "full_name": clean(meta.get("full_name"), 120),
        "company_name": clean(meta.get("company_name"), 120),
        "language": lang if lang in ("en", "az") else "en",
    }


def _bootstrap_user(db: Session, user_id, email: str, request: Request, raw_claims: dict | None = None) -> User:
    settings = get_settings()
    user = db.get(User, user_id)
    if user is None:
        meta = _signup_metadata(raw_claims or {})
        user = User(id=user_id, email=email, is_platform_admin=email in settings.admin_email_list,
                    full_name=meta["full_name"], language=meta["language"])
        default_org = email.split("@", 1)[1] if "@" in email else "My organization"
        org = Organization(name=meta["company_name"] or default_org, plan_code="free")
        try:
            db.add_all([user, org])
            db.flush()
            db.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
            record_usage(db, "user.signup", org_id=org.id, user_id=user.id)
            audit(db, "user.created", request=request, org_id=org.id, user_id=user.id, actor_email=email)
            db.commit()
        except IntegrityError:
            # Several first requests arrive at once (the dashboard loads in parallel): one wins, the rest reuse its account.
            db.rollback()
            user = db.get(User, user_id)
            if user is None:
                raise
    else:
        changed = False
        if user.email != email:  # e-mail changed in Supabase
            user.email = email
            changed = True
        if email in settings.admin_email_list and not user.is_platform_admin:
            user.is_platform_admin = True
            changed = True
        now = datetime.now(UTC)
        if user.last_seen_at is None or now - user.last_seen_at > timedelta(minutes=10):
            user.last_seen_at = now
            changed = True
        if changed:
            db.commit()
    return user


def get_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Context:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = decode_token(credentials.credentials)
    except AuthError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"}) from None
    settings = get_settings()
    try:
        get_limiter().hit(f"api:{claims.user_id}", settings.rate_limit_api_per_minute, 60)
    except RateLimitExceeded as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests", headers={"Retry-After": str(exc.retry_after)}) from None
    user = _bootstrap_user(db, claims.user_id, claims.email, request, claims.raw)
    if user.is_disabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")
    membership = db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at).limit(1))
    if membership is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No organization")
    org = db.get(Organization, membership.org_id)
    request.state.user_id = str(user.id)
    return Context(user=user, org=org, membership=membership, plan=effective_plan(db, org), db=db)


def require_owner(ctx: Context = Depends(get_context)) -> Context:
    if not ctx.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only organization owners can do this")
    return ctx


def require_admin(request: Request, ctx: Context = Depends(get_context)) -> Context:
    if not ctx.user.is_platform_admin:
        audit(ctx.db, "admin.access_denied", request=request, org_id=ctx.org.id, user_id=ctx.user.id,
              actor_email=ctx.user.email, details={"path": request.url.path}, commit=True)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return ctx


def _hit(key: str, limit: int, window: int) -> None:
    try:
        get_limiter().hit(key, limit, window)
    except RateLimitExceeded as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please try again later.",
                            headers={"Retry-After": str(exc.retry_after)}) from None


def ip_rate_limit(scope: str, limit_attr: str, window: int):
    """Per client IP limit for unauthenticated endpoints."""

    def dependency(request: Request) -> None:
        _hit(f"{scope}:{client_ip(request)}", getattr(get_settings(), limit_attr), window)

    return dependency


def user_rate_limit(scope: str, limit_attr: str, window: int):
    """Per user limit; returns the authenticated context."""

    def dependency(ctx: Context = Depends(get_context)) -> Context:
        _hit(f"{scope}:{ctx.user.id}", getattr(get_settings(), limit_attr), window)
        return ctx

    return dependency
