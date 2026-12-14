"""Website checks with a mocked HTTP transport."""
import httpx

from app.scanner.http_client import SafeHttpClient
from app.scanner.web_checks import csp_weaknesses, parse_csp, parse_hsts, run_web_checks

H = "site.example.az"
GOOD_HEADERS = {
    "strict-transport-security": "max-age=31536000; includeSubDomains; preload",
    "content-security-policy": "default-src 'self'; script-src 'self' 'nonce-abc'; object-src 'none'; frame-ancestors 'self'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=()",
    "server": "nginx",
    "content-type": "text/html; charset=utf-8",
    "set-cookie": "session=abc; Path=/; Secure; HttpOnly; SameSite=Lax",
}


def client(fake_resolver_cls, handler):
    return SafeHttpClient(resolver=fake_resolver_cls({(H, "A"): ["93.184.216.34"]}), transport=httpx.MockTransport(handler))


def keys(out):
    return {r.key for r in out.results}


def test_parsers():
    assert parse_hsts("max-age=63072000; includeSubDomains")["max_age"] == 63072000
    d = parse_csp("default-src 'self'; script-src 'self' 'unsafe-inline' https:")
    issues = csp_weaknesses(d)
    assert any("unsafe-inline" in i for i in issues) and any("https:" in i for i in issues)
    assert not csp_weaknesses(parse_csp("default-src 'self'; script-src 'nonce-x' 'unsafe-inline' 'strict-dynamic'; object-src 'none'"))


def test_hardened_site(fake_resolver_cls):
    def handler(req: httpx.Request):
        if req.url.scheme == "http":
            return httpx.Response(301, headers={"location": f"https://{H}/"})
        if req.url.path == "/.well-known/security.txt":
            return httpx.Response(200, text="Contact: mailto:security@example.az\nExpires: 2030-01-01T00:00:00Z")
        return httpx.Response(200, headers=GOOD_HEADERS, text="<html><script src='/app.js'></script></html>")

    out = run_web_checks(H, client(fake_resolver_cls, handler))
    expected = {"web.https.ok", "web.http_redirect.ok", "web.hsts.ok", "web.csp.ok", "web.xcto.ok", "web.clickjacking.ok",
                "web.referrer.ok", "web.permissions_policy.ok", "web.disclosure.ok", "web.cookies.ok",
                "web.mixed_content.ok", "web.cors.ok", "web.security_txt.ok"}
    assert expected <= keys(out), keys(out)


def test_weak_site(fake_resolver_cls):
    def handler(req: httpx.Request):
        if req.url.scheme == "http":
            return httpx.Response(200, text="plain")
        if req.url.path == "/.well-known/security.txt":
            return httpx.Response(404, text="<html>not found</html>")
        return httpx.Response(200, headers={
            "server": "Apache/2.4.41 (Ubuntu)", "x-powered-by": "PHP/7.4.3", "content-type": "text/html",
            "set-cookie": "PHPSESSID=xyz; path=/", "referrer-policy": "unsafe-url",
            "access-control-allow-origin": "https://cors-probe.cyberguard.invalid", "access-control-allow-credentials": "true",
        }, text='<script src="http://cdn.example.com/jquery.js"></script>')

    out = run_web_checks(H, client(fake_resolver_cls, handler))
    expected = {"web.http_redirect.missing", "web.hsts.missing", "web.csp.missing", "web.xcto.missing",
                "web.clickjacking.missing", "web.referrer.unsafe", "web.disclosure.found", "web.cookies.insecure",
                "web.mixed_content.found", "web.cors.permissive", "web.security_txt.missing"}
    assert expected <= keys(out), keys(out)
    cookie = next(r for r in out.results if r.key == "web.cookies.insecure")
    assert "xyz" not in str(cookie.evidence)  # cookie values are never stored


def test_https_unavailable(fake_resolver_cls):
    def handler(req: httpx.Request):
        if req.url.scheme == "https":
            raise httpx.ConnectError("Connection refused")
        return httpx.Response(200, text="plain")

    out = run_web_checks(H, client(fake_resolver_cls, handler))
    assert "web.https.unavailable" in keys(out)


def test_unreachable_site_is_not_scored(fake_resolver_cls):
    def handler(req):
        raise httpx.ConnectTimeout("timeout")

    out = run_web_checks(H, client(fake_resolver_cls, handler))
    assert keys(out) == {"web.assessment.not_assessed"}


def test_extended_sensitive_files(fake_resolver_cls):
    def handler(req: httpx.Request):
        if req.url.path == "/.git/HEAD":
            return httpx.Response(200, text="ref: refs/heads/main\n")
        if req.url.path == "/.env":
            return httpx.Response(200, headers={"content-type": "text/plain"}, text="APP_KEY=secret\nDB_PASSWORD=hunter2\n")
        if req.url.scheme == "http":
            return httpx.Response(301, headers={"location": f"https://{H}/"})
        return httpx.Response(200, headers=GOOD_HEADERS, text="ok")

    out = run_web_checks(H, client(fake_resolver_cls, handler), extended=True)
    assert {"web.exposed_git.found", "web.exposed_env.found"} <= keys(out)
    env = next(r for r in out.results if r.key == "web.exposed_env.found")
    assert "hunter2" not in str(env.evidence) and "secret" not in str(env.evidence)


def test_soft_404_is_not_reported_as_exposed(fake_resolver_cls):
    def handler(req: httpx.Request):
        if req.url.scheme == "http":
            return httpx.Response(301, headers={"location": f"https://{H}/"})
        return httpx.Response(200, headers={**GOOD_HEADERS}, text="<html>Welcome</html>")

    out = run_web_checks(H, client(fake_resolver_cls, handler), extended=True)
    assert {"web.exposed_git.ok", "web.exposed_env.ok"} <= keys(out)
