from __future__ import annotations

from fastapi import Request

from app.core.config import get_settings


def client_ip(request: Request) -> str:
    """Client IP, honouring X-Forwarded-For only for the configured number of trusted proxies."""
    settings = get_settings()
    if settings.trusted_proxy_count > 0:
        xff = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if len(parts) >= settings.trusted_proxy_count:
            return parts[-settings.trusted_proxy_count][:64]
    return (request.client.host if request.client else "unknown")[:64]
