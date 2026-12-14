"""Aggregated dashboard for the organization."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import Context, get_context
from app.api.serializers import domain_out, iso, scan_brief
from app.i18n import finding_text, labels, normalize_lang
from app.models import Domain, Scan
from app.scoring.registry import SEVERITY_ORDER

router = APIRouter()


@router.get("/dashboard")
def dashboard(ctx: Context = Depends(get_context), lang: str | None = None, days: int = Query(90, ge=7, le=730)) -> dict:
    lang = normalize_lang(lang or ctx.user.language)
    lab = labels(lang)
    db = ctx.db
    domains = db.scalars(select(Domain).where(Domain.org_id == ctx.org.id).order_by(Domain.created_at)).all()

    latest_by_domain: dict = {}
    for d in domains:
        latest_by_domain[d.id] = db.scalar(
            select(Scan).options(selectinload(Scan.findings))
            .where(Scan.domain_id == d.id, Scan.org_id == ctx.org.id, Scan.status == "completed")
            .order_by(Scan.created_at.desc()).limit(1)
        )
    completed = [s for s in latest_by_domain.values() if s is not None]
    scores = [s.score for s in completed if s.score is not None]
    overall = round(sum(scores) / len(scores)) if scores else None

    open_counts = {k: 0 for k in SEVERITY_ORDER}
    actions = []
    for d in domains:
        s = latest_by_domain.get(d.id)
        if not s:
            continue
        for k, v in (s.severity_counts or {}).items():
            open_counts[k] = open_counts.get(k, 0) + v
        for f in s.findings:
            if f.status == "fail":
                text = finding_text(f.key, f.params, lang)
                actions.append({
                    "domain_id": str(d.id), "hostname": d.hostname, "scan_id": str(s.id), "key": f.key,
                    "severity": f.severity, "severity_label": lab["severity"][f.severity], "deduction": f.deduction,
                    "title": text["title"], "recommendation": text["recommendation"], "category": f.category,
                })
    actions.sort(key=lambda a: (SEVERITY_ORDER[a["severity"]], -a["deduction"], a["hostname"]))

    since = datetime.now(UTC) - timedelta(days=days)
    history_rows = db.execute(
        select(Scan.domain_id, Scan.hostname, Scan.score, Scan.finished_at)
        .where(Scan.org_id == ctx.org.id, Scan.status == "completed", Scan.finished_at >= since)
        .order_by(Scan.finished_at)
    ).all()
    recent = db.scalars(select(Scan).where(Scan.org_id == ctx.org.id).order_by(Scan.created_at.desc()).limit(8)).all()

    return {
        "overall_score": overall,
        "domains_total": len(domains),
        "domains_verified": sum(1 for d in domains if d.verified_at),
        "domains_monitored": sum(1 for d in domains if d.monitoring_enabled),
        "open_issues": open_counts,
        "domains": [domain_out(d, latest_by_domain.get(d.id)) for d in domains],
        "recent_scans": [scan_brief(s) for s in recent],
        "score_history": [{"domain_id": str(r[0]), "hostname": r[1], "score": r[2], "date": iso(r[3])} for r in history_rows],
        "recommended_actions": actions[:8],
        "monitoring": [{
            "domain_id": str(d.id), "hostname": d.hostname, "enabled": d.monitoring_enabled, "verified": d.verified_at is not None,
            "interval_hours": d.monitoring_interval_hours, "next_scan_at": iso(d.next_scan_at), "last_scan_at": iso(d.last_scan_at),
        } for d in domains],
        "plan": {"code": ctx.plan.code, "name": ctx.plan.name, "monitoring_enabled": ctx.plan.monitoring_enabled},
    }
