"""Alerting after each completed scan: new serious issues, score drops, certificate expiry.

In-app alerts are recorded for every plan. E-mails are sent only when the organization's plan
includes e-mail notifications, the organization enabled that alert type and the member has
not opted out. Certificate alerts are de-duplicated per certificate and threshold.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.i18n import email_strings, finding_text, labels
from app.models import Domain, Membership, Notification, Organization, Scan, User
from app.services.mailer import render_html, send_email
from app.services.plans import effective_plan


def _recipients(db: Session, org_id) -> list[User]:
    rows = db.scalars(
        select(User).join(Membership, Membership.user_id == User.id).where(
            Membership.org_id == org_id, User.email_notifications.is_(True), User.is_disabled.is_(False)
        )
    ).all()
    return list(rows)


def _already_sent(db: Session, dedupe_key: str) -> bool:
    return db.scalar(select(Notification.id).where(Notification.dedupe_key == dedupe_key).limit(1)) is not None


def _deliver(db: Session, org: Organization, notification: Notification, build) -> None:
    plan = effective_plan(db, org)
    if not plan.email_notifications:
        notification.email_status = "plan_excludes_email"
        return
    statuses = []
    for user in _recipients(db, org.id):
        subject, paragraphs, url = build(user.language)
        s = email_strings(user.language)
        text = "\n\n".join([*paragraphs, f"{s['view']}: {url}", s["footer"]])
        html_body = render_html(subject, paragraphs, (s["view"], url), s["footer"])
        statuses.append(send_email(db, to=user.email, subject=subject, text=text, html_body=html_body,
                                   template=f"alert.{notification.kind}", org_id=org.id))
    if not statuses:
        notification.email_status = "no_recipients"
    elif all(st == "sent" for st in statuses):
        notification.email_status = "sent"
    elif all(st == "skipped_unconfigured" for st in statuses):
        notification.email_status = "smtp_not_configured"
    else:
        notification.email_status = "partial_failure" if "sent" in statuses else "failed"


def process_scan_notifications(db: Session, scan: Scan, domain: Domain, org: Organization) -> list[Notification]:
    settings = get_settings()
    created: list[Notification] = []
    comparison = scan.comparison or {}
    scan_url = f"{settings.frontend_url}/scans/{scan.id}"

    # ---- changes since previous scan
    if comparison.get("previous_score") is not None:
        serious = [i for i in comparison.get("new_issues", []) if i["severity"] in ("critical", "high")]
        delta = comparison.get("score_delta") or 0
        dropped = delta <= -abs(org.score_drop_threshold)
        if (serious and org.notify_new_critical) or (dropped and org.notify_score_drop):
            new_issues = comparison.get("new_issues", [])
            resolved = comparison.get("resolved_issues", [])
            n = Notification(
                org_id=org.id, domain_id=domain.id, scan_id=scan.id, kind="changes",
                dedupe_key=f"changes:{scan.id}",
                title=f"{domain.hostname}: score {scan.score} ({'+' if delta > 0 else ''}{delta}), {len(serious)} new serious issue(s)",
                details={"score": scan.score, "delta": delta, "new_issues": new_issues, "resolved_issues": resolved},
            )
            db.add(n)
            created.append(n)

            def build(lang: str, _new=new_issues, _res=resolved, _delta=delta):
                s = email_strings(lang)
                sev = labels(lang)["severity"]
                paras = [s["alert_intro"].format(domain=domain.hostname),
                         s["score_line"].format(score=scan.score, previous=comparison.get("previous_score"))]
                if _new:
                    paras.append(s["new_issues"] + "\n" + "\n".join(
                        f"• [{sev[i['severity']]}] {finding_text(i['key'], {}, lang)['title']}" for i in _new[:10]))
                if _res:
                    paras.append(s["resolved"] + "\n" + "\n".join(
                        f"• {finding_text(i['key'], {}, lang)['title']}" for i in _res[:10]))
                return s["alert_subject"].format(domain=domain.hostname), paras, scan_url

            _deliver(db, org, n, build)

    # ---- certificate expiry
    cert = ((scan.summary or {}).get("tls") or {}).get("certificate") or {}
    days_left = cert.get("days_left")
    if org.notify_cert_expiry and isinstance(days_left, int) and days_left <= settings.cert_expiry_alert_days:
        bucket = "expired" if days_left < 0 else ("7" if days_left <= 7 else "14")
        key = f"cert:{domain.id}:{cert.get('serial')}:{bucket}"
        if not _already_sent(db, key):
            n = Notification(
                org_id=org.id, domain_id=domain.id, scan_id=scan.id, kind="certificate", dedupe_key=key,
                title=f"{domain.hostname}: TLS certificate {'expired' if days_left < 0 else f'expires in {days_left} days'}",
                details={"days_left": days_left, "not_after": cert.get("not_after")},
            )
            db.add(n)
            created.append(n)

            def build_cert(lang: str):
                s = email_strings(lang)
                date = (cert.get("not_after") or "")[:10]
                return (s["cert_subject"].format(domain=domain.hostname, days=max(days_left, 0)),
                        [s["cert_body"].format(domain=domain.hostname, date=date)], scan_url)

            _deliver(db, org, n, build_cert)

    # ---- optional completion notice for scheduled scans
    if org.notify_scan_completed and scan.trigger == "scheduled":
        n = Notification(org_id=org.id, domain_id=domain.id, scan_id=scan.id, kind="completed",
                         dedupe_key=f"completed:{scan.id}", title=f"{domain.hostname}: assessment completed ({scan.score}/100)",
                         details={"score": scan.score})
        db.add(n)
        created.append(n)

        def build_done(lang: str):
            s = email_strings(lang)
            return (s["completed_subject"].format(domain=domain.hostname, score=scan.score),
                    [s["completed_body"].format(domain=domain.hostname, score=scan.score, grade=scan.grade)], scan_url)

        _deliver(db, org, n, build_done)
    return created
