"""Professional PDF security reports (English / Azerbaijani) built with ReportLab.

DejaVu fonts are bundled because the standard PDF fonts cannot render Azerbaijani letters
such as "ə".
"""
from __future__ import annotations

import io
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.i18n import check_name, finding_text, labels, report_strings
from app.models import Scan

FONT_DIR = Path(__file__).parent / "fonts"
_FONTS_READY = False

NAVY = colors.HexColor("#0B1220")
CHARCOAL = colors.HexColor("#1F2937")
ACCENT = colors.HexColor("#3B82F6")
MUTED = colors.HexColor("#64748B")
LINE = colors.HexColor("#E2E8F0")
SOFT = colors.HexColor("#F5F7FA")
PASS = colors.HexColor("#16A34A")
SEVERITY_COLORS = {
    "critical": colors.HexColor("#DC2626"),
    "high": colors.HexColor("#EA580C"),
    "medium": colors.HexColor("#D97706"),
    "low": colors.HexColor("#2563EB"),
    "info": colors.HexColor("#64748B"),
}


def score_color(score: int | None):
    if score is None:
        return MUTED
    if score >= 90:
        return PASS
    if score >= 75:
        return colors.HexColor("#65A30D")
    if score >= 50:
        return colors.HexColor("#D97706")
    return colors.HexColor("#DC2626")


def _register_fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    pdfmetrics.registerFont(TTFont("CG", str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("CG-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("CG-Mono", str(FONT_DIR / "DejaVuSansMono.ttf")))
    pdfmetrics.registerFontFamily("CG", normal="CG", bold="CG-Bold", italic="CG", boldItalic="CG-Bold")
    _FONTS_READY = True


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName="CG", fontSize=9.2, leading=13.2, textColor=CHARCOAL, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=MUTED),
        "h1": ParagraphStyle("h1", parent=base, fontName="CG-Bold", fontSize=20, leading=25, textColor=NAVY),
        "h2": ParagraphStyle("h2", parent=base, fontName="CG-Bold", fontSize=13, leading=17, textColor=NAVY,
                             spaceBefore=10, spaceAfter=6),
        "h3": ParagraphStyle("h3", parent=base, fontName="CG-Bold", fontSize=10.5, leading=14, textColor=NAVY),
        "label": ParagraphStyle("label", parent=base, fontName="CG-Bold", fontSize=8.2, leading=11, textColor=MUTED),
        "mono": ParagraphStyle("mono", parent=base, fontName="CG-Mono", fontSize=7.4, leading=10, textColor=CHARCOAL),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.6, leading=11.5),
        "cellb": ParagraphStyle("cellb", parent=base, fontName="CG-Bold", fontSize=8.6, leading=11.5),
    }


_CODE_RE = re.compile(r"`([^`]+)`")


def rich(text: str | None) -> str:
    """Escape for ReportLab markup and render `code` spans in monospace."""
    if not text:
        return ""
    parts = []
    last = 0
    for m in _CODE_RE.finditer(text):
        parts.append(escape(text[last:m.start()]))
        parts.append(f'<font name="CG-Mono" size="8" color="#0F3D8C">{escape(m.group(1))}</font>')
        last = m.end()
    parts.append(escape(text[last:]))
    return "".join(parts).replace("\n", "<br/>")


class ScoreGauge(Flowable):
    def __init__(self, score: int | None, grade: str | None, caption: str, size: float = 44 * mm):
        super().__init__()
        self.score, self.grade, self.caption, self.size = score, grade, caption, size
        self.width = self.height = size

    def draw(self) -> None:
        c = self.canv
        s = self.size
        r = s / 2 - 5
        cx = cy = s / 2
        c.setLineWidth(9)
        c.setStrokeColor(colors.HexColor("#E5E9F0"))
        c.circle(cx, cy, r, stroke=1, fill=0)
        if self.score:
            c.setStrokeColor(score_color(self.score))
            c.setLineCap(1)
            c.arc(cx - r, cy - r, cx + r, cy + r, startAng=90, extent=-3.6 * self.score)
        c.setFillColor(NAVY)
        c.setFont("CG-Bold", 26)
        c.drawCentredString(cx, cy + 1, "—" if self.score is None else str(self.score))
        c.setFont("CG", 8)
        c.setFillColor(MUTED)
        c.drawCentredString(cx, cy - 12, f"/ 100 · {self.caption} {self.grade or '-'}")


class SeverityChip(Flowable):
    def __init__(self, text: str, color, width: float = 22 * mm):
        super().__init__()
        self.text, self.color, self.width, self.height = text, color, width, 5.2 * mm

    def draw(self) -> None:
        c = self.canv
        c.setFillColor(self.color)
        c.roundRect(0, 0, self.width, self.height, 1.4 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("CG-Bold", 7.2)
        c.drawCentredString(self.width / 2, 1.6 * mm, self.text.upper())


def _fmt_dt(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    dt = dt.astimezone(UTC)
    baku = dt.astimezone(ZoneInfo("Asia/Baku"))
    return f"{dt:%Y-%m-%d %H:%M} UTC ({baku:%H:%M} Baku)"


def _evidence_text(evidence: dict, limit: int = 700) -> str:
    if not evidence:
        return ""
    lines = []
    for k, v in evidence.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False, default=str)
        lines.append(f"{k}: {v}")
    text = "\n".join(lines)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _table(data, col_widths, header=True, zebra=True) -> Table:
    t = Table(data, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [
        ("FONT", (0, 0), (-1, -1), "CG", 8.6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                  ("FONT", (0, 0), (-1, 0), "CG-Bold", 8.2)]
    if zebra:
        for i in range(1 if header else 0, len(data)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), SOFT))
    t.setStyle(TableStyle(style))
    return t


def build_report(scan: Scan, *, lang: str = "en", detailed: bool = True, previous: Scan | None = None,
                 organization: str | None = None) -> bytes:
    _register_fonts()
    S = report_strings(lang)
    L = labels(lang)
    st = _styles()
    buf = io.BytesIO()
    generated = datetime.now(UTC)

    def on_page(canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, h - 14 * mm, w, 14 * mm, stroke=0, fill=1)
        canvas.setFillColor(ACCENT)
        canvas.rect(0, h - 14.6 * mm, w, 0.6 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("CG-Bold", 10.5)
        canvas.drawString(16 * mm, h - 9 * mm, "◆ CyberGuard")
        canvas.setFont("CG", 8.5)
        canvas.drawRightString(w - 16 * mm, h - 9 * mm, f"{S['title']} · {scan.hostname}")
        canvas.setFillColor(MUTED)
        canvas.setFont("CG", 7.5)
        canvas.drawString(16 * mm, 10 * mm, f"{S['generated_by']} · {generated:%Y-%m-%d %H:%M} UTC")
        canvas.drawRightString(w - 16 * mm, 10 * mm, f"{S['page']} {doc.page}")
        canvas.restoreState()

    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=22 * mm,
                          bottomMargin=18 * mm, title=f"{S['title']} — {scan.hostname}", author="CyberGuard",
                          subject=S["subtitle"])
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=on_page)])
    W = doc.width
    story: list = []

    # ------------------------------------------------------------------ cover / header
    story.append(Paragraph(escape(S["title"]), st["h1"]))
    story.append(Paragraph(escape(S["subtitle"]), st["small"]))
    story.append(Spacer(1, 6 * mm))
    meta = [
        [Paragraph(S["domain"], st["label"]), Paragraph(f"<b>{escape(scan.hostname)}</b>", st["base"])],
        [Paragraph(S["assessed_at"], st["label"]), Paragraph(_fmt_dt(scan.finished_at or scan.created_at), st["base"])],
        [Paragraph(S["profile"], st["label"]),
         Paragraph(S["profile_extended"] if scan.profile == "extended" else S["profile_baseline"], st["base"])],
        [Paragraph(S["scan_id"], st["label"]), Paragraph(f'<font name="CG-Mono" size="7.5">{scan.id}</font>', st["base"])],
    ]
    if organization:
        meta.insert(0, [Paragraph("Organization" if lang == "en" else "Təşkilat", st["label"]),
                        Paragraph(escape(organization), st["base"])])
    meta_t = Table(meta, colWidths=[32 * mm, W - 32 * mm - 50 * mm])
    meta_t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    gauge = ScoreGauge(scan.score, scan.grade, S["grade"])
    top = Table([[meta_t, gauge]], colWidths=[W - 50 * mm, 50 * mm])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(top)
    story.append(Spacer(1, 5 * mm))

    # ------------------------------------------------------------------ executive summary
    counts = scan.severity_counts or {}
    issues = sum(counts.get(k, 0) for k in ("critical", "high", "medium", "low"))
    summary_text = S["summary_text"].format(
        domain=scan.hostname, date=(scan.finished_at or scan.created_at).strftime("%Y-%m-%d"), score=scan.score,
        grade=scan.grade, issues=issues, critical=counts.get("critical", 0), high=counts.get("high", 0),
        medium=counts.get("medium", 0), low=counts.get("low", 0),
    )
    story.append(Paragraph(escape(S["executive_summary"]), st["h2"]))
    story.append(Paragraph(escape(summary_text), st["base"]))
    verdict = ((scan.summary or {}).get("email") or {}).get("spoofing_protection")
    if verdict:
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(escape(S["spoofing_line"].format(verdict=L["spoofing"].get(verdict, verdict))), st["base"]))
    story.append(Spacer(1, 3 * mm))

    chips = [[SeverityChip(f"{L['severity'][k]}: {counts.get(k, 0)}", SEVERITY_COLORS[k], width=(W - 8 * mm) / 4)
              for k in ("critical", "high", "medium", "low")]]
    chip_t = Table(chips, colWidths=[(W) / 4] * 4)
    chip_t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(chip_t)

    # ------------------------------------------------------------------ category scores
    cats = (scan.score_breakdown or {}).get("categories", {})
    story.append(Paragraph(escape(S["category_scores"]), st["h2"]))
    rows = [[S["area"], S["score"], S["issues"], S["passed"], S["not_assessed"]]]
    for key in ("web", "tls", "email", "dns"):
        c = cats.get(key)
        if not c:
            continue
        score_txt = f"{c['score']}/100" if c.get("assessed") else "—"
        rows.append([L["category"][key], score_txt, str(c.get("failed", 0)), str(c.get("passed", 0)), str(c.get("not_assessed", 0))])
    story.append(_table(rows, [W * 0.4, W * 0.15, W * 0.15, W * 0.15, W * 0.15]))

    # ------------------------------------------------------------------ certificate
    cert = ((scan.summary or {}).get("tls") or {}).get("certificate")
    protocols = (((scan.summary or {}).get("tls") or {}).get("protocols") or {}).get("supported")
    if cert:
        story.append(Paragraph(escape(S["certificate"]), st["h2"]))
        crow = [
            [S["issuer"], cert.get("issuer") or "-"],
            [S["valid_until"], f"{(cert.get('not_after') or '')[:10]} ({cert.get('days_left')} {S['days_left']})"],
            ["SAN", ", ".join(cert.get("san", [])[:8]) + (" …" if cert.get("san_count", 0) > 8 else "")],
            ["Key", f"{cert.get('key_type')} {cert.get('key_bits') or ''}"],
        ]
        if protocols:
            crow.append([S["protocols"], ", ".join(protocols)])
        story.append(_table([[Paragraph(escape(a), st["cellb"]), Paragraph(escape(str(b)), st["cell"])] for a, b in crow],
                            [W * 0.25, W * 0.75], header=False))

    # ------------------------------------------------------------------ scoring explanation
    story.append(CondPageBreak(60 * mm))
    story.append(Paragraph(escape(S["how_calculated"]), st["h2"]))
    story.append(Paragraph(escape(S["how_calculated_text"]), st["base"]))
    story.append(Spacer(1, 3 * mm))
    deductions = (scan.score_breakdown or {}).get("deductions", [])
    if deductions:
        drows = [[S["finding"], S["severity"], S["points"]]]
        for d in deductions:
            drows.append([Paragraph(escape(finding_text(d["key"], {}, lang)["title"]), st["cell"]),
                          L["severity"][d["severity"]], f"−{d['points']}"])
        drows.append([Paragraph(f"<b>{escape(S['total'])}</b>", st["cell"]), "",
                      f"−{sum(d['points'] for d in deductions)}  →  {scan.score}/100"])
        story.append(_table(drows, [W * 0.62, W * 0.16, W * 0.22]))
    else:
        story.append(Paragraph(escape(S["no_deductions"]), st["base"]))

    # ------------------------------------------------------------------ comparison
    if detailed:
        story.append(CondPageBreak(50 * mm))
        story.append(Paragraph(escape(S["comparison"]), st["h2"]))
        comp = scan.comparison or {}
        if previous is None or comp.get("previous_score") is None:
            story.append(Paragraph(escape(S["no_previous"]), st["base"]))
        else:
            delta = comp.get("score_delta") or 0
            arrow = "▲" if delta > 0 else ("▼" if delta < 0 else "=")
            crows = [
                [S["previous_scan"], f"{_fmt_dt(previous.finished_at or previous.created_at)} — {previous.score}/100"],
                [S["score_change"], f"{arrow} {'+' if delta > 0 else ''}{delta}  ({previous.score} → {scan.score})"],
                [S["new_issues"], "\n".join(f"[{L['severity'][i['severity']]}] {finding_text(i['key'], {}, lang)['title']}"
                                            for i in comp.get("new_issues", [])) or S["none"]],
                [S["resolved_issues"], "\n".join(finding_text(i["key"], {}, lang)["title"]
                                                 for i in comp.get("resolved_issues", [])) or S["none"]],
            ]
            story.append(_table([[Paragraph(escape(a), st["cellb"]), Paragraph(rich(b), st["cell"])] for a, b in crows],
                                [W * 0.25, W * 0.75], header=False))

    # ------------------------------------------------------------------ findings
    findings = list(scan.findings)
    fails = [f for f in findings if f.status == "fail"]
    story.append(CondPageBreak(40 * mm))
    story.append(Paragraph(escape(S["findings"]), st["h2"]))
    if not fails:
        story.append(Paragraph(escape(S["no_deductions"]), st["base"]))
    for f in fails:
        text = finding_text(f.key, f.params, lang)
        head = Table([[SeverityChip(L["severity"][f.severity], SEVERITY_COLORS[f.severity]),
                       Paragraph(f"<b>{escape(text['title'])}</b>", st["h3"]),
                       Paragraph(f"−{f.deduction}", st["small"])]],
                     colWidths=[25 * mm, W - 25 * mm - 14 * mm, 14 * mm])
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        body = [
            [Paragraph(escape(S["what_it_means"]), st["label"]), Paragraph(rich(text["description"]), st["base"])],
        ]
        if text["impact"]:
            body.append([Paragraph(escape(S["impact"]), st["label"]), Paragraph(rich(text["impact"]), st["base"])])
        if text["recommendation"]:
            body.append([Paragraph(escape(S["how_to_fix"]), st["label"]), Paragraph(rich(text["recommendation"]), st["base"])])
        if detailed and f.evidence:
            body.append([Paragraph(escape(S["evidence"]), st["label"]),
                         Paragraph(escape(_evidence_text(f.evidence)).replace("\n", "<br/>"), st["mono"])])
        body_t = Table(body, colWidths=[30 * mm, W - 30 * mm])
        body_t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        block = Table([[head], [body_t]], colWidths=[W])
        block.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LINEBEFORE", (0, 0), (0, -1), 2.4, SEVERITY_COLORS[f.severity]),
            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(KeepTogether([block, Spacer(1, 3.5 * mm)]))

    # ------------------------------------------------------------------ informational / not assessed / passed
    infos = [f for f in findings if f.status == "info"]
    if infos:
        story.append(CondPageBreak(30 * mm))
        story.append(Paragraph(escape(S["informational"]), st["h2"]))
        rows = [[S["finding"], S["what_it_means"]]]
        for f in infos:
            t = finding_text(f.key, f.params, lang)
            rows.append([Paragraph(f"<b>{escape(t['title'])}</b>", st["cell"]), Paragraph(rich(t["description"]), st["cell"])])
        story.append(_table(rows, [W * 0.35, W * 0.65]))
    skipped = [f for f in findings if f.status == "not_assessed"]
    if skipped:
        story.append(Paragraph(escape(S["not_assessed"]), st["h2"]))
        for f in skipped:
            t = finding_text(f.key, f.params, lang)
            story.append(Paragraph(f"• <b>{escape(t['title'])}</b> — {escape(t['description'])}", st["base"]))
    passes = [f for f in findings if f.status == "pass"]
    if passes:
        story.append(CondPageBreak(30 * mm))
        story.append(Paragraph(escape(S["passed_checks"]), st["h2"]))
        rows = [[S["area"], S["finding"]]]
        for f in passes:
            rows.append([Paragraph(escape(check_name(f.check, lang)), st["cell"]),
                         Paragraph("✓ " + escape(finding_text(f.key, f.params, lang)["title"]), st["cell"])])
        story.append(_table(rows, [W * 0.42, W * 0.58]))

    # ------------------------------------------------------------------ disclaimer
    story.append(Spacer(1, 6 * mm))
    note = [Paragraph(f"<b>{escape(S['disclaimer_title'])}</b>", st["base"]), Spacer(1, 1.5 * mm),
            Paragraph(escape(S["disclaimer"]), st["small"])]
    if not detailed:
        note += [Spacer(1, 1.5 * mm), Paragraph(escape(S["basic_notice"]), st["small"])]
    box = Table([[note]], colWidths=[W])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story.append(KeepTogether(box))
    doc.build(story)
    return buf.getvalue()
