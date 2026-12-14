"""End-to-end scan execution with mocked network, and PDF rendering in both languages."""
import io
import uuid
from datetime import UTC, datetime

import httpx
from pypdf import PdfReader

from app.models import Finding, Scan
from app.reports.pdf import build_report
from app.scanner.http_client import SafeHttpClient
from app.scanner.orchestrator import execute_scan
from app.scanner.result import r
from app.scanner.tls_checks import TlsScanOutput

H = "example.az"


def fake_tls(hostname, ip):
    return TlsScanOutput([r("tls.cert_expiry.ok", {"issuer": "Let's Encrypt", "expires": "2027-03-01", "days": 77}),
                          r("tls.legacy_tls.enabled", {"protocols": "TLS 1.0"})],
                         {"certificate": {"issuer": "Let's Encrypt", "not_after": "2027-03-01T00:00:00+00:00", "days_left": 77,
                                          "san": [H], "san_count": 1, "key_type": "ECDSA", "key_bits": 256, "serial": "abc"},
                          "protocols": {"supported": ["TLS 1.0", "TLS 1.2", "TLS 1.3"]}})


def test_execute_scan_end_to_end(fake_resolver_cls):
    resolver = fake_resolver_cls({(H, "A"): ["93.184.216.34"], (H, "NS"): ["ns1.dns.az", "ns2.dns.az"],
                                  (H, "TXT"): ["v=spf1 -all"], (f"_dmarc.{H}", "TXT"): ["v=DMARC1; p=none"]})

    def handler(req):
        if req.url.scheme == "http":
            return httpx.Response(301, headers={"location": f"https://{H}/"})
        return httpx.Response(200, headers={"content-type": "text/html"}, text="hi")

    outcome = execute_scan(H, resolver=resolver, http_client=SafeHttpClient(resolver=resolver, transport=httpx.MockTransport(handler)),
                           tls_runner=fake_tls)
    keys = {f.key for f in outcome.findings}
    assert {"dns.resolution.ok", "dns.nameservers.ok", "dns.caa.missing", "web.https.ok", "web.hsts.missing",
            "email.dmarc.none", "tls.legacy_tls.enabled"} <= keys
    assert 0 <= outcome.score.score < 100
    assert outcome.summary["email"]["spoofing_protection"] == "partial"


def test_private_target_is_never_contacted(fake_resolver_cls):
    resolver = fake_resolver_cls({(H, "A"): ["10.0.0.8"]})

    def handler(req):  # pragma: no cover - must not be called
        raise AssertionError("network must not be used for private targets")

    def tls(*a):  # pragma: no cover
        raise AssertionError("TLS must not be used for private targets")

    outcome = execute_scan(H, resolver=resolver, http_client=SafeHttpClient(resolver=resolver, transport=httpx.MockTransport(handler)),
                           tls_runner=tls)
    keys = {f.key for f in outcome.findings}
    assert {"dns.resolution.private", "web.assessment.not_assessed", "tls.assessment.not_assessed"} <= keys


def test_nonexistent_domain_raises(fake_resolver_cls):
    import pytest

    from app.scanner.netguard import TargetValidationError
    resolver = fake_resolver_cls({})
    resolver.nx_names = {H}
    with pytest.raises(TargetValidationError):
        execute_scan(H, resolver=resolver, http_client=SafeHttpClient(resolver=resolver), tls_runner=fake_tls)


def _scan_with_findings():
    scan = Scan(id=uuid.uuid4(), org_id=uuid.uuid4(), domain_id=uuid.uuid4(), hostname="bakı-test.az".encode("idna").decode(),
                status="completed", profile="extended", trigger="manual", score=58, grade="D",
                severity_counts={"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 0},
                score_breakdown={"deductions": [{"key": "email.dmarc.missing", "severity": "high", "points": 15, "category": "email"}],
                                 "categories": {"web": {"score": 80, "failed": 2, "passed": 5, "not_assessed": 0, "assessed": True}}},
                summary={"email": {"spoofing_protection": "vulnerable"}, "tls": fake_tls(H, None).summary},
                comparison={"previous_score": 50, "score_delta": 8, "new_issues": [{"key": "web.csp.missing", "severity": "medium"}],
                            "resolved_issues": [{"key": "tls.cert_expiry.expired", "severity": "critical"}]},
                created_at=datetime.now(UTC), finished_at=datetime.now(UTC))
    scan.findings = [
        Finding(key="email.dmarc.missing", check="email.dmarc", category="email", status="fail", severity="high", deduction=15,
                params={"domain": H}, evidence={"record": None}),
        Finding(key="web.hsts.ok", check="web.hsts", category="web", status="pass", severity="info", deduction=0,
                params={"max_age": 31536000}, evidence={}),
        Finding(key="email.dkim.not_discovered", check="email.dkim", category="email", status="info", severity="info",
                deduction=0, params={"count": 30}, evidence={}),
    ]
    previous = Scan(id=uuid.uuid4(), score=50, created_at=datetime.now(UTC), finished_at=datetime.now(UTC))
    return scan, previous


def test_pdf_english_and_azerbaijani():
    scan, previous = _scan_with_findings()
    for lang, needle in (("en", "Security Assessment Report"), ("az", "Təhlükəsizlik Qiymətləndirmə Hesabatı")):
        pdf = build_report(scan, lang=lang, detailed=True, previous=previous, organization="Nümunə MMC")
        assert pdf.startswith(b"%PDF")
        text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
        assert needle in text
        assert "58" in text
    az_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(build_report(scan, lang="az", previous=previous))).pages)
    assert "ə" in az_text and "DMARC qeydi yoxdur" in az_text


def test_basic_pdf_omits_evidence_and_comparison():
    scan, previous = _scan_with_findings()
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(build_report(scan, lang="en", detailed=False))).pages)
    assert "Technical evidence" not in text and "Comparison with previous" not in text and "basic report" in text
