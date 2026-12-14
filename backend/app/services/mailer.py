"""Transactional e-mail over SMTP. Every attempt is recorded in ``email_log``.

If SMTP is not configured the message is NOT sent and is logged with status
``skipped_unconfigured`` — the product never pretends an e-mail went out.
"""
from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import EmailLog

logger = logging.getLogger(__name__)


def render_html(title: str, paragraphs: list[str], button: tuple[str, str] | None = None, footer: str = "") -> str:
    parts = [
        '<div style="background:#0b1220;padding:32px 0;font-family:Segoe UI,Arial,sans-serif">',
        '<div style="max-width:560px;margin:0 auto;background:#111a2e;border:1px solid #1f2a44;border-radius:10px;padding:28px;color:#d7deea">',
        '<div style="font-weight:700;font-size:16px;color:#ffffff;margin-bottom:18px">&#9670; CyberGuard</div>',
        f'<h1 style="font-size:18px;color:#ffffff;margin:0 0 14px">{html.escape(title)}</h1>',
    ]
    for p in paragraphs:
        parts.append(f'<p style="font-size:14px;line-height:1.6;margin:0 0 12px;white-space:pre-line">{html.escape(p)}</p>')
    if button:
        label, url = button
        parts.append(
            f'<p style="margin:22px 0"><a href="{html.escape(url, quote=True)}" '
            'style="background:#3b82f6;color:#fff;text-decoration:none;padding:10px 18px;border-radius:6px;font-size:14px">'
            f"{html.escape(label)}</a></p>"
        )
    if footer:
        parts.append(f'<p style="font-size:12px;color:#7c8aa5;margin-top:24px">{html.escape(footer)}</p>')
    parts.append("</div></div>")
    return "".join(parts)


def send_email(
    db: Session,
    *,
    to: str,
    subject: str,
    text: str,
    html_body: str | None = None,
    template: str,
    org_id=None,
) -> str:
    settings = get_settings()
    subject = subject.replace("\r", " ").replace("\n", " ")[:250]
    if not settings.smtp_configured:
        db.add(EmailLog(org_id=org_id, recipient=to, subject=subject, template=template,
                        status="skipped_unconfigured", error="SMTP is not configured"))
        logger.info("email skipped: smtp not configured", extra={"fields": {"template": template}})
        return "skipped_unconfigured"
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=settings.smtp_from.split("@")[-1].strip("> ") or None)
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    status, error = "sent", None
    try:
        context = ssl.create_default_context()
        if settings.smtp_ssl:
            server: smtplib.SMTP = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=context)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with server:
            if settings.smtp_starttls and not settings.smtp_ssl:
                server.starttls(context=context)
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
    except Exception as exc:  # noqa: BLE001
        status, error = "failed", f"{type(exc).__name__}: {str(exc)[:300]}"
        logger.warning("email send failed", extra={"fields": {"template": template, "error": type(exc).__name__}})
    db.add(EmailLog(org_id=org_id, recipient=to, subject=subject, template=template, status=status, error=error))
    return status
