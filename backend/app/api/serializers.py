"""Turn ORM objects into localised API payloads."""
from __future__ import annotations

from app.i18n import check_name, finding_text, labels
from app.models import Domain, Finding, Plan, Scan
from app.services import verification


def iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def plan_out(plan: Plan) -> dict:
    return {
        "code": plan.code,
        "name": plan.name,
        "description": plan.description,
        "currency": plan.currency,
        "price_monthly": str(plan.price_monthly),
        "price_yearly": str(plan.price_yearly),
        "max_domains": plan.max_domains,
        "manual_scans_per_month": plan.manual_scans_per_month,
        "monitoring_enabled": plan.monitoring_enabled,
        "min_monitoring_interval_hours": plan.min_monitoring_interval_hours,
        "email_notifications": plan.email_notifications,
        "report_level": plan.report_level,
        "history_comparison": plan.history_comparison,
        "history_retention_days": plan.history_retention_days,
        "priority_support": plan.priority_support,
        "features": plan.features or [],
    }


def domain_out(domain: Domain, latest: Scan | None = None, include_verification: bool = False) -> dict:
    out = {
        "id": str(domain.id),
        "hostname": domain.hostname,
        "label": domain.label,
        "verified": domain.verified_at is not None,
        "verified_at": iso(domain.verified_at),
        "verification_method": domain.verification_method,
        "monitoring_enabled": domain.monitoring_enabled,
        "monitoring_interval_hours": domain.monitoring_interval_hours,
        "next_scan_at": iso(domain.next_scan_at),
        "last_scan_at": iso(domain.last_scan_at),
        "last_score": domain.last_score,
        "dkim_selectors": domain.dkim_selectors or [],
        "created_at": iso(domain.created_at),
        "latest_scan": scan_brief(latest) if latest else None,
    }
    if include_verification:
        out["verification"] = verification.instructions(domain.hostname, domain.verification_token)
    return out


def scan_brief(scan: Scan) -> dict:
    return {
        "id": str(scan.id),
        "domain_id": str(scan.domain_id),
        "hostname": scan.hostname,
        "status": scan.status,
        "trigger": scan.trigger,
        "profile": scan.profile,
        "score": scan.score,
        "grade": scan.grade,
        "severity_counts": scan.severity_counts or {},
        "created_at": iso(scan.created_at),
        "started_at": iso(scan.started_at),
        "finished_at": iso(scan.finished_at),
        "error": scan.error,
        "score_delta": (scan.comparison or {}).get("score_delta"),
        "spoofing_protection": ((scan.summary or {}).get("email") or {}).get("spoofing_protection"),
    }


def finding_out(f: Finding, lang: str, detailed: bool = True) -> dict:
    text = finding_text(f.key, f.params, lang)
    lab = labels(lang)
    out = {
        "id": str(f.id),
        "key": f.key,
        "check": f.check,
        "check_name": check_name(f.check, lang),
        "category": f.category,
        "category_label": lab["category"].get(f.category, f.category),
        "status": f.status,
        "status_label": lab["status"][f.status],
        "severity": f.severity,
        "severity_label": lab["severity"][f.severity],
        "deduction": f.deduction,
        **text,
    }
    if detailed:
        out["evidence"] = f.evidence or {}
        out["params"] = f.params or {}
    return out


def localize_issue_list(items: list[dict], lang: str) -> list[dict]:
    lab = labels(lang)
    return [
        {**i, "title": finding_text(i["key"], {}, lang)["title"], "severity_label": lab["severity"].get(i.get("severity", "info"))}
        for i in items
    ]


def scan_out(scan: Scan, lang: str, plan: Plan, include_findings: bool = True) -> dict:
    out = scan_brief(scan)
    out["summary"] = scan.summary or {}
    out["score_breakdown"] = _localize_breakdown(scan.score_breakdown or {}, lang)
    comparison = dict(scan.comparison or {})
    if comparison:
        comparison["new_issues"] = localize_issue_list(comparison.get("new_issues", []), lang)
        comparison["resolved_issues"] = localize_issue_list(comparison.get("resolved_issues", []), lang)
    out["comparison"] = comparison if plan.report_level == "detailed" else None
    out["comparison_locked"] = plan.report_level != "detailed"
    out["previous_scan_id"] = str(scan.previous_scan_id) if scan.previous_scan_id else None
    if include_findings:
        out["findings"] = [finding_out(f, lang) for f in scan.findings]
    return out


def _localize_breakdown(breakdown: dict, lang: str) -> dict:
    if not breakdown:
        return breakdown
    b = dict(breakdown)
    lab = labels(lang)
    b["deductions"] = [
        {**d, "title": finding_text(d["key"], {}, lang)["title"], "severity_label": lab["severity"][d["severity"]],
         "category_label": lab["category"].get(d["category"], d["category"])}
        for d in breakdown.get("deductions", [])
    ]
    cats = {}
    for k, v in (breakdown.get("categories") or {}).items():
        cats[k] = {**v, "label": lab["category"].get(k, k)}
    b["categories"] = cats
    return b
