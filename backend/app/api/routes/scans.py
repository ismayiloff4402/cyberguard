"""Scan results, finding details, comparisons and PDF reports."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import Context, get_context
from app.api.serializers import finding_out, scan_brief, scan_out
from app.i18n import check_name, finding_text, labels, normalize_lang
from app.models import Domain, Finding, Scan
from app.reports.pdf import build_report
from app.services.audit import audit
from app.services.comparison import compare_findings
from app.services.usage import record_usage

router = APIRouter(prefix="/scans")


def get_owned_scan(ctx: Context, scan_id: uuid.UUID, with_findings: bool = True) -> Scan:
    q = select(Scan).where(Scan.id == scan_id, Scan.org_id == ctx.org.id)
    if with_findings:
        q = q.options(selectinload(Scan.findings))
    scan = ctx.db.scalar(q)
    if scan is None:
        raise HTTPException(404, "Scan not found")
    return scan


def resolve_lang(ctx: Context, lang: str | None) -> str:
    return normalize_lang(lang or ctx.user.language)


@router.get("")
def list_scans(ctx: Context = Depends(get_context), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
               domain_id: uuid.UUID | None = None, status: str | None = Query(None, pattern="^(queued|running|completed|failed)$")) -> dict:
    q = select(Scan).where(Scan.org_id == ctx.org.id)
    if domain_id:
        q = q.where(Scan.domain_id == domain_id)
    if status:
        q = q.where(Scan.status == status)
    scans = ctx.db.scalars(q.order_by(Scan.created_at.desc()).offset(offset).limit(limit + 1)).all()
    return {"items": [scan_brief(s) for s in scans[:limit]], "has_more": len(scans) > limit}


@router.get("/compare")
def compare_scans(a: uuid.UUID, b: uuid.UUID, ctx: Context = Depends(get_context), lang: str | None = None) -> dict:
    if not ctx.plan.history_comparison:
        raise HTTPException(402, "Comparing any two assessments is available on the Pro plan.")
    lang = resolve_lang(ctx, lang)
    first, second = get_owned_scan(ctx, a), get_owned_scan(ctx, b)
    if first.domain_id != second.domain_id:
        raise HTTPException(422, "Both assessments must belong to the same domain.")
    if first.status != "completed" or second.status != "completed":
        raise HTTPException(409, "Both assessments must be completed.")
    older, newer = sorted((first, second), key=lambda s: s.created_at)
    result = compare_findings(older.findings, newer.findings, older.score, newer.score)
    lab = labels(lang)
    old_by_check = {f.check: f for f in older.findings}
    new_by_check = {f.check: f for f in newer.findings}
    rows = []
    for check in dict.fromkeys([*old_by_check, *new_by_check]):
        o, n = old_by_check.get(check), new_by_check.get(check)
        rows.append({
            "check": check, "check_name": check_name(check, lang),
            "category": (n or o).category,
            "before": {"status": o.status, "severity": o.severity, "title": finding_text(o.key, o.params, lang)["title"],
                       "status_label": lab["status"][o.status]} if o else None,
            "after": {"status": n.status, "severity": n.severity, "title": finding_text(n.key, n.params, lang)["title"],
                      "status_label": lab["status"][n.status]} if n else None,
            "changed": (o.key if o else None) != (n.key if n else None),
        })
    for k in ("new_issues", "resolved_issues"):
        result[k] = [{**i, "title": finding_text(i["key"], {}, lang)["title"], "severity_label": lab["severity"][i["severity"]]}
                     for i in result[k]]
    return {"older": scan_brief(older), "newer": scan_brief(newer), "summary": result, "checks": rows}


@router.get("/{scan_id}")
def get_scan(scan_id: uuid.UUID, ctx: Context = Depends(get_context), lang: str | None = None) -> dict:
    scan = get_owned_scan(ctx, scan_id)
    out = scan_out(scan, resolve_lang(ctx, lang), ctx.plan)
    domain = ctx.db.get(Domain, scan.domain_id)
    out["domain"] = {"id": str(domain.id), "hostname": domain.hostname, "verified": domain.verified_at is not None} if domain else None
    return out


@router.get("/{scan_id}/findings/{key}")
def get_finding(scan_id: uuid.UUID, key: str, ctx: Context = Depends(get_context), lang: str | None = None) -> dict:
    if len(key) > 64:
        raise HTTPException(404, "Finding not found")
    lang = resolve_lang(ctx, lang)
    scan = get_owned_scan(ctx, scan_id)
    finding = next((f for f in scan.findings if f.key == key), None)
    if finding is None:
        raise HTTPException(404, "Finding not found")
    # History of this check across this domain's recent scans
    rows = ctx.db.execute(
        select(Finding.key, Finding.status, Finding.severity, Scan.id, Scan.created_at)
        .join(Scan, Scan.id == Finding.scan_id)
        .where(Scan.domain_id == scan.domain_id, Scan.org_id == ctx.org.id, Finding.check == finding.check)
        .order_by(Scan.created_at.desc()).limit(20)
    ).all()
    lab = labels(lang)
    related = [finding_out(f, lang, detailed=False) for f in scan.findings if f.check == finding.check and f.key != key]
    return {
        "scan": scan_brief(scan),
        "finding": finding_out(finding, lang),
        "related": related,
        "history": [{"key": r[0], "status": r[1], "status_label": lab["status"][r[1]], "severity": r[2],
                     "title": finding_text(r[0], {}, lang)["title"], "scan_id": str(r[3]), "date": r[4].isoformat()} for r in rows],
    }


@router.get("/{scan_id}/report.pdf")
def download_report(scan_id: uuid.UUID, request: Request, ctx: Context = Depends(get_context),
                    lang: str = Query("en", pattern="^(en|az)$")) -> Response:
    scan = get_owned_scan(ctx, scan_id)
    if scan.status != "completed":
        raise HTTPException(409, "The report is available once the assessment has completed.")
    previous = None
    if scan.previous_scan_id and ctx.plan.report_level == "detailed":
        previous = ctx.db.scalar(select(Scan).where(Scan.id == scan.previous_scan_id, Scan.org_id == ctx.org.id))
    pdf = build_report(scan, lang=lang, detailed=ctx.plan.report_level == "detailed", previous=previous,
                       organization=ctx.org.name)
    record_usage(ctx.db, "report.downloaded", org_id=ctx.org.id, user_id=ctx.user.id, details={"lang": lang})
    audit(ctx.db, "report.downloaded", request=request, org_id=ctx.org.id, user_id=ctx.user.id, actor_email=ctx.user.email,
          target_type="scan", target_id=scan.id, details={"lang": lang})
    ctx.db.commit()
    stamp = (scan.finished_at or scan.created_at).strftime("%Y%m%d")
    filename = f"cyberguard-{scan.hostname}-{stamp}-{lang}.pdf"
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})
