"""Runs all checks for one domain and returns scored findings + a summary."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.core.config import get_settings
from app.scanner.dns_checks import run_dns_checks
from app.scanner.email_checks import run_email_checks
from app.scanner.http_client import SafeHttpClient
from app.scanner.netguard import PublicResolver, TargetValidationError, normalize_hostname, registrable_domain
from app.scanner.result import CheckResult, r
from app.scanner.tls_checks import run_tls_checks
from app.scanner.web_checks import run_web_checks
from app.scoring.engine import ScoredFinding, ScoreResult, compute_score, materialize

logger = logging.getLogger(__name__)


@dataclass
class ScanOutcome:
    hostname: str
    profile: str
    findings: list[ScoredFinding]
    score: ScoreResult
    summary: dict
    duration_seconds: float


def execute_scan(
    hostname: str,
    *,
    extended: bool = False,
    dkim_selectors: list[str] | None = None,
    resolver: PublicResolver | None = None,
    http_client: SafeHttpClient | None = None,
    tls_runner=run_tls_checks,
) -> ScanOutcome:
    started = time.monotonic()
    hostname = normalize_hostname(hostname)
    resolver = resolver or PublicResolver()
    http_client = http_client or SafeHttpClient(resolver=resolver)
    settings = get_settings()
    raw: list[CheckResult] = []
    summary: dict = {"hostname": hostname, "profile": "extended" if extended else "baseline"}

    if resolver.domain_exists(registrable_domain(hostname)) is False:
        raise TargetValidationError("The domain does not exist in public DNS.")

    dns_out = run_dns_checks(hostname, resolver, extended=extended)
    raw.extend(dns_out.results)
    summary["dns"] = dns_out.summary

    with ThreadPoolExecutor(max_workers=3) as pool:
        email_future = pool.submit(run_email_checks, hostname, resolver, dkim_selectors or [], http_client)
        web_future = tls_future = None
        if dns_out.public_ip:
            web_future = pool.submit(run_web_checks, hostname, http_client, extended)
            tls_future = pool.submit(tls_runner, hostname, dns_out.public_ip)
        else:
            reason = (
                "The domain resolves to private or internal addresses, which are never scanned"
                if dns_out.blocked else "The domain has no public web address (A/AAAA record)"
            )
            raw.append(r("web.assessment.not_assessed", {"reason": reason}))
            raw.append(r("tls.assessment.not_assessed", {"reason": reason}))

        timeout = settings.scan_total_timeout_seconds
        for name, future in (("email", email_future), ("web", web_future), ("tls", tls_future)):
            if future is None:
                continue
            remaining = max(5.0, timeout - (time.monotonic() - started))
            try:
                out = future.result(timeout=remaining)
                raw.extend(out.results)
                summary[name] = out.summary
            except Exception as exc:  # noqa: BLE001 - one failing module must not fail the scan
                logger.warning("scan module failed", extra={"fields": {"module": name, "error": type(exc).__name__}})
                raw.append(r(f"{name}.assessment.not_assessed", {"reason": "This part of the assessment could not be completed"}))

    findings = materialize(raw)
    score = compute_score(findings)
    return ScanOutcome(
        hostname=hostname,
        profile=summary["profile"],
        findings=findings,
        score=score,
        summary=summary,
        duration_seconds=round(time.monotonic() - started, 2),
    )
