"""Website checks: HTTPS availability, HTTP→HTTPS redirect, security headers, cookies,
mixed content, CORS, information disclosure, security.txt and (verified domains only)
exposed repository / environment files.

Only ordinary GET requests to the public site are made. Response bodies of sensitive paths
are inspected in memory for a signature and never stored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.scanner.http_client import FetchError, FetchResult, SafeHttpClient
from app.scanner.netguard import registrable_domain
from app.scanner.result import CheckResult, r

CORS_PROBE_ORIGIN = "https://cors-probe.cyberguard.invalid"
HSTS_MIN_MAX_AGE = 15552000  # 180 days
REFERRER_VALUES = {
    "no-referrer", "no-referrer-when-downgrade", "origin", "origin-when-cross-origin", "same-origin",
    "strict-origin", "strict-origin-when-cross-origin", "unsafe-url",
}
_VERSION_RE = re.compile(r"\d+\.\d+")
_ACTIVE_MIXED_RE = re.compile(
    r"<(?:script|iframe|frame|embed|object)\b[^>]*?\b(?:src|data)\s*=\s*[\"']?(http://[^\s\"'>]+)"
    r"|<link\b[^>]*?\bhref\s*=\s*[\"']?(http://[^\s\"'>]+)[^>]*>",
    re.I,
)
_GIT_HEAD_RE = re.compile(rb"^(ref: refs/[\w./-]+|[0-9a-f]{40})\s*$")
_ENV_LINE_RE = re.compile(rb"^[A-Z][A-Z0-9_]{2,}\s*=", re.M)


@dataclass
class WebScanOutput:
    results: list[CheckResult]
    summary: dict


def parse_hsts(value: str) -> dict:
    out = {"max_age": None, "include_subdomains": False, "preload": False}
    for part in value.split(";"):
        part = part.strip()
        low = part.lower()
        if low.startswith("max-age"):
            _, _, v = part.partition("=")
            try:
                out["max_age"] = int(v.strip().strip('"'))
            except ValueError:
                out["max_age"] = None
        elif low == "includesubdomains":
            out["include_subdomains"] = True
        elif low == "preload":
            out["preload"] = True
    return out


def parse_csp(value: str) -> dict[str, list[str]]:
    directives: dict[str, list[str]] = {}
    for part in value.split(";"):
        tokens = part.strip().split()
        if tokens:
            name = tokens[0].lower()
            directives.setdefault(name, [t for t in tokens[1:]])
    return directives


def csp_weaknesses(directives: dict[str, list[str]]) -> list[str]:
    issues: list[str] = []
    script = directives.get("script-src") or directives.get("default-src")
    if script is None:
        issues.append("no script-src or default-src directive")
        return issues
    low = [t.lower() for t in script]
    has_nonce_or_hash = any(t.startswith(("'nonce-", "'sha256-", "'sha384-", "'sha512-")) for t in low)
    strict_dynamic = "'strict-dynamic'" in low
    if "'unsafe-inline'" in low and not has_nonce_or_hash:
        issues.append("'unsafe-inline' allows inline scripts")
    if "'unsafe-eval'" in low:
        issues.append("'unsafe-eval' allows eval()")
    if not strict_dynamic:
        for wild in ("*", "http:", "https:", "data:"):
            if wild in low:
                issues.append(f"'{wild}' allows scripts from any source")
    if "object-src" not in directives and "default-src" not in directives:
        issues.append("object-src is not restricted")
    return issues


def analyze_cookies(set_cookie_headers: list[str]) -> list[dict]:
    cookies = []
    for header in set_cookie_headers:
        name = header.split("=", 1)[0].strip()
        attrs = [a.strip().lower() for a in header.split(";")[1:]]
        flags = {a.split("=", 1)[0] for a in attrs}
        samesite = next((a.split("=", 1)[1] for a in attrs if a.startswith("samesite=")), None)
        cookies.append({
            "name": name[:64],
            "secure": "secure" in flags,
            "httponly": "httponly" in flags,
            "samesite": samesite,
        })
    return cookies


def analyze_headers(res: FetchResult, hostname: str) -> tuple[list[CheckResult], dict]:
    """Evaluate security headers on a successful HTTPS response."""
    out: list[CheckResult] = []
    h = res.headers
    headers_seen = {k.lower(): v[:300] for k, v in h.items() if k.lower() != "set-cookie"}

    # HSTS
    hsts_raw = h.get("strict-transport-security")
    if not hsts_raw:
        out.append(r("web.hsts.missing", {"domain": hostname}))
    else:
        hsts = parse_hsts(hsts_raw)
        if not hsts["max_age"] or hsts["max_age"] < HSTS_MIN_MAX_AGE:
            out.append(r("web.hsts.weak", {"max_age": hsts["max_age"] or 0, "recommended": 31536000}, header=hsts_raw))
        else:
            out.append(r("web.hsts.ok", {"max_age": hsts["max_age"], "include_subdomains": hsts["include_subdomains"],
                                         "preload": hsts["preload"]}, header=hsts_raw))

    # CSP
    csp_raw = h.get("content-security-policy")
    csp_ro = h.get("content-security-policy-report-only")
    directives = parse_csp(csp_raw) if csp_raw else {}
    if not csp_raw and csp_ro:
        out.append(r("web.csp.report_only", {}, header=csp_ro[:500]))
    elif not csp_raw:
        out.append(r("web.csp.missing", {}))
    else:
        issues = csp_weaknesses(directives)
        if issues:
            out.append(r("web.csp.unsafe", {"issues": "; ".join(issues)}, header=csp_raw[:500], issues=issues))
        else:
            out.append(r("web.csp.ok", {}, header=csp_raw[:500]))

    # X-Content-Type-Options
    xcto = (h.get("x-content-type-options") or "").strip().lower()
    out.append(r("web.xcto.ok", {}) if xcto == "nosniff" else r("web.xcto.missing", {"value": xcto or "absent"}))

    # Clickjacking
    xfo = (h.get("x-frame-options") or "").strip().upper()
    frame_ancestors = directives.get("frame-ancestors")
    if xfo in ("DENY", "SAMEORIGIN") or frame_ancestors is not None:
        out.append(r("web.clickjacking.ok", {"x_frame_options": xfo or None,
                                             "frame_ancestors": " ".join(frame_ancestors) if frame_ancestors else None}))
    else:
        out.append(r("web.clickjacking.missing", {"value": xfo or "absent"}))

    # Referrer-Policy (last recognised token wins)
    ref_raw = h.get("referrer-policy")
    tokens = [t.strip().lower() for t in (ref_raw or "").split(",") if t.strip().lower() in REFERRER_VALUES]
    if not tokens:
        out.append(r("web.referrer.missing", {}))
    elif tokens[-1] == "unsafe-url":
        out.append(r("web.referrer.unsafe", {"value": tokens[-1]}))
    else:
        out.append(r("web.referrer.ok", {"value": tokens[-1]}))

    # Permissions-Policy
    if h.get("permissions-policy") or h.get("feature-policy"):
        out.append(r("web.permissions_policy.ok", {}))
    else:
        out.append(r("web.permissions_policy.missing", {}))

    # Information disclosure
    disclosed = []
    server = h.get("server")
    if server and _VERSION_RE.search(server):
        disclosed.append(f"Server: {server[:80]}")
    for name in ("x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator"):
        if h.get(name):
            disclosed.append(f"{name}: {h.get(name)[:80]}")
    if disclosed:
        out.append(r("web.disclosure.found", {"headers": "; ".join(disclosed)}, headers=disclosed))
    else:
        out.append(r("web.disclosure.ok", {}))

    # Cookies (names and flags only — values are never recorded)
    cookies = analyze_cookies(res.header_list("set-cookie"))
    if not cookies:
        out.append(r("web.cookies.none", {}))
    else:
        insecure = [c["name"] for c in cookies if not c["secure"]]
        weak = [c["name"] for c in cookies if c["secure"] and (not c["httponly"] or not c["samesite"])]
        if insecure:
            out.append(r("web.cookies.insecure", {"cookies": ", ".join(insecure[:5])}, cookies=cookies[:20]))
        elif weak:
            out.append(r("web.cookies.weak", {"cookies": ", ".join(weak[:5])}, cookies=cookies[:20]))
        else:
            out.append(r("web.cookies.ok", {"count": len(cookies)}, cookies=cookies[:20]))

    # Mixed content (active resources over http:// on an https page)
    ctype = (h.get("content-type") or "").lower()
    if "html" in ctype and res.body:
        urls = []
        for m in _ACTIVE_MIXED_RE.finditer(res.text):
            url = m.group(1) or m.group(2)
            if url and url not in urls:
                urls.append(url[:200])
        if urls:
            out.append(r("web.mixed_content.found", {"count": len(urls)}, urls=urls[:10]))
        else:
            out.append(r("web.mixed_content.ok", {}))

    # CORS
    acao = (h.get("access-control-allow-origin") or "").strip()
    acac = (h.get("access-control-allow-credentials") or "").strip().lower() == "true"
    if acac and (acao == "*" or acao == CORS_PROBE_ORIGIN):
        out.append(r("web.cors.permissive", {"origin": acao}, allow_origin=acao, allow_credentials=True))
    else:
        out.append(r("web.cors.ok", {}))

    return out, headers_seen


def _probe_sensitive(client: SafeHttpClient, hostname: str) -> list[CheckResult]:
    out: list[CheckResult] = []
    # Exposed Git metadata
    try:
        res = client.fetch(f"https://{hostname}/.git/HEAD", follow_redirects=False, max_bytes=512, verify=False)
        exposed = res.status == 200 and bool(_GIT_HEAD_RE.match(res.body.strip()[:200]))
        out.append(r("web.exposed_git.found" if exposed else "web.exposed_git.ok",
                     {"path": "/.git/HEAD"}, status=res.status, signature_matched=exposed))
    except FetchError:
        pass
    # Exposed environment file
    try:
        res = client.fetch(f"https://{hostname}/.env", follow_redirects=False, max_bytes=4096, verify=False)
        ctype = (res.header("content-type") or "").lower()
        matches = len(_ENV_LINE_RE.findall(res.body)) if res.status == 200 and "html" not in ctype else 0
        exposed = matches >= 2
        out.append(r("web.exposed_env.found" if exposed else "web.exposed_env.ok",
                     {"path": "/.env"}, status=res.status, matching_lines=matches))
    except FetchError:
        pass
    return out


def run_web_checks(hostname: str, client: SafeHttpClient, extended: bool = False) -> WebScanOutput:
    results: list[CheckResult] = []
    summary: dict = {"hostname": hostname}

    # HTTP (port 80) — does it redirect to HTTPS?
    http_res: FetchResult | None = None
    http_error: FetchError | None = None
    try:
        http_res = client.fetch(f"http://{hostname}/", follow_redirects=True, read_body=False)
    except FetchError as exc:
        http_error = exc

    # HTTPS (port 443)
    https_res: FetchResult | None = None
    https_error: FetchError | None = None
    cert_warning = False
    try:
        https_res = client.fetch(f"https://{hostname}/", headers={"Origin": CORS_PROBE_ORIGIN})
    except FetchError as exc:
        https_error = exc
        if exc.kind == "tls":
            try:
                https_res = client.fetch(f"https://{hostname}/", headers={"Origin": CORS_PROBE_ORIGIN}, verify=False)
                cert_warning = True
                https_error = None
            except FetchError as exc2:
                https_error = exc2

    if https_error and https_error.kind == "blocked":
        results.append(r("web.assessment.not_assessed", {"reason": "The site redirected to an address that may not be scanned"}))
        summary["error"] = "blocked_redirect"
        return WebScanOutput(results, summary)
    if https_res is None and http_res is None:
        reason = (https_error or http_error).kind if (https_error or http_error) else "unknown"
        results.append(r("web.assessment.not_assessed", {"reason": f"The website did not respond ({reason})"}))
        summary["error"] = "unreachable"
        return WebScanOutput(results, summary)

    # ---- HTTP redirect check
    if http_res is not None:
        summary["http_chain"] = [{"url": h.url, "status": h.status} for h in http_res.hops]
        final_scheme = urlsplit(http_res.final_url).scheme
        if final_scheme == "https":
            results.append(r("web.http_redirect.ok", {"final_url": http_res.final_url[:200]}))
        else:
            results.append(r("web.http_redirect.missing", {"status": http_res.status}, final_url=http_res.final_url[:200]))
    else:
        results.append(r("web.http_redirect.no_http", {"reason": http_error.kind if http_error else "unknown"}))

    # ---- HTTPS availability
    if https_res is None:
        results.append(r("web.https.unavailable", {"reason": https_error.kind if https_error else "unknown"}))
        return WebScanOutput(results, summary)

    final_host = urlsplit(https_res.final_url).hostname or hostname
    summary["https"] = {
        "status": https_res.status,
        "final_url": https_res.final_url[:300],
        "ip": https_res.ip,
        "chain": [{"url": h.url[:300], "status": h.status} for h in https_res.hops],
        "cert_warning": cert_warning,
    }
    if urlsplit(https_res.final_url).scheme != "https":
        results.append(r("web.https.unavailable", {"reason": "the HTTPS site redirects back to HTTP"}, final_url=https_res.final_url[:200]))
        return WebScanOutput(results, summary)
    if cert_warning:
        results.append(r("web.https.cert_warning", {}))
    else:
        results.append(r("web.https.ok", {"status": https_res.status}))
    if registrable_domain(final_host) != registrable_domain(hostname):
        results.append(r("web.offsite_redirect.info", {"final_url": https_res.final_url[:200]}))

    header_results, headers_seen = analyze_headers(https_res, hostname)
    results.extend(header_results)
    summary["headers"] = headers_seen

    # ---- security.txt (RFC 9116)
    try:
        st = client.fetch(f"https://{hostname}/.well-known/security.txt", max_bytes=32 * 1024, verify=not cert_warning)
        has_contact = st.status == 200 and "contact:" in st.text.lower() and "<html" not in st.text[:500].lower()
        results.append(r("web.security_txt.ok", {}) if has_contact else r("web.security_txt.missing", {"domain": hostname}))
    except FetchError:
        results.append(r("web.security_txt.missing", {"domain": hostname}))

    if extended:
        results.extend(_probe_sensitive(client, hostname))
    return WebScanOutput(results, summary)
