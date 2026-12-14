"""Billing provider interface.

CyberGuard does not depend on any payment processor. A provider turns an upgrade request into
whatever the processor needs (hosted checkout URL, invoice…) and turns the processor's webhooks
into subscription changes. Implement this interface to add Stripe or a local gateway
(e.g. Payriff, Epoint, PASHA Bank e-commerce) and register it in ``registry.py``.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import BillingRequest, Organization, Plan, User


@dataclass
class CheckoutResult:
    kind: str  # "invoice_request" | "redirect"
    billing_request_id: str | None = None
    redirect_url: str | None = None
    message: str = ""
    extra: dict = field(default_factory=dict)


class BillingProvider(ABC):
    code: str = "base"
    display_name: str = "Base"

    @abstractmethod
    def start_checkout(self, db: Session, org: Organization, user: User, plan: Plan, cycle: str,
                       company_name: str, tax_id: str) -> CheckoutResult: ...

    def handle_webhook(self, db: Session, request: Request, payload: bytes) -> None:
        raise NotImplementedError("This provider does not accept webhooks")

    def cancel(self, db: Session, org: Organization) -> None:  # noqa: B027 - optional hook
        """Cancel at period end. Manual provider: the plan simply lapses at current_period_end."""

    def describe(self) -> dict:
        return {"code": self.code, "name": self.display_name, "self_service_checkout": False}


def price_for(plan: Plan, cycle: str):
    return plan.price_yearly if cycle == "yearly" else plan.price_monthly


def approve_request(db: Session, req: BillingRequest, org: Organization, admin_id) -> None:
    """Activate the requested plan for one billing period (used by manual approval and webhooks)."""
    from datetime import datetime, timedelta

    now = datetime.now(UTC)
    start = org.current_period_end if (org.current_period_end and org.current_period_end > now
                                       and org.plan_code == req.plan_code) else now
    org.plan_code = req.plan_code
    org.subscription_status = "active"
    org.billing_cycle = req.billing_cycle
    org.billing_provider = req.provider
    org.current_period_end = start + (timedelta(days=365) if req.billing_cycle == "yearly" else timedelta(days=31))
    req.status = "approved"
    req.decided_at = now
    req.decided_by = admin_id
