"""TLS / certificate assessment with SSLyze.

Only non-intrusive SSLyze commands are used: certificate information and protocol / cipher
suite support (ordinary handshakes). Vulnerability probes such as Heartbleed, ROBOT, CCS
injection or renegotiation tests are deliberately NOT run.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import dsa, ec, ed448, ed25519, rsa
from cryptography.x509.oid import NameOID

from app.core.config import get_settings
from app.scanner.result import CheckResult, r

PROTOCOL_ATTRS = [
    ("ssl_2_0_cipher_suites", "SSL 2.0"),
    ("ssl_3_0_cipher_suites", "SSL 3.0"),
    ("tls_1_0_cipher_suites", "TLS 1.0"),
    ("tls_1_1_cipher_suites", "TLS 1.1"),
    ("tls_1_2_cipher_suites", "TLS 1.2"),
    ("tls_1_3_cipher_suites", "TLS 1.3"),
]
_WEAK_CIPHER_RE = re.compile(r"(RC4|3DES|DES_CBC|_DES_|DES-CBC|NULL|EXPORT|anon|_MD5|IDEA|RC2)", re.I)


@dataclass
class TlsScanOutput:
    results: list[CheckResult]
    summary: dict


# ----------------------------------------------------------------------------- SSLyze runner
def run_sslyze(hostname: str, ip: str | None):
    """Run SSLyze against hostname:443 pinned to ``ip``. Returns a ServerScanResult."""
    from sslyze import (
        HttpProxySettings,
        ScanCommand,
        Scanner,
        ServerNetworkConfiguration,
        ServerNetworkLocation,
        ServerScanRequest,
    )

    settings = get_settings()
    proxy_settings = None
    if settings.scanner_http_proxy:
        p = urlsplit(settings.scanner_http_proxy)
        proxy_settings = HttpProxySettings(hostname=p.hostname or "", port=p.port or 8080,
                                           basic_auth_user=p.username, basic_auth_password=p.password)
        location = ServerNetworkLocation(hostname=hostname, port=443, http_proxy_settings=proxy_settings)
    else:
        location = ServerNetworkLocation(hostname=hostname, port=443, ip_address=ip)
    request = ServerScanRequest(
        server_location=location,
        network_configuration=ServerNetworkConfiguration(
            tls_server_name_indication=hostname, network_timeout=6, network_max_retries=1,
            http_user_agent=settings.scanner_user_agent,
        ),
        scan_commands={
            ScanCommand.CERTIFICATE_INFO,
            ScanCommand.SSL_2_0_CIPHER_SUITES,
            ScanCommand.SSL_3_0_CIPHER_SUITES,
            ScanCommand.TLS_1_0_CIPHER_SUITES,
            ScanCommand.TLS_1_1_CIPHER_SUITES,
            ScanCommand.TLS_1_2_CIPHER_SUITES,
            ScanCommand.TLS_1_3_CIPHER_SUITES,
        },
    )
    scanner = Scanner(per_server_concurrent_connections_limit=4, concurrent_server_scans_limit=1)
    scanner.queue_scans([request])
    for result in scanner.get_results():
        return result
    return None


# ----------------------------------------------------------------------------- helpers
def _name_attr(name: x509.Name, oid) -> str | None:
    attrs = name.get_attributes_for_oid(oid)
    return str(attrs[0].value) if attrs else None


def cert_dns_names(cert: x509.Certificate) -> list[str]:
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        return [n.lower() for n in san.value.get_values_for_type(x509.DNSName)]
    except x509.ExtensionNotFound:
        cn = _name_attr(cert.subject, NameOID.COMMON_NAME)
        return [cn.lower()] if cn else []


def hostname_matches(names: list[str], hostname: str) -> bool:
    host = hostname.lower().rstrip(".")
    for name in names:
        name = name.rstrip(".")
        if name == host:
            return True
        if name.startswith("*."):
            suffix = name[2:]
            if host.endswith("." + suffix) and host.count(".") == suffix.count(".") + 1 and suffix.count(".") >= 1:
                return True
    return False


def describe_key(cert: x509.Certificate) -> tuple[str, int | None]:
    key = cert.public_key()
    if isinstance(key, rsa.RSAPublicKey):
        return "RSA", key.key_size
    if isinstance(key, ec.EllipticCurvePublicKey):
        return f"ECDSA ({key.curve.name})", key.curve.key_size
    if isinstance(key, ed25519.Ed25519PublicKey):
        return "Ed25519", 256
    if isinstance(key, ed448.Ed448PublicKey):
        return "Ed448", 456
    if isinstance(key, dsa.DSAPublicKey):
        return "DSA", key.key_size
    return "unknown", None


def _completed(attempt) -> bool:
    return attempt is not None and getattr(attempt.status, "name", str(attempt.status)).upper() == "COMPLETED" and attempt.result is not None


# ----------------------------------------------------------------------------- analysis (pure)
def analyze_tls(hostname: str, server_result, now: datetime | None = None, expiry_alert_days: int = 14) -> TlsScanOutput:
    now = now or datetime.now(UTC)
    results: list[CheckResult] = []
    summary: dict = {"hostname": hostname}

    if server_result is None or server_result.scan_result is None or server_result.connectivity_result is None:
        results.append(r("tls.assessment.not_assessed", {"reason": "No TLS connection could be established on port 443"}))
        summary["error"] = "connectivity"
        return TlsScanOutput(results, summary)

    scan = server_result.scan_result
    summary["highest_protocol"] = getattr(server_result.connectivity_result.highest_tls_version_supported, "name", None)

    # ---------------------------------------------------------------- certificate
    cert_attempt = scan.certificate_info
    if _completed(cert_attempt) and cert_attempt.result.certificate_deployments:
        dep = cert_attempt.result.certificate_deployments[0]
        leaf: x509.Certificate = dep.received_certificate_chain[0]
        not_after = leaf.not_valid_after_utc
        not_before = leaf.not_valid_before_utc
        days_left = int((not_after - now).total_seconds() // 86400)
        names = cert_dns_names(leaf)
        key_type, key_bits = describe_key(leaf)
        sig_hash = leaf.signature_hash_algorithm.name if leaf.signature_hash_algorithm else "none"
        issuer_org = _name_attr(leaf.issuer, NameOID.ORGANIZATION_NAME)
        issuer_cn = _name_attr(leaf.issuer, NameOID.COMMON_NAME)
        trust = {}
        for pvr in dep.path_validation_results:
            trust[pvr.trust_store.name] = {"trusted": pvr.was_validation_successful, "error": pvr.validation_error}
        mozilla = [v for k, v in trust.items() if k.lower().startswith("mozilla")]
        trusted = mozilla[0]["trusted"] if mozilla else any(v["trusted"] for v in trust.values())
        validation_error = (mozilla[0]["error"] if mozilla else None) or next((v["error"] for v in trust.values() if v["error"]), None)
        self_signed = leaf.issuer == leaf.subject
        summary["certificate"] = {
            "subject": _name_attr(leaf.subject, NameOID.COMMON_NAME),
            "issuer": issuer_org or issuer_cn,
            "issuer_cn": issuer_cn,
            "not_before": not_before.isoformat(),
            "not_after": not_after.isoformat(),
            "days_left": days_left,
            "san": names[:25],
            "san_count": len(names),
            "key_type": key_type,
            "key_bits": key_bits,
            "signature_hash": sig_hash,
            "serial": format(leaf.serial_number, "x"),
            "chain_length": len(dep.received_certificate_chain),
            "trusted": trusted,
            "trust_stores": {k: v["trusted"] for k, v in trust.items()},
            "self_signed": self_signed,
            "ocsp_stapled": dep.ocsp_response is not None,
            "sct_count": dep.leaf_certificate_signed_certificate_timestamps_count,
            "is_ev": dep.leaf_certificate_is_ev,
        }
        cert_params = {"issuer": issuer_org or issuer_cn or "unknown", "expires": not_after.date().isoformat(), "days": days_left}
        if days_left < 0:
            results.append(r("tls.cert_expiry.expired", cert_params, not_after=not_after.isoformat()))
        elif days_left <= expiry_alert_days:
            results.append(r("tls.cert_expiry.expiring_14", cert_params, not_after=not_after.isoformat()))
        elif days_left <= 30:
            results.append(r("tls.cert_expiry.expiring_30", cert_params, not_after=not_after.isoformat()))
        else:
            results.append(r("tls.cert_expiry.ok", cert_params, not_after=not_after.isoformat()))

        if trusted:
            results.append(r("tls.cert_trust.ok", {"issuer": cert_params["issuer"]}))
        else:
            reason = "self-signed certificate" if self_signed else (validation_error or "chain could not be validated")
            results.append(r("tls.cert_trust.untrusted", {"reason": reason[:200], "issuer": cert_params["issuer"]},
                             trust_stores={k: v["trusted"] for k, v in trust.items()}))

        if hostname_matches(names, hostname):
            results.append(r("tls.cert_hostname.ok", {"hostname": hostname}))
        else:
            results.append(r("tls.cert_hostname.mismatch", {"hostname": hostname, "names": ", ".join(names[:5])}, names=names[:25]))

        weak_key = (key_type == "RSA" and (key_bits or 0) < 2048) or (key_type.startswith("ECDSA") and (key_bits or 0) < 256) or key_type == "DSA"
        results.append(r("tls.cert_key.weak" if weak_key else "tls.cert_key.ok", {"key": f"{key_type} {key_bits or ''}".strip()}))

        weak_sig = sig_hash.lower() in ("md5", "sha1") or bool(dep.verified_chain_has_sha1_signature)
        results.append(r("tls.cert_signature.weak" if weak_sig else "tls.cert_signature.ok", {"algorithm": sig_hash.upper()}))

        results.append(r("tls.ocsp_stapling.ok" if dep.ocsp_response is not None else "tls.ocsp_stapling.missing", {}))
    else:
        results.append(r("tls.assessment.not_assessed", {"reason": "Certificate information could not be retrieved"}))

    # ---------------------------------------------------------------- protocols & ciphers
    supported: list[str] = []
    unknown: list[str] = []
    weak_ciphers: list[str] = []
    for attr, label in PROTOCOL_ATTRS:
        attempt = getattr(scan, attr, None)
        if not _completed(attempt):
            unknown.append(label)
            continue
        res = attempt.result
        if res.is_tls_version_supported:
            supported.append(label)
            if label not in ("SSL 2.0", "SSL 3.0"):
                for accepted in res.accepted_cipher_suites:
                    cs = accepted.cipher_suite
                    if cs.is_anonymous or (cs.key_size and cs.key_size < 128) or _WEAK_CIPHER_RE.search(cs.name):
                        weak_ciphers.append(f"{label}: {cs.name}")
    summary["protocols"] = {"supported": supported, "unknown": unknown}
    if len(unknown) == len(PROTOCOL_ATTRS):
        results.append(r("tls.assessment.not_assessed", {"reason": "Protocol support could not be determined"}))
        return TlsScanOutput(results, summary)

    legacy_ssl = [p for p in supported if p.startswith("SSL")]
    legacy_tls = [p for p in supported if p in ("TLS 1.0", "TLS 1.1")]
    results.append(r("tls.legacy_ssl.enabled", {"protocols": ", ".join(legacy_ssl)}) if legacy_ssl else r("tls.legacy_ssl.ok", {}))
    results.append(r("tls.legacy_tls.enabled", {"protocols": ", ".join(legacy_tls)}) if legacy_tls else r("tls.legacy_tls.ok", {}))
    modern = [p for p in supported if p in ("TLS 1.2", "TLS 1.3")]
    results.append(r("tls.modern_tls.ok", {"protocols": ", ".join(modern)}) if modern else r("tls.modern_tls.missing", {}))
    if "TLS 1.3" not in unknown:
        results.append(r("tls.tls13.ok", {}) if "TLS 1.3" in supported else r("tls.tls13.missing", {}))
    summary["weak_ciphers"] = weak_ciphers[:20]
    if weak_ciphers:
        results.append(r("tls.weak_ciphers.enabled", {"count": len(weak_ciphers), "examples": ", ".join(weak_ciphers[:3])},
                         ciphers=weak_ciphers[:20]))
    else:
        results.append(r("tls.weak_ciphers.ok", {}))
    return TlsScanOutput(results, summary)


def run_tls_checks(hostname: str, ip: str | None) -> TlsScanOutput:
    settings = get_settings()
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(run_sslyze, hostname, ip)
    try:
        server_result = future.result(timeout=settings.tls_scan_timeout_seconds)
    except FutureTimeout:
        pool.shutdown(wait=False, cancel_futures=True)
        return TlsScanOutput([r("tls.assessment.not_assessed", {"reason": "TLS assessment timed out"})], {"error": "timeout"})
    except Exception:  # noqa: BLE001 - never leak scanner internals
        pool.shutdown(wait=False, cancel_futures=True)
        return TlsScanOutput([r("tls.assessment.not_assessed", {"reason": "TLS assessment failed"})], {"error": "failed"})
    pool.shutdown(wait=False)
    return analyze_tls(hostname, server_result, expiry_alert_days=settings.cert_expiry_alert_days)
