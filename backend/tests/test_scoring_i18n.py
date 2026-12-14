"""Scoring transparency and translation completeness."""
import re

import pytest

from app.i18n import az, en, finding_text
from app.scanner.result import r
from app.scoring.engine import compute_score, grade_for, materialize
from app.scoring.registry import FINDINGS, SEVERITY_WEIGHTS

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


def test_weights_and_grades():
    assert SEVERITY_WEIGHTS == {"critical": 30, "high": 15, "medium": 7, "low": 3, "info": 0}
    assert [grade_for(s) for s in (100, 90, 89, 80, 65, 64, 50, 49, 0)] == ["A", "A", "B", "B", "C", "D", "D", "F", "F"]


def test_score_is_sum_of_deductions():
    findings = materialize([r("web.https.ok"), r("web.hsts.missing"), r("email.dmarc.missing"), r("dns.caa.missing"),
                            r("tls.legacy_ssl.enabled"), r("email.dkim.not_discovered"), r("tls.assessment.not_assessed")])
    score = compute_score(findings)
    assert score.total_deduction == 7 + 15 + 3 + 30
    assert score.score == 100 - 55
    assert score.severity_counts == {"critical": 1, "high": 1, "medium": 1, "low": 1, "info": 0}
    assert sum(d["points"] for d in score.breakdown["deductions"]) == score.total_deduction
    assert score.breakdown["categories"]["tls"]["not_assessed"] == 1
    assert score.breakdown["coverage"] == {"assessed": 6, "total": 7}


def test_score_never_negative_and_info_free():
    many = materialize([r("web.https.unavailable"), r("tls.cert_expiry.expired"), r("tls.cert_trust.untrusted"),
                        r("tls.legacy_ssl.enabled"), r("email.spf.plus_all")])
    assert compute_score(many).score == 0
    infos = materialize([r("email.dkim.not_discovered"), r("web.security_txt.missing"), r("dns.ipv6.missing")])
    assert compute_score(infos).score == 100


def test_duplicate_keys_counted_once():
    assert compute_score(materialize([r("web.csp.missing"), r("web.csp.missing")])).total_deduction == 7


@pytest.mark.parametrize("catalog", [en, az], ids=["en", "az"])
def test_every_finding_has_text(catalog):
    for key, d in FINDINGS.items():
        entry = catalog.FINDINGS.get(key)
        assert entry and entry.get("t") and "d" in entry, f"missing text for {key}"
        if d.status == "fail":
            assert entry.get("i") and entry.get("f"), f"{key} needs impact and fix text"
    for check in {d.check for d in FINDINGS.values()}:
        assert check in catalog.CHECKS, f"missing check name {check}"


def test_translations_use_same_placeholders():
    for key in FINDINGS:
        for field in ("t", "d", "i", "f"):
            en_p = set(PLACEHOLDER.findall(en.FINDINGS[key].get(field, "")))
            az_p = set(PLACEHOLDER.findall(az.FINDINGS[key].get(field, "")))
            assert en_p == az_p, f"{key}.{field}: {en_p} != {az_p}"


def test_render_does_not_break_on_braces():
    text = finding_text("dns.axfr.open", {"nameserver": "ns1.example.az", "zone": "example.az"}, "en")
    assert "ns1.example.az" in text["description"] and "{ <secondary IPs>; }" in text["recommendation"]
