"""Manual invoicing provider: the customer requests a plan, an administrator issues an invoice
(bank transfer — common for B2B in Azerbaijan) and approves the request once paid."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.i18n import email_strings
from app.models import BillingRequest, Organization, Plan, User
from app.services.billing.base import BillingProvider, CheckoutResult, price_for
from app.services.mailer import render_html, send_email


class ManualInvoiceProvider(BillingProvider):
    code = "manual"
    display_name = "Invoice / bank transfer"

    def start_checkout(self, db: Session, org: Organization, user: User, plan: Plan, cycle: str,
                       company_name: str, tax_id: str) -> CheckoutResult:
        existing = db.scalar(select(BillingRequest).where(BillingRequest.org_id == org.id, BillingRequest.status == "pending"))
        if existing is not None:
            existing.status = "canceled"
            existing.admin_note = (existing.admin_note + "\nSuperseded by a newer request.").strip()
        amount = price_for(plan, cycle)
        req = BillingRequest(
            org_id=org.id, requested_by=user.id, plan_code=plan.code, billing_cycle=cycle,
            amount=amount, currency=plan.currency, provider=self.code, status="pending",
            company_name=company_name[:200], tax_id=tax_id[:32],
        )
        db.add(req)
        db.flush()
        settings = get_settings()
        s = email_strings(user.language)
        body = s["billing_body"].format(plan=plan.name, cycle=cycle, amount=amount, currency=plan.currency,
                                        instructions=settings.billing_manual_instructions)
        subject = s["billing_subject"].format(plan=plan.name)
        send_email(db, to=user.email, subject=subject, text=body, html_body=render_html(subject, [body]),
                   template="billing.request", org_id=org.id)
        if settings.support_email:
            send_email(db, to=settings.support_email, subject=f"[CyberGuard billing] {org.name} requests {plan.name} ({cycle})",
                       text=f"Organization: {org.name} ({org.id})\nUser: {user.email}\nPlan: {plan.name} {cycle}\n"
                            f"Amount: {amount} {plan.currency}\nCompany: {company_name}\nTax ID (VÖEN): {tax_id}",
                       template="billing.request.internal", org_id=org.id)
        return CheckoutResult(kind="invoice_request", billing_request_id=str(req.id),
                              message=settings.billing_manual_instructions)
