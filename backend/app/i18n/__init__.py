"""Localisation for findings, reports and e-mails (English and Azerbaijani)."""
from __future__ import annotations

import re

from app.i18n import az, en

LANGUAGES = ("en", "az")
_CATALOGS = {"en": en, "az": az}
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


def normalize_lang(lang: str | None) -> str:
    lang = (lang or "en").lower()[:2]
    return lang if lang in LANGUAGES else "en"


def fill(template: str, params: dict) -> str:
    """Replace {name} placeholders that exist in params; leave everything else untouched."""

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key in params and params[key] is not None:
            return str(params[key])
        return m.group(0)

    return _PLACEHOLDER.sub(sub, template)


def finding_text(key: str, params: dict | None, lang: str = "en") -> dict:
    lang = normalize_lang(lang)
    entry = _CATALOGS[lang].FINDINGS.get(key) or en.FINDINGS.get(key) or {"t": key, "d": ""}
    params = params or {}
    return {
        "title": fill(entry.get("t", key), params),
        "description": fill(entry.get("d", ""), params),
        "impact": fill(entry.get("i", ""), params) or None,
        "recommendation": fill(entry.get("f", ""), params) or None,
    }


def check_name(check: str, lang: str = "en") -> str:
    lang = normalize_lang(lang)
    return _CATALOGS[lang].CHECKS.get(check) or en.CHECKS.get(check) or check


LABELS = {
    "en": {
        "severity": {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "info": "Informational"},
        "status": {"pass": "Passed", "fail": "Issue", "info": "Info", "not_assessed": "Not assessed"},
        "category": {"web": "Website", "tls": "TLS / Certificate", "email": "E-mail", "dns": "DNS"},
        "spoofing": {"protected": "Protected", "partial": "Partially protected", "vulnerable": "Vulnerable to spoofing"},
    },
    "az": {
        "severity": {"critical": "Kritik", "high": "Yüksək", "medium": "Orta", "low": "Aşağı", "info": "Məlumat"},
        "status": {"pass": "Keçdi", "fail": "Problem", "info": "Məlumat", "not_assessed": "Yoxlanılmadı"},
        "category": {"web": "Veb-sayt", "tls": "TLS / Sertifikat", "email": "E-poçt", "dns": "DNS"},
        "spoofing": {"protected": "Qorunur", "partial": "Qismən qorunur", "vulnerable": "Saxtakarlığa açıqdır"},
    },
}


def labels(lang: str) -> dict:
    return LABELS[normalize_lang(lang)]


REPORT = {
    "en": {
        "title": "Security Assessment Report",
        "subtitle": "Website and e-mail security posture",
        "domain": "Domain",
        "assessed_at": "Assessment date",
        "scan_id": "Scan ID",
        "profile": "Assessment profile",
        "profile_baseline": "Baseline (public checks)",
        "profile_extended": "Extended (verified domain)",
        "overall_score": "Overall security score",
        "grade": "Grade",
        "executive_summary": "Executive summary",
        "summary_text": "CyberGuard assessed {domain} on {date}. The domain scored {score}/100 (grade {grade}). {issues} issue(s) were found: {critical} critical, {high} high, {medium} medium and {low} low severity.",
        "spoofing_line": "E-mail spoofing protection: {verdict}.",
        "category_scores": "Scores by area",
        "area": "Area",
        "score": "Score",
        "issues": "Issues",
        "passed": "Passed",
        "how_calculated": "How the score is calculated",
        "how_calculated_text": "Every assessment starts at 100 points. Each issue deducts a fixed number of points by severity: Critical 30, High 15, Medium 7, Low 3, Informational 0. The score cannot fall below 0. Checks that could not be performed are marked \"not assessed\" and are never deducted.",
        "deductions": "Deductions",
        "finding": "Finding",
        "severity": "Severity",
        "points": "Points",
        "total": "Total deduction",
        "no_deductions": "No points were deducted.",
        "comparison": "Comparison with previous assessment",
        "previous_scan": "Previous assessment",
        "score_change": "Score change",
        "new_issues": "New issues",
        "resolved_issues": "Resolved issues",
        "none": "None",
        "no_previous": "This is the first assessment of this domain.",
        "findings": "Findings and recommendations",
        "what_it_means": "What it means",
        "impact": "Why it matters",
        "how_to_fix": "How to fix",
        "evidence": "Technical evidence",
        "passed_checks": "Passed checks",
        "informational": "Informational notes",
        "not_assessed": "Not assessed",
        "certificate": "TLS certificate",
        "issuer": "Issuer",
        "valid_until": "Valid until",
        "days_left": "days left",
        "protocols": "Protocols",
        "disclaimer_title": "Important notice",
        "disclaimer": "This report reflects publicly observable configuration at the time of the assessment. It is not a penetration test and a high score does not guarantee that a website or e-mail system is secure. CyberGuard performs only non-intrusive checks on domains the customer has declared it owns or is authorised to assess.",
        "basic_notice": "This is a basic report. Detailed technical evidence and historical comparisons are available on the Business and Pro plans.",
        "page": "Page",
        "generated_by": "Generated by CyberGuard",
    },
    "az": {
        "title": "Təhlükəsizlik Qiymətləndirmə Hesabatı",
        "subtitle": "Veb-sayt və e-poçt təhlükəsizliyi vəziyyəti",
        "domain": "Domen",
        "assessed_at": "Qiymətləndirmə tarixi",
        "scan_id": "Skan ID",
        "profile": "Qiymətləndirmə profili",
        "profile_baseline": "Əsas (ictimai yoxlamalar)",
        "profile_extended": "Geniş (təsdiqlənmiş domen)",
        "overall_score": "Ümumi təhlükəsizlik balı",
        "grade": "Qiymət",
        "executive_summary": "Qısa xülasə",
        "summary_text": "CyberGuard {domain} domenini {date} tarixində qiymətləndirdi. Domen 100 baldan {score} bal topladı (qiymət {grade}). {issues} problem aşkarlandı: {critical} kritik, {high} yüksək, {medium} orta və {low} aşağı səviyyəli.",
        "spoofing_line": "E-poçt saxtakarlığından qorunma: {verdict}.",
        "category_scores": "Sahələr üzrə ballar",
        "area": "Sahə",
        "score": "Bal",
        "issues": "Problemlər",
        "passed": "Keçdi",
        "how_calculated": "Bal necə hesablanır",
        "how_calculated_text": "Hər qiymətləndirmə 100 baldan başlayır. Hər problem ciddiliyinə görə sabit bal çıxır: Kritik 30, Yüksək 15, Orta 7, Aşağı 3, Məlumat 0. Bal 0-dan aşağı düşə bilməz. Aparıla bilməyən yoxlamalar \"yoxlanılmadı\" kimi qeyd olunur və heç vaxt bal çıxılmır.",
        "deductions": "Çıxılan ballar",
        "finding": "Nəticə",
        "severity": "Ciddilik",
        "points": "Bal",
        "total": "Cəmi çıxılan",
        "no_deductions": "Heç bir bal çıxılmayıb.",
        "comparison": "Əvvəlki qiymətləndirmə ilə müqayisə",
        "previous_scan": "Əvvəlki qiymətləndirmə",
        "score_change": "Bal dəyişikliyi",
        "new_issues": "Yeni problemlər",
        "resolved_issues": "Həll edilmiş problemlər",
        "none": "Yoxdur",
        "no_previous": "Bu, domenin ilk qiymətləndirməsidir.",
        "findings": "Nəticələr və tövsiyələr",
        "what_it_means": "Nə deməkdir",
        "impact": "Niyə vacibdir",
        "how_to_fix": "Necə düzəltmək olar",
        "evidence": "Texniki sübut",
        "passed_checks": "Keçən yoxlamalar",
        "informational": "Məlumat xarakterli qeydlər",
        "not_assessed": "Yoxlanılmadı",
        "certificate": "TLS sertifikatı",
        "issuer": "Verən",
        "valid_until": "Etibarlıdır",
        "days_left": "gün qalıb",
        "protocols": "Protokollar",
        "disclaimer_title": "Vacib qeyd",
        "disclaimer": "Bu hesabat qiymətləndirmə anında ictimai görünən konfiqurasiyanı əks etdirir. Bu, nüfuz testi deyil və yüksək bal veb-saytın və ya e-poçt sisteminin təhlükəsiz olduğuna zəmanət vermir. CyberGuard yalnız müştərinin sahibi olduğunu və ya qiymətləndirməyə səlahiyyətli olduğunu bildirdiyi domenlərdə müdaxilə etməyən yoxlamalar aparır.",
        "basic_notice": "Bu, əsas hesabatdır. Ətraflı texniki sübutlar və tarixi müqayisələr Business və Pro planlarında mövcuddur.",
        "page": "Səhifə",
        "generated_by": "CyberGuard tərəfindən yaradılıb",
    },
}


def report_strings(lang: str) -> dict:
    return REPORT[normalize_lang(lang)]


EMAIL = {
    "en": {
        "alert_subject": "[CyberGuard] Security changes detected on {domain}",
        "alert_intro": "The latest assessment of {domain} found changes that need your attention.",
        "score_line": "Security score: {score}/100 (previous: {previous}).",
        "new_issues": "New issues:",
        "resolved": "Resolved issues:",
        "cert_subject": "[CyberGuard] TLS certificate for {domain} expires in {days} days",
        "cert_body": "The TLS certificate for {domain} expires on {date}. Renew it before it expires to avoid browser security warnings.",
        "completed_subject": "[CyberGuard] Assessment completed for {domain}: {score}/100",
        "completed_body": "The assessment of {domain} has completed with a score of {score}/100 (grade {grade}).",
        "view": "View the full results",
        "footer": "You receive this e-mail because monitoring is enabled for this domain in CyberGuard. You can change notification settings in your account.",
        "billing_subject": "[CyberGuard] Your plan request: {plan}",
        "billing_body": "We received your request to switch to the {plan} plan ({cycle}, {amount} {currency}). {instructions}",
        "billing_approved_subject": "[CyberGuard] Your {plan} plan is active",
        "billing_approved_body": "Your organization is now on the {plan} plan. Thank you!",
        "support_subject": "[CyberGuard] We received your message: {subject}",
        "support_body": "Thank you for contacting CyberGuard. Our team will reply to you by e-mail.",
    },
    "az": {
        "alert_subject": "[CyberGuard] {domain} domenində təhlükəsizlik dəyişiklikləri aşkarlandı",
        "alert_intro": "{domain} domeninin son qiymətləndirməsi diqqət tələb edən dəyişikliklər aşkarladı.",
        "score_line": "Təhlükəsizlik balı: {score}/100 (əvvəlki: {previous}).",
        "new_issues": "Yeni problemlər:",
        "resolved": "Həll edilmiş problemlər:",
        "cert_subject": "[CyberGuard] {domain} üçün TLS sertifikatının müddəti {days} gün sonra bitir",
        "cert_body": "{domain} üçün TLS sertifikatının müddəti {date} tarixində bitir. Brauzer xəbərdarlıqlarının qarşısını almaq üçün onu vaxtında yeniləyin.",
        "completed_subject": "[CyberGuard] {domain} üçün qiymətləndirmə tamamlandı: {score}/100",
        "completed_body": "{domain} domeninin qiymətləndirməsi {score}/100 balla tamamlandı (qiymət {grade}).",
        "view": "Tam nəticələrə baxın",
        "footer": "Bu məktubu CyberGuard-da bu domen üçün monitorinq aktiv olduğu üçün alırsınız. Bildiriş parametrlərini hesabınızda dəyişə bilərsiniz.",
        "billing_subject": "[CyberGuard] Plan sorğunuz: {plan}",
        "billing_body": "{plan} planına keçid sorğunuzu aldıq ({cycle}, {amount} {currency}). {instructions}",
        "billing_approved_subject": "[CyberGuard] {plan} planınız aktivdir",
        "billing_approved_body": "Təşkilatınız artıq {plan} planındadır. Təşəkkür edirik!",
        "support_subject": "[CyberGuard] Mesajınızı aldıq: {subject}",
        "support_body": "CyberGuard ilə əlaqə saxladığınız üçün təşəkkür edirik. Komandamız sizə e-poçtla cavab verəcək.",
    },
}


def email_strings(lang: str) -> dict:
    return EMAIL[normalize_lang(lang)]
