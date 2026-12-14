"""SSRF-safe HTTP client used by all web checks and HTTP-based domain verification.

Each request hop is validated by :mod:`app.scanner.netguard` and the TCP connection is
pinned to the validated IP (the Host header and TLS SNI carry the hostname). Redirects are
followed manually so every hop is re-validated. Bodies are capped and timeouts enforced.
"""
from __future__ import annotations

import ssl
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import certifi
import httpx

from app.core.config import get_settings
from app.scanner.netguard import (
    BlockedTargetError,
    PublicResolver,
    TargetValidationError,
    normalize_hostname,
)

_ALLOWED_PORTS = {"http": 80, "https": 443}


class FetchError(Exception):
    """Network-level failure (connection refused, timeout, TLS error...)."""

    def __init__(self, message: str, kind: str = "network"):
        super().__init__(message)
        self.kind = kind  # network|timeout|tls|blocked|invalid|too_many_redirects


@dataclass
class Hop:
    url: str
    status: int
    ip: str | None
    location: str | None = None


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    headers: httpx.Headers
    body: bytes
    ip: str | None
    hops: list[Hop] = field(default_factory=list)
    tls_verified: bool = True
    truncated: bool = False

    def header(self, name: str) -> str | None:
        return self.headers.get(name)

    def header_list(self, name: str) -> list[str]:
        return self.headers.get_list(name)

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


def _ssl_context(verify: bool) -> ssl.SSLContext:
    settings = get_settings()
    if not verify:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    cafile = settings.scanner_ca_bundle or certifi.where()
    return ssl.create_default_context(cafile=cafile)


class SafeHttpClient:
    def __init__(
        self,
        resolver: PublicResolver | None = None,
        transport: httpx.BaseTransport | None = None,
        proxy: str | None = None,
    ) -> None:
        settings = get_settings()
        self.settings = settings
        self.resolver = resolver or PublicResolver()
        self._transport = transport  # injected in tests
        self.proxy = proxy if proxy is not None else (settings.scanner_http_proxy or None)

    # ------------------------------------------------------------------ helpers
    def _validate_url(self, url: str) -> tuple[str, str, int, str]:
        parts = urlsplit(url)
        scheme = (parts.scheme or "").lower()
        if scheme not in _ALLOWED_PORTS:
            raise FetchError(f"Scheme not allowed: {scheme or 'none'}", "blocked")
        if parts.username or parts.password:
            raise FetchError("Credentials in URL are not allowed", "blocked")
        try:
            port = parts.port
        except ValueError as exc:
            raise FetchError("Invalid port", "invalid") from exc
        if port is not None and port != _ALLOWED_PORTS[scheme]:
            raise FetchError("Only default ports 80/443 are allowed", "blocked")
        try:
            host = normalize_hostname(parts.hostname or "")
        except TargetValidationError as exc:
            raise FetchError(f"Target not allowed: {exc}", "blocked") from exc
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        return scheme, host, _ALLOWED_PORTS[scheme], path

    def _client(self, verify: bool) -> httpx.Client:
        s = self.settings
        timeout = httpx.Timeout(
            connect=s.http_connect_timeout_seconds,
            read=s.http_read_timeout_seconds,
            write=s.http_read_timeout_seconds,
            pool=s.http_connect_timeout_seconds,
        )
        kwargs: dict = {
            "timeout": timeout,
            "follow_redirects": False,
            "trust_env": False,  # never pick up ambient proxies implicitly
            "verify": _ssl_context(verify),
            "headers": {"User-Agent": s.scanner_user_agent, "Accept": "*/*"},
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        elif self.proxy:
            kwargs["proxy"] = self.proxy
        return httpx.Client(**kwargs)

    # ------------------------------------------------------------------ public API
    def fetch(
        self,
        url: str,
        *,
        follow_redirects: bool = True,
        verify: bool = True,
        headers: dict[str, str] | None = None,
        max_bytes: int | None = None,
        read_body: bool = True,
    ) -> FetchResult:
        s = self.settings
        max_bytes = max_bytes or s.http_max_body_bytes
        deadline = time.monotonic() + s.http_total_timeout_seconds
        hops: list[Hop] = []
        current = url
        with self._client(verify) as client:
            for _ in range(s.http_max_redirects + 1):
                if time.monotonic() > deadline:
                    raise FetchError("Total request time exceeded", "timeout")
                scheme, host, port, path = self._validate_url(current)
                ip: str | None = None
                request_headers = dict(headers or {})
                extensions: dict = {}
                if self.proxy and self._transport is None:
                    # Egress proxy performs the connection; we still refuse non-public DNS.
                    try:
                        self.resolver.resolve_public(host)
                    except BlockedTargetError as exc:
                        raise FetchError(str(exc), "blocked") from exc
                    except Exception as exc:  # noqa: BLE001
                        raise FetchError("DNS resolution failed", "network") from exc
                    target = httpx.URL(f"{scheme}://{host}{path}")
                else:
                    try:
                        resolved = self.resolver.resolve_public(host)
                    except BlockedTargetError as exc:
                        raise FetchError(str(exc), "blocked") from exc
                    except Exception as exc:  # noqa: BLE001
                        raise FetchError("DNS resolution failed", "network") from exc
                    ip = resolved.preferred
                    ip_host = f"[{ip}]" if ":" in ip else ip
                    target = httpx.URL(f"{scheme}://{ip_host}{path}")
                    request_headers["Host"] = host
                    if scheme == "https":
                        extensions["sni_hostname"] = host
                try:
                    request = client.build_request("GET", target, headers=request_headers, extensions=extensions)
                    response = client.send(request, stream=True)
                except httpx.TimeoutException as exc:
                    raise FetchError("The server did not respond in time", "timeout") from exc
                except httpx.ConnectError as exc:
                    msg = str(exc)
                    kind = "tls" if ("SSL" in msg or "certificate" in msg.lower()) else "network"
                    raise FetchError(msg[:300] or "Connection failed", kind) from exc
                except httpx.HTTPError as exc:
                    raise FetchError(str(exc)[:300] or "HTTP error", "network") from exc
                try:
                    body = b""
                    truncated = False
                    if read_body:
                        for chunk in response.iter_bytes():
                            body += chunk
                            if len(body) >= max_bytes:
                                body = body[:max_bytes]
                                truncated = True
                                break
                            if time.monotonic() > deadline:
                                truncated = True
                                break
                finally:
                    response.close()
                location = response.headers.get("location")
                hops.append(Hop(url=current, status=response.status_code, ip=ip, location=location))
                if follow_redirects and response.status_code in (301, 302, 303, 307, 308) and location:
                    current = urljoin(current, location.strip())
                    continue
                return FetchResult(
                    url=url,
                    final_url=current,
                    status=response.status_code,
                    headers=response.headers,
                    body=body,
                    ip=ip,
                    hops=hops,
                    tls_verified=verify,
                    truncated=truncated,
                )
        raise FetchError("Too many redirects", "too_many_redirects")
