"""Domain ownership verification (DNS TXT record or HTTP file)."""
from __future__ import annotations

import secrets
from dataclasses import dataclass

import dns.exception

from app.scanner.http_client import FetchError, SafeHttpClient
from app.scanner.netguard import PublicResolver

TXT_PREFIX = "cyberguard-verification="
HTTP_PATH = "/.well-known/cyberguard-verification.txt"


def new_token() -> str:
    return secrets.token_hex(16)


def instructions(hostname: str, token: str) -> dict:
    return {
        "dns": {
            "type": "TXT",
            "names": [hostname, f"_cyberguard.{hostname}"],
            "value": f"{TXT_PREFIX}{token}",
        },
        "http": {
            "url": f"https://{hostname}{HTTP_PATH}",
            "content": f"{TXT_PREFIX}{token}",
        },
    }


@dataclass
class VerificationResult:
    verified: bool
    method: str
    detail: str


def verify_dns(hostname: str, token: str, resolver: PublicResolver | None = None) -> VerificationResult:
    resolver = resolver or PublicResolver()
    expected = f"{TXT_PREFIX}{token}"
    for name in (f"_cyberguard.{hostname}", hostname):
        try:
            records = resolver.query_txt(name)
        except dns.exception.DNSException:
            continue
        if any(rec.strip() == expected for rec in records):
            return VerificationResult(True, "dns", f"TXT record found at {name}")
    return VerificationResult(False, "dns", "The TXT record was not found yet. DNS changes can take up to an hour to propagate.")


def verify_http(hostname: str, token: str, client: SafeHttpClient | None = None) -> VerificationResult:
    client = client or SafeHttpClient()
    expected = f"{TXT_PREFIX}{token}"
    try:
        # Redirects are allowed only within validated public targets (enforced by the client)
        res = client.fetch(f"https://{hostname}{HTTP_PATH}", max_bytes=4096)
    except FetchError as exc:
        return VerificationResult(False, "http", f"The verification file could not be downloaded ({exc.kind}).")
    if res.status == 200 and expected in res.text.strip().splitlines()[:5]:
        return VerificationResult(True, "http", "Verification file found")
    if res.status == 200 and res.text.strip() == expected:
        return VerificationResult(True, "http", "Verification file found")
    return VerificationResult(False, "http", f"The file did not contain the expected token (HTTP {res.status}).")
