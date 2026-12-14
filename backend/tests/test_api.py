"""API integration tests: auth, tenancy isolation, plan limits, scans, reports, monitoring, billing, admin."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, Domain, EmailLog, Notification, Organization, Scan
from app.scanner.result import r
from app.scoring.engine import compute_score, materialize
from tests.conftest import make_token


@pytest.fixture(autouse=True)
def stub_scanner(monkeypatch):
    """Run scans synchronously with deterministic results (network is tested elsewhere)."""
    import app.services.scans as scans_mod
    from app.scanner.orchestrator import ScanOutcome

    state = {"keys": ["web.https.ok", "web.hsts.missing", "email.dmarc.missing", "tls.cert_expiry.ok"], "days_left": 60}

    def fake_execute(hostname, extended=False, dkim_selectors=None):
        findings = materialize([r(k, {"domain": hostname}) for k in state["keys"]])
        return ScanOutcome(hostname=hostname, profile="extended" if extended else "baseline", findings=findings,
                           score=compute_score(findings),
                           summary={"email": {"spoofing_protection": "vulnerable"},
                                    "tls": {"certificate": {"days_left": state["days_left"], "serial": "s1",
                                                            "not_after": "2027-01-01T00:00:00+00:00"}}},
                           duration_seconds=0.1)

    monkeypatch.setattr(scans_mod, "execute_scan", fake_execute)
    monkeypatch.setattr(scans_mod, "dispatch_scan", lambda scan_id: scans_mod.process_scan(scan_id))
    import app.api.routes.public as public_mod
    monkeypatch.setattr(public_mod, "domain_exists", lambda name: name != "doesnotexist-cg.az")
    return state


def add_domain(user, hostname="example.az"):
    res = user.post("/api/v1/domains", json={"hostname": hostname, "authorization_confirmed": True})
    assert res.status_code == 201, res.text
    return res.json()


def verify(db, domain_id):
    d = db.get(Domain, uuid.UUID(domain_id))
    d.verified_at = datetime.now(UTC)
    d.verification_method = "dns"
    db.commit()


def set_plan(db, user, plan):
    user.get("/api/v1/me")  # ensure the account exists
    db.expire_all()
    org = db.scalar(select(Organization).where(Organization.name == user.email.split("@")[1]))
    org.plan_code = plan
    db.commit()
    return org


# ------------------------------------------------------------------ authentication
def test_requires_authentication(client):
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_rejects_bad_tokens(client):
    uid = uuid.uuid4()
    for token in (make_token(uid, exp=1), make_token(uid, aud="other"), make_token(uid, role="anon"),
                  make_token(uid, is_anonymous=True), make_token(uid, iss="https://evil.example/auth/v1")):
        assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    import jwt
    none_token = jwt.encode({"sub": str(uid), "email": "x@y.az", "aud": "authenticated"}, key=None, algorithm="none")
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {none_token}"}).status_code == 401


def test_bootstrap_creates_org_and_free_plan(alice):
    me = alice.get("/api/v1/me").json()
    assert me["user"]["email"] == "alice@example.az"
    assert me["organization"]["role"] == "owner"
    assert me["plan"]["code"] == "free"
    assert me["usage"]["domains_limit"] == 1


def test_security_headers(client):
    res = client.get("/api/v1/health")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in res.headers["content-security-policy"]
    assert res.headers["x-request-id"]


def test_error_responses_hide_internals(client):
    res = client.post("/api/v1/public/email-check", content=b"{bad json", headers={"content-type": "application/json"})
    assert res.status_code == 422
    assert "Traceback" not in res.text


# ------------------------------------------------------------------ domains
def test_domain_validation_and_attestation(alice):
    assert alice.post("/api/v1/domains", json={"hostname": "example.az", "authorization_confirmed": False}).status_code == 422
    for bad in ("localhost", "10.0.0.1", "intranet.local", "example.az:8080", "co.uk"):
        res = alice.post("/api/v1/domains", json={"hostname": bad, "authorization_confirmed": True})
        assert res.status_code == 422, bad
    d = add_domain(alice, "https://WWW.Example.az/about")
    assert d["hostname"] == "www.example.az"
    assert d["verification"]["dns"]["value"].startswith("cyberguard-verification=")


def test_nonexistent_domain_rejected(alice):
    res = alice.post("/api/v1/domains", json={"hostname": "doesnotexist-cg.az", "authorization_confirmed": True})
    assert res.status_code == 422 and "does not exist" in res.json()["detail"]


def test_free_plan_domain_limit(alice):
    add_domain(alice, "example.az")
    res = alice.post("/api/v1/domains", json={"hostname": "second.az", "authorization_confirmed": True})
    assert res.status_code == 402


def test_tenant_isolation(alice, bob):
    d = add_domain(alice)
    scan = alice.post(f"/api/v1/domains/{d['id']}/scans").json()
    for path in (f"/api/v1/domains/{d['id']}", f"/api/v1/domains/{d['id']}/scans", f"/api/v1/scans/{scan['id']}",
                 f"/api/v1/scans/{scan['id']}/report.pdf", f"/api/v1/scans/{scan['id']}/findings/web.hsts.missing"):
        assert bob.get(path).status_code == 404, path
    assert bob.delete(f"/api/v1/domains/{d['id']}").status_code == 404
    assert bob.post(f"/api/v1/domains/{d['id']}/scans").status_code == 404
    assert bob.get("/api/v1/domains").json() == []
    assert bob.get("/api/v1/scans").json()["items"] == []


# ------------------------------------------------------------------ scans, findings, reports
def test_scan_lifecycle_and_report(alice, db):
    d = add_domain(alice)
    queued = alice.post(f"/api/v1/domains/{d['id']}/scans")
    assert queued.status_code == 202
    scan = alice.get(f"/api/v1/scans/{queued.json()['id']}").json()
    assert scan["status"] == "completed"
    assert scan["score"] == 100 - 7 - 15
    assert scan["profile"] == "baseline"
    assert {f["key"] for f in scan["findings"]} >= {"web.hsts.missing", "email.dmarc.missing"}
    assert scan["score_breakdown"]["deductions"][0]["title"]
    assert scan["comparison"] is None and scan["comparison_locked"] is True  # free plan

    az = alice.get(f"/api/v1/scans/{scan['id']}?lang=az").json()
    dmarc = next(f for f in az["findings"] if f["key"] == "email.dmarc.missing")
    assert dmarc["title"] == "DMARC qeydi yoxdur" and dmarc["severity_label"] == "Yüksək"

    detail = alice.get(f"/api/v1/scans/{scan['id']}/findings/email.dmarc.missing").json()
    assert detail["finding"]["recommendation"] and detail["history"]

    for lang in ("en", "az"):
        pdf = alice.get(f"/api/v1/scans/{scan['id']}/report.pdf?lang={lang}")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert "attachment" in pdf.headers["content-disposition"]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "report.downloaded")) is not None


def test_scan_rate_and_cooldown(alice):
    d = add_domain(alice)
    assert alice.post(f"/api/v1/domains/{d['id']}/scans").status_code == 202
    second = alice.post(f"/api/v1/domains/{d['id']}/scans")
    assert second.status_code == 429  # global per-target cooldown
    assert "retry-after" in second.headers


def test_manual_scan_monthly_limit(alice, db, monkeypatch):
    d = add_domain(alice)
    from app.core.ratelimit import get_limiter
    monkeypatch.setattr(get_limiter(), "acquire_lock", lambda *a, **k: True)
    for _ in range(10):
        assert alice.post(f"/api/v1/domains/{d['id']}/scans").status_code == 202
    assert alice.post(f"/api/v1/domains/{d['id']}/scans").status_code == 402


def test_failed_manual_scan_is_not_counted(alice, db, monkeypatch):
    import app.services.scans as scans_mod

    def boom(hostname, extended=False, dkim_selectors=None):
        raise RuntimeError("resolver exploded at /internal/path")

    monkeypatch.setattr(scans_mod, "execute_scan", boom)
    d = add_domain(alice)
    queued = alice.post(f"/api/v1/domains/{d['id']}/scans").json()
    scan = alice.get(f"/api/v1/scans/{queued['id']}").json()
    assert scan["status"] == "failed"
    assert "internal" not in scan["error"] and "exploded" not in scan["error"]  # no internals leak to customers
    assert alice.get("/api/v1/me").json()["usage"]["manual_scans_used"] == 0


def test_comparison_on_paid_plan(alice, db, stub_scanner, monkeypatch):
    from app.core.ratelimit import get_limiter
    monkeypatch.setattr(get_limiter(), "acquire_lock", lambda *a, **k: True)
    set_plan(db, alice, "pro")
    d = add_domain(alice)
    first = alice.post(f"/api/v1/domains/{d['id']}/scans").json()
    stub_scanner["keys"] = ["web.https.ok", "web.hsts.ok", "email.dmarc.missing", "web.csp.missing", "tls.cert_expiry.ok"]
    second = alice.post(f"/api/v1/domains/{d['id']}/scans").json()
    scan = alice.get(f"/api/v1/scans/{second['id']}").json()
    comp = scan["comparison"]
    assert comp["previous_score"] == 78 and comp["score_delta"] == 0
    assert [i["key"] for i in comp["new_issues"]] == ["web.csp.missing"]
    assert [i["key"] for i in comp["resolved_issues"]] == ["web.hsts.missing"]
    cmp = alice.get(f"/api/v1/scans/compare?a={first['id']}&b={second['id']}").json()
    assert any(row["changed"] for row in cmp["checks"])


def test_compare_requires_pro(alice):
    d = add_domain(alice)
    s = alice.post(f"/api/v1/domains/{d['id']}/scans").json()
    assert alice.get(f"/api/v1/scans/compare?a={s['id']}&b={s['id']}").status_code == 402


# ------------------------------------------------------------------ verification & monitoring
def test_verification_and_monitoring_rules(alice, db, monkeypatch):
    d = add_domain(alice)
    # Monitoring requires a paid plan and verification
    assert alice.patch(f"/api/v1/domains/{d['id']}", json={"monitoring_enabled": True}).status_code == 402
    set_plan(db, alice, "business")
    assert alice.patch(f"/api/v1/domains/{d['id']}", json={"monitoring_enabled": True}).status_code == 409

    from app.services import verification
    from app.services.verification import VerificationResult
    monkeypatch.setattr(verification, "verify_dns", lambda host, token: VerificationResult(False, "dns", "not found"))
    res = alice.post(f"/api/v1/domains/{d['id']}/verify", json={"method": "dns"}).json()
    assert res["verified"] is False
    monkeypatch.setattr(verification, "verify_dns", lambda host, token: VerificationResult(True, "dns", "ok"))
    res = alice.post(f"/api/v1/domains/{d['id']}/verify", json={"method": "dns"}).json()
    assert res["verified"] is True

    # Business plan: min interval 24h
    assert alice.patch(f"/api/v1/domains/{d['id']}", json={"monitoring_enabled": True, "monitoring_interval_hours": 6}).status_code == 402
    ok = alice.patch(f"/api/v1/domains/{d['id']}", json={"monitoring_enabled": True, "monitoring_interval_hours": 24})
    assert ok.status_code == 200 and ok.json()["next_scan_at"]
    # verified domains get the extended profile
    s = alice.post(f"/api/v1/domains/{d['id']}/scans").json()
    assert s["profile"] == "extended"


def test_scheduler_and_notifications(alice, db, stub_scanner, monkeypatch):
    import app.services.scans as scans_mod
    import app.worker.tasks as tasks

    org = set_plan(db, alice, "business")
    d = add_domain(alice)
    verify(db, d["id"])
    alice.patch(f"/api/v1/domains/{d['id']}", json={"monitoring_enabled": True, "monitoring_interval_hours": 24})
    alice.post(f"/api/v1/domains/{d['id']}/scans")  # baseline scan

    dom = db.get(Domain, uuid.UUID(d["id"]))
    dom.next_scan_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    stub_scanner["keys"] = ["web.https.unavailable", "email.dmarc.missing", "tls.cert_expiry.expiring_14"]
    stub_scanner["days_left"] = 5
    monkeypatch.setattr(tasks.run_scan_task, "delay", lambda scan_id: scans_mod.process_scan(scan_id))
    # The manual scan above still holds the per-target cooldown: the scheduler postpones instead of piling on.
    assert tasks.enqueue_due_scans_impl() == []
    db.expire_all()
    dom = db.get(Domain, uuid.UUID(d["id"]))
    assert dom.next_scan_at > datetime.now(UTC)
    from app.core.ratelimit import get_limiter
    get_limiter().reset()  # cooldown over
    dom.next_scan_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    queued = tasks.enqueue_due_scans_impl()
    assert len(queued) == 1
    db.expire_all()
    scan = db.get(Scan, uuid.UUID(queued[0]))
    assert scan.trigger == "scheduled" and scan.status == "completed"
    kinds = {n.kind for n in db.scalars(select(Notification).where(Notification.org_id == org.id)).all()}
    assert {"changes", "certificate"} <= kinds
    # SMTP is not configured in tests: e-mails are logged as skipped, never reported as sent
    statuses = {e.status for e in db.scalars(select(EmailLog)).all()}
    assert statuses == {"skipped_unconfigured"}
    alerts = alice.get("/api/v1/notifications").json()
    assert alerts and all(a["email_status"] == "smtp_not_configured" for a in alerts)
    # Not due again until the interval passes
    assert tasks.enqueue_due_scans_impl() == []


def test_unverified_or_free_domains_are_never_scheduled(alice, db):
    import app.worker.tasks as tasks
    d = add_domain(alice)
    dom = db.get(Domain, uuid.UUID(d["id"]))
    dom.monitoring_enabled = True
    dom.next_scan_at = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    assert tasks.enqueue_due_scans_impl() == []


# ------------------------------------------------------------------ billing
def test_manual_billing_flow(alice, admin, db):
    overview = alice.get("/api/v1/billing").json()
    assert overview["provider"]["code"] == "manual"
    assert alice.post("/api/v1/billing/checkout", json={"plan_code": "free"}).status_code == 422
    res = alice.post("/api/v1/billing/checkout", json={"plan_code": "business", "cycle": "yearly",
                                                        "company_name": "Nümunə MMC", "tax_id": "1234567890"})
    assert res.status_code == 200 and res.json()["kind"] == "invoice_request"
    req_id = res.json()["billing_request_id"]
    admin.get("/api/v1/me")
    pending = admin.get("/api/v1/admin/billing-requests?status=pending").json()
    assert [p["id"] for p in pending] == [req_id]
    assert admin.post(f"/api/v1/admin/billing-requests/{req_id}/approve", json={"invoice_number": "INV-1"}).status_code == 200
    me = alice.get("/api/v1/me").json()
    assert me["plan"]["code"] == "business" and me["organization"]["billing_cycle"] == "yearly"
    assert me["usage"]["domains_limit"] == 5


def test_lapsed_subscription_falls_back_to_free(alice, db):
    org = set_plan(db, alice, "pro")
    org.current_period_end = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    assert alice.get("/api/v1/me").json()["plan"]["code"] == "free"


# ------------------------------------------------------------------ admin
def test_admin_is_hidden_from_customers(alice, db):
    assert alice.get("/api/v1/admin/stats").status_code == 404
    assert db.scalar(select(AuditLog).where(AuditLog.action == "admin.access_denied")) is not None


def test_admin_endpoints(admin, alice):
    add_domain(alice)
    me = admin.get("/api/v1/me").json()
    assert me["user"]["is_platform_admin"] is True
    stats = admin.get("/api/v1/admin/stats").json()
    assert stats["users"] == 2 and stats["domains"] == 1
    orgs = admin.get("/api/v1/admin/organizations?q=alice").json()
    assert len(orgs) == 1 and orgs[0]["owner_email"] == "alice@example.az"
    res = admin.patch("/api/v1/admin/plans/business", json={"price_monthly": "35.00"})
    assert res.status_code == 200 and res.json()["price_monthly"] == "35.00"
    assert [p["price_monthly"] for p in admin.get("/api/v1/public/plans").json()][1] == "35.00"
    assert admin.get("/api/v1/admin/audit-logs?action=domain").json()
    assert admin.patch(f"/api/v1/admin/users/{orgs[0]['owner_id']}", json={"is_disabled": True}).status_code == 200
    assert alice.get("/api/v1/me").status_code == 403


# ------------------------------------------------------------------ public endpoints
def test_public_plans(client):
    plans = client.get("/api/v1/public/plans").json()
    assert [p["code"] for p in plans] == ["free", "business", "pro"]


def test_support_form_and_honeypot(client, db):
    from app.models import SupportTicket
    body = {"name": "Aysel", "email": "aysel@example.az", "subject": "Demo request", "message": "Please contact me about a demo."}
    assert client.post("/api/v1/public/support", json=body).status_code == 201
    assert client.post("/api/v1/public/support", json={**body, "website": "http://spam"}).status_code == 201
    assert len(db.scalars(select(SupportTicket)).all()) == 1


def test_public_check_validation_and_rate_limit(client, monkeypatch):
    import app.api.routes.public as public
    from app.scanner.email_checks import EmailScanOutput
    monkeypatch.setattr(public, "run_email_checks",
                        lambda *a, **k: EmailScanOutput([r("email.dmarc.missing", {"domain": "example.az"})],
                                                        {"spoofing_protection": "vulnerable"}))
    assert client.post("/api/v1/public/email-check", json={"domain": "127.0.0.1"}).status_code == 422
    ok = client.post("/api/v1/public/email-check?lang=az", json={"domain": "example.az"})
    assert ok.status_code == 200 and ok.json()["spoofing_label"] == "Saxtakarlığa açıqdır"
    codes = [client.post("/api/v1/public/email-check", json={"domain": "example.az"}).status_code for _ in range(20)]
    assert 429 in codes


def test_account_deletion(alice, db):
    add_domain(alice)
    assert alice.delete("/api/v1/me").status_code == 204
    assert db.scalars(select(Domain)).all() == []


def test_signup_metadata_seeds_profile_and_org(client):
    token = make_token(email="founder@bakery.az", user_metadata={
        "full_name": "  Leyla   Mammadova ", "company_name": "Baku Bakery LLC", "language": "az"})
    res = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["full_name"] == "Leyla Mammadova"
    assert body["user"]["language"] == "az"
    assert body["organization"]["name"] == "Baku Bakery LLC"


def test_signup_metadata_is_sanitised(client):
    token = make_token(email="x@shop.az", user_metadata={"full_name": ["not", "a string"], "company_name": "A" * 500,
                                                          "language": "fr"})
    body = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert body["user"]["full_name"] == ""
    assert body["user"]["language"] == "en"
    assert len(body["organization"]["name"]) == 120


def test_concurrent_first_requests_share_one_account(alice, db, monkeypatch):
    """Two first requests race to create the account: the loser must reuse the winner's user, not fail."""
    from starlette.requests import Request

    from app.api import deps
    from app.db.session import SessionLocal
    from app.models import User

    alice.get("/api/v1/me")  # the "winning" request already created the account
    session = SessionLocal()
    real_get = session.get
    calls = {"n": 0}

    def stale_get(model, ident, *a, **k):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_get(model, ident, *a, **k)  # first lookup ran before the winner committed

    monkeypatch.setattr(session, "get", stale_get)
    request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1), "method": "GET", "path": "/"})
    try:
        user = deps._bootstrap_user(session, alice.user_id, alice.email, request, {})
        assert user is not None and user.id == alice.user_id
    finally:
        session.close()
    orgs = db.scalars(select(Organization).where(Organization.name == "example.az")).all()
    assert len(orgs) <= 1
    assert db.get(User, alice.user_id) is not None
