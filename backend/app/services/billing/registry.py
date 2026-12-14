from __future__ import annotations

from app.core.config import get_settings
from app.services.billing.base import BillingProvider
from app.services.billing.manual import ManualInvoiceProvider

_PROVIDERS: dict[str, type[BillingProvider]] = {
    ManualInvoiceProvider.code: ManualInvoiceProvider,
    # "stripe": StripeProvider,   # implement BillingProvider, then register here
}


def get_provider(code: str | None = None) -> BillingProvider:
    code = code or get_settings().billing_provider
    cls = _PROVIDERS.get(code)
    if cls is None:
        raise RuntimeError(f"Billing provider '{code}' is not configured")
    return cls()


def available_providers() -> list[str]:
    return list(_PROVIDERS)
