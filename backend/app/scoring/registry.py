"""Registry of every finding outcome the scanner can produce.

Each outcome key (e.g. ``web.hsts.missing``) belongs to a *check* (``web.hsts``) and has a
fixed status and severity, so scoring is deterministic and fully explainable. Texts for each
key live in :mod:`app.i18n` (English + Azerbaijani).
"""
from __future__ import annotations

from dataclasses import dataclass

SEVERITY_WEIGHTS: dict[str, int] = {"critical": 30, "high": 15, "medium": 7, "low": 3, "info": 0}
SEVERITY_ORDER: dict[str, int] = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
STATUS_ORDER: dict[str, int] = {"fail": 0, "info": 1, "not_assessed": 2, "pass": 3}
CATEGORIES = ("web", "tls", "email", "dns")


@dataclass(frozen=True)
class FindingDef:
    key: str
    status: str  # pass|fail|info|not_assessed
    severity: str = "info"

    @property
    def check(self) -> str:
        return self.key.rsplit(".", 1)[0]

    @property
    def category(self) -> str:
        return self.key.split(".", 1)[0]

    @property
    def deduction(self) -> int:
        return SEVERITY_WEIGHTS[self.severity] if self.status == "fail" else 0


def _p(key: str) -> FindingDef:
    return FindingDef(key, "pass", "info")


def _f(key: str, severity: str) -> FindingDef:
    return FindingDef(key, "fail", severity)


def _i(key: str) -> FindingDef:
    return FindingDef(key, "info", "info")


def _n(key: str) -> FindingDef:
    return FindingDef(key, "not_assessed", "info")


_DEFS: list[FindingDef] = [
    # ----------------------------------------------------------------- website
    _p("web.https.ok"), _f("web.https.unavailable", "critical"), _i("web.https.cert_warning"),
    _p("web.http_redirect.ok"), _f("web.http_redirect.missing", "high"), _i("web.http_redirect.no_http"),
    _p("web.hsts.ok"), _f("web.hsts.missing", "medium"), _f("web.hsts.weak", "low"),
    _p("web.csp.ok"), _f("web.csp.missing", "medium"), _f("web.csp.unsafe", "low"), _f("web.csp.report_only", "low"),
    _p("web.xcto.ok"), _f("web.xcto.missing", "low"),
    _p("web.clickjacking.ok"), _f("web.clickjacking.missing", "medium"),
    _p("web.referrer.ok"), _f("web.referrer.missing", "low"), _f("web.referrer.unsafe", "medium"),
    _p("web.permissions_policy.ok"), _i("web.permissions_policy.missing"),
    _p("web.disclosure.ok"), _f("web.disclosure.found", "low"),
    _p("web.cookies.ok"), _p("web.cookies.none"), _f("web.cookies.insecure", "medium"), _f("web.cookies.weak", "low"),
    _p("web.mixed_content.ok"), _f("web.mixed_content.found", "medium"),
    _p("web.cors.ok"), _f("web.cors.permissive", "medium"),
    _p("web.security_txt.ok"), _i("web.security_txt.missing"),
    _p("web.exposed_git.ok"), _f("web.exposed_git.found", "critical"),
    _p("web.exposed_env.ok"), _f("web.exposed_env.found", "critical"),
    _i("web.offsite_redirect.info"),
    _n("web.assessment.not_assessed"),
    # ----------------------------------------------------------------- TLS
    _p("tls.cert_expiry.ok"), _f("tls.cert_expiry.expired", "critical"),
    _f("tls.cert_expiry.expiring_14", "high"), _f("tls.cert_expiry.expiring_30", "medium"),
    _p("tls.cert_trust.ok"), _f("tls.cert_trust.untrusted", "critical"),
    _p("tls.cert_hostname.ok"), _f("tls.cert_hostname.mismatch", "critical"),
    _p("tls.cert_key.ok"), _f("tls.cert_key.weak", "high"),
    _p("tls.cert_signature.ok"), _f("tls.cert_signature.weak", "high"),
    _p("tls.legacy_ssl.ok"), _f("tls.legacy_ssl.enabled", "critical"),
    _p("tls.legacy_tls.ok"), _f("tls.legacy_tls.enabled", "medium"),
    _p("tls.modern_tls.ok"), _f("tls.modern_tls.missing", "high"),
    _p("tls.tls13.ok"), _f("tls.tls13.missing", "low"),
    _p("tls.weak_ciphers.ok"), _f("tls.weak_ciphers.enabled", "medium"),
    _p("tls.ocsp_stapling.ok"), _i("tls.ocsp_stapling.missing"),
    _n("tls.assessment.not_assessed"),
    # ----------------------------------------------------------------- DNS
    _p("dns.resolution.ok"), _i("dns.resolution.no_address"), _n("dns.resolution.private"),
    _p("dns.nameservers.ok"), _f("dns.nameservers.single", "medium"),
    _p("dns.caa.ok"), _f("dns.caa.missing", "low"),
    _p("dns.dnssec.ok"), _f("dns.dnssec.missing", "low"),
    _p("dns.ipv6.ok"), _i("dns.ipv6.missing"),
    _p("dns.axfr.ok"), _f("dns.axfr.open", "high"),
    _n("dns.assessment.not_assessed"),
    # ----------------------------------------------------------------- e-mail
    _p("email.mx.ok"), _i("email.mx.none"), _i("email.mx.null"),
    _p("email.spf.ok"), _f("email.spf.missing", "high"), _f("email.spf.multiple", "high"),
    _f("email.spf.plus_all", "critical"), _f("email.spf.neutral", "medium"), _f("email.spf.softfail", "low"),
    _p("email.spf_lookups.ok"), _f("email.spf_lookups.exceeded", "medium"),
    _p("email.spf_mechanisms.ok"), _f("email.spf_mechanisms.invalid", "medium"), _f("email.spf_mechanisms.ptr", "low"),
    _p("email.dmarc.reject"), _p("email.dmarc.quarantine"), _f("email.dmarc.none", "medium"),
    _f("email.dmarc.missing", "high"), _f("email.dmarc.invalid", "high"), _f("email.dmarc.multiple", "high"),
    _p("email.dmarc_pct.ok"), _f("email.dmarc_pct.partial", "low"),
    _p("email.dmarc_reporting.ok"), _f("email.dmarc_reporting.missing", "low"),
    _p("email.dmarc_subdomain.ok"), _f("email.dmarc_subdomain.weak", "low"),
    _p("email.dkim.found"), _i("email.dkim.not_discovered"),
    _f("email.dkim.weak_key", "high"), _f("email.dkim.short_key", "low"),
    _p("email.mta_sts.ok"), _i("email.mta_sts.missing"), _i("email.mta_sts.testing"), _f("email.mta_sts.invalid", "medium"),
    _p("email.tls_rpt.ok"), _i("email.tls_rpt.missing"),
    _n("email.assessment.not_assessed"),
]

FINDINGS: dict[str, FindingDef] = {d.key: d for d in _DEFS}
CHECKS: list[str] = list(dict.fromkeys(d.check for d in _DEFS))


def get_def(key: str) -> FindingDef:
    try:
        return FINDINGS[key]
    except KeyError as exc:  # pragma: no cover - programming error
        raise KeyError(f"Unknown finding key: {key}") from exc
