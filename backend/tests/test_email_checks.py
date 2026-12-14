"""E-mail authentication checks against an in-memory DNS."""
import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.i18n import finding_text
from app.scanner.email_checks import parse_dkim, parse_dmarc, parse_spf, run_email_checks

D = "example.az"


def dkim_record(bits: int) -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=bits).public_key()
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return f"v=DKIM1; k=rsa; p={base64.b64encode(der).decode()}"


def keys(out):
    return {r.key for r in out.results}


def run(fake_resolver_cls, records, selectors=None):
    return run_email_checks(D, fake_resolver_cls(records), selectors or [], http_client=None)


def test_parse_spf():
    rec = parse_spf("v=spf1 ip4:192.0.2.0/24 include:_spf.google.com mx a/24 ~all")
    assert rec.all_qualifier == "~"
    assert [t.name for t in rec.terms] == ["ip4", "include", "mx", "a", "all"]
    assert not rec.errors


def test_parse_spf_errors():
    rec = parse_spf("v=spf1 ip4:999.1.1.1 foo:bar include: -all a")
    assert any("invalid network" in e for e in rec.errors)
    assert any("unknown mechanism" in e for e in rec.errors)
    assert any("after 'all'" in e for e in rec.errors)


def test_parse_dmarc():
    rec = parse_dmarc("v=DMARC1; p=reject; sp=none; pct=50; rua=mailto:d@example.az")
    assert rec.policy == "reject" and rec.subdomain_policy == "none" and rec.pct == 50 and not rec.errors
    bad = parse_dmarc("p=reject; v=DMARC1")
    assert bad.errors


def test_well_protected_domain(fake_resolver_cls):
    out = run(fake_resolver_cls, {
        (D, "MX"): [(10, "mx.example.az")],
        (D, "TXT"): ["v=spf1 include:_spf.example.net -all", "google-site-verification=abc"],
        ("_spf.example.net", "TXT"): ["v=spf1 ip4:93.184.216.0/24 -all"],
        (f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=reject; rua=mailto:dmarc@example.az"],
        (f"selector1._domainkey.{D}", "TXT"): [dkim_record(2048)],
        (f"_smtp._tls.{D}", "TXT"): ["v=TLSRPTv1; rua=mailto:tls@example.az"],
    })
    k = keys(out)
    assert {"email.spf.ok", "email.dmarc.reject", "email.dkim.found", "email.spf_lookups.ok",
            "email.dmarc_reporting.ok", "email.tls_rpt.ok", "email.mta_sts.missing"} <= k
    assert out.summary["spoofing_protection"] == "protected"
    assert out.summary["dkim"]["found"][0]["bits"] == 2048


def test_unprotected_domain(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "MX"): [(10, "mx.example.az")]})
    k = keys(out)
    assert {"email.spf.missing", "email.dmarc.missing", "email.dkim.not_discovered"} <= k
    assert out.summary["spoofing_protection"] == "vulnerable"


def test_dkim_absence_is_never_claimed(fake_resolver_cls):
    out = run(fake_resolver_cls, {})
    assert "email.dkim.not_discovered" in keys(out)
    for lang in ("en", "az"):
        text = finding_text("email.dkim.not_discovered", {"count": 30}, lang)
        assert ("does not mean DKIM is missing" in text["title"]) or ("DKIM-in olmadığı demək deyil" in text["title"])


def test_custom_selector_is_probed(fake_resolver_cls):
    out = run(fake_resolver_cls, {(f"mycorp2026._domainkey.{D}", "TXT"): [dkim_record(1024)]}, selectors=["MyCorp2026"])
    k = keys(out)
    assert "email.dkim.found" in k and "email.dkim.short_key" in k


def test_plus_all_is_critical(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "TXT"): ["v=spf1 +all"], (f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=none"]})
    assert {"email.spf.plus_all", "email.dmarc.none"} <= keys(out)
    assert out.summary["spoofing_protection"] == "vulnerable"


def test_softfail_with_enforced_dmarc_is_ok(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "TXT"): ["v=spf1 mx ~all"], (f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=quarantine; rua=mailto:a@b.az"]})
    assert "email.spf.ok" in keys(out) and "email.dmarc.quarantine" in keys(out)


def test_softfail_without_dmarc_enforcement(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "TXT"): ["v=spf1 mx ~all"], (f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=none"]})
    assert "email.spf.softfail" in keys(out)
    assert out.summary["spoofing_protection"] == "partial"


def test_multiple_spf_records(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "TXT"): ["v=spf1 -all", "v=spf1 mx -all"]})
    assert "email.spf.multiple" in keys(out)


def test_spf_lookup_limit(fake_resolver_cls):
    records = {(D, "TXT"): ["v=spf1 " + " ".join(f"include:s{i}.example.net" for i in range(12)) + " -all"]}
    for i in range(12):
        records[(f"s{i}.example.net", "TXT")] = ["v=spf1 ip4:93.184.216.34 -all"]
    out = run(fake_resolver_cls, records)
    assert "email.spf_lookups.exceeded" in keys(out)


def test_spf_redirect_policy(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "TXT"): ["v=spf1 redirect=_spf.example.net"],
                                  ("_spf.example.net", "TXT"): ["v=spf1 ip4:93.184.216.0/24 -all"],
                                  (f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=reject; rua=mailto:a@b.az"]})
    assert "email.spf.ok" in keys(out)


def test_subdomain_inherits_org_dmarc(fake_resolver_cls):
    out = run_email_checks("shop.example.az", fake_resolver_cls({
        ("_dmarc.example.az", "TXT"): ["v=DMARC1; p=reject; sp=quarantine; rua=mailto:a@b.az"]}), [], None)
    assert "email.dmarc.quarantine" in keys(out)


def test_dmarc_partial_and_subdomain_weak(fake_resolver_cls):
    out = run(fake_resolver_cls, {(f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=reject; sp=none; pct=25"]})
    k = keys(out)
    assert {"email.dmarc_pct.partial", "email.dmarc_subdomain.weak", "email.dmarc_reporting.missing"} <= k


def test_invalid_dmarc(fake_resolver_cls):
    out = run(fake_resolver_cls, {(f"_dmarc.{D}", "TXT"): ["v=DMARC1; p=block"]})
    assert "email.dmarc.invalid" in keys(out)


def test_null_mx(fake_resolver_cls):
    out = run(fake_resolver_cls, {(D, "MX"): [(0, ".")]})
    assert "email.mx.null" in keys(out)


def test_dns_timeout_is_not_assessed(fake_resolver_cls):
    out = run_email_checks(D, fake_resolver_cls({}, timeout_names={D}), [], None)
    assert keys(out) == {"email.assessment.not_assessed"}


@pytest.mark.parametrize("bits", [1024, 2048])
def test_parse_dkim_bits(bits):
    assert parse_dkim(dkim_record(bits))["bits"] == bits


def test_parse_dkim_revoked():
    assert parse_dkim("v=DKIM1; p=")["revoked"]
