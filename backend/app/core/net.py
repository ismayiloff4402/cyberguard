from __future__ import annotations

import ipaddress

from fastapi import Request

from app.core.config import get_settings


def _valid_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request: Request) -> str:
    """Client IP for rate limits and audit logs.

    Order: the configured edge header (CLIENT_IP_HEADER, only if it holds a valid IP), then
    X-Forwarded-For for exactly TRUSTED_PROXY_COUNT hops, then the TCP peer.
    """
    settings = get_settings()
    if settings.client_ip_header:
        ip = _valid_ip(request.headers.get(settings.client_ip_header, ""))
        if ip:
            return ip
    if settings.trusted_proxy_count > 0:
        xff = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if len(parts) >= settings.trusted_proxy_count:
            return parts[-settings.trusted_proxy_count][:64]
    return (request.client.host if request.client else "unknown")[:64]
