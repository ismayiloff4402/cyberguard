"""TLS analysis on synthetic SSLyze results built from real X.509 certificates."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

from app.scanner.tls_checks import analyze_tls, hostname_matches

NOW = datetime(2026, 12, 14, tzinfo=UTC)


def make_cert(names, days_valid=90, key=None, self_signed=False):
    key = key or ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])])
    issuer = subject if self_signed else x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Let's Encrypt"),
                                                    x509.NameAttribute(NameOID.COMMON_NAME, "R10")])
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key.public_key())
            .serial_number(1234).not_valid_before(NOW - timedelta(days=10)).not_valid_after(NOW + timedelta(days=days_valid))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]), critical=False)
            .sign(key, hashes.SHA256()))


def completed(result):
    return NS(status=NS(name="COMPLETED"), result=result)


def proto(supported, ciphers=()):
    return completed(NS(is_tls_version_supported=supported,
                        accepted_cipher_suites=[NS(cipher_suite=NS(name=c, key_size=128, is_anonymous=False)) for c in ciphers]))


def server_result(cert, trusted=True, protocols=None):
    protocols = protocols or {}
    dep = NS(received_certificate_chain=[cert], path_validation_results=[
        NS(trust_store=NS(name="Mozilla"), was_validation_successful=trusted, validation_error=None if trusted else "unable to get local issuer certificate")],
        ocsp_response=None, verified_chain_has_sha1_signature=False, leaf_certificate_signed_certificate_timestamps_count=2,
        leaf_certificate_is_ev=False)
    scan = NS(certificate_info=completed(NS(certificate_deployments=[dep])))
    for attr in ("ssl_2_0", "ssl_3_0", "tls_1_0", "tls_1_1", "tls_1_2", "tls_1_3"):
        setattr(scan, f"{attr}_cipher_suites", protocols.get(attr, proto(attr in ("tls_1_2", "tls_1_3"))))
    return NS(scan_result=scan, connectivity_result=NS(highest_tls_version_supported=NS(name="TLS_1_3")))


def keys(out):
    return {r.key for r in out.results}


def test_good_configuration():
    out = analyze_tls("example.az", server_result(make_cert(["example.az", "www.example.az"])), now=NOW)
    assert {"tls.cert_expiry.ok", "tls.cert_trust.ok", "tls.cert_hostname.ok", "tls.cert_key.ok", "tls.cert_signature.ok",
            "tls.legacy_ssl.ok", "tls.legacy_tls.ok", "tls.modern_tls.ok", "tls.tls13.ok", "tls.weak_ciphers.ok"} <= keys(out)
    assert out.summary["certificate"]["issuer"] == "Let's Encrypt"


def test_expiring_untrusted_mismatch_weak():
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    cert = make_cert(["other.example.com"], days_valid=5, key=weak, self_signed=True)
    protocols = {"tls_1_0": proto(True, ["TLS_RSA_WITH_3DES_EDE_CBC_SHA"]), "tls_1_3": proto(False)}
    out = analyze_tls("example.az", server_result(cert, trusted=False, protocols=protocols), now=NOW)
    assert {"tls.cert_expiry.expiring_14", "tls.cert_trust.untrusted", "tls.cert_hostname.mismatch", "tls.cert_key.weak",
            "tls.legacy_tls.enabled", "tls.tls13.missing", "tls.weak_ciphers.enabled"} <= keys(out)
    untrusted = next(r for r in out.results if r.key == "tls.cert_trust.untrusted")
    assert untrusted.params["reason"] == "self-signed certificate"


def test_expired_certificate():
    out = analyze_tls("example.az", server_result(make_cert(["example.az"], days_valid=-3)), now=NOW)
    assert "tls.cert_expiry.expired" in keys(out)


def test_no_connectivity():
    out = analyze_tls("example.az", None, now=NOW)
    assert keys(out) == {"tls.assessment.not_assessed"}


def test_wildcard_matching():
    assert hostname_matches(["*.example.az"], "www.example.az")
    assert not hostname_matches(["*.example.az"], "a.b.example.az")
    assert not hostname_matches(["*.example.az"], "example.az")
    assert not hostname_matches(["*.az"], "example.az")
