"""Operational CLI.

    python -m scripts.manage make-admin user@example.com
    python -m scripts.manage scan example.az [--extended]       # run a scan locally and print results
    python -m scripts.manage test-email you@example.com          # verify SMTP settings
    python -m scripts.manage enqueue-due                         # run the monitoring scheduler once
"""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select


def make_admin(email: str) -> int:
    from app.db.session import session_scope
    from app.models import User

    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            print("User not found. The user must sign in once before being promoted.", file=sys.stderr)
            return 1
        user.is_platform_admin = True
    print(f"{email} is now a platform administrator.")
    return 0


def scan(hostname: str, extended: bool) -> int:
    from app.i18n import finding_text
    from app.scanner.orchestrator import execute_scan

    outcome = execute_scan(hostname, extended=extended)
    print(f"{outcome.hostname}: score {outcome.score.score}/100 (grade {outcome.score.grade}) in {outcome.duration_seconds}s")
    for f in outcome.findings:
        mark = {"pass": "PASS", "fail": f"FAIL/{f.severity}", "info": "INFO", "not_assessed": "N/A"}[f.status]
        print(f"  [{mark:>13}] -{f.deduction:<2} {finding_text(f.key, f.params)['title']}")
    print(json.dumps(outcome.score.breakdown["categories"], indent=2))
    return 0


def test_email(to: str) -> int:
    from app.db.session import session_scope
    from app.services.mailer import render_html, send_email

    with session_scope() as db:
        status = send_email(db, to=to, subject="CyberGuard SMTP test", text="SMTP is configured correctly.",
                            html_body=render_html("SMTP test", ["SMTP is configured correctly."]), template="smtp.test")
    print(f"Result: {status}")
    return 0 if status == "sent" else 1


def enqueue_due() -> int:
    from app.worker.tasks import enqueue_due_scans_impl

    print(enqueue_due_scans_impl())
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="manage")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("make-admin")
    p.add_argument("email")
    p = sub.add_parser("scan")
    p.add_argument("hostname")
    p.add_argument("--extended", action="store_true", help="only for domains you own")
    p = sub.add_parser("test-email")
    p.add_argument("to")
    sub.add_parser("enqueue-due")
    args = parser.parse_args()
    if args.cmd == "make-admin":
        return make_admin(args.email)
    if args.cmd == "scan":
        return scan(args.hostname, args.extended)
    if args.cmd == "test-email":
        return test_email(args.to)
    return enqueue_due()


if __name__ == "__main__":
    raise SystemExit(main())
