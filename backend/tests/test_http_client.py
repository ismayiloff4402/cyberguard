"""SafeHttpClient: IP pinning, redirect re-validation, limits."""
import httpx
import pytest

from app.scanner.http_client import FetchError, SafeHttpClient

PUBLIC = "93.184.216.34"


def make_client(fake_resolver_cls, handler, extra_records=None):
    records = {("site.example.az", "A"): [PUBLIC], ("other.example.com", "A"): ["93.184.216.35"],
               ("evil.example.com", "A"): ["169.254.169.254"]}
    records.update(extra_records or {})
    return SafeHttpClient(resolver=fake_resolver_cls(records), transport=httpx.MockTransport(handler))


def test_connection_is_pinned_to_validated_ip(fake_resolver_cls):
    seen = {}

    def handler(request: httpx.Request):
        seen["host"] = request.url.host
        seen["header"] = request.headers["host"]
        seen["sni"] = request.extensions.get("sni_hostname")
        return httpx.Response(200, text="ok")

    res = make_client(fake_resolver_cls, handler).fetch("https://site.example.az/")
    assert seen == {"host": PUBLIC, "header": "site.example.az", "sni": "site.example.az"}
    assert res.status == 200 and res.ip == PUBLIC and res.text == "ok"


def test_redirect_to_internal_address_is_blocked(fake_resolver_cls):
    def handler(request):
        return httpx.Response(302, headers={"location": "https://evil.example.com/latest/meta-data/"})

    with pytest.raises(FetchError) as exc:
        make_client(fake_resolver_cls, handler).fetch("https://site.example.az/")
    assert exc.value.kind == "blocked"


@pytest.mark.parametrize("location", [
    "http://127.0.0.1/", "http://[::1]/", "https://site.example.az:8443/", "file:///etc/passwd",
    "gopher://site.example.az/", "http://user:pw@site.example.az/", "http://localhost/",
])
def test_redirect_targets_are_revalidated(fake_resolver_cls, location):
    def handler(request):
        return httpx.Response(301, headers={"location": location})

    with pytest.raises(FetchError) as exc:
        make_client(fake_resolver_cls, handler).fetch("https://site.example.az/")
    assert exc.value.kind in ("blocked", "invalid")


def test_relative_redirect_followed(fake_resolver_cls):
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(301, headers={"location": "/home"})
        return httpx.Response(200, text="home")

    res = make_client(fake_resolver_cls, handler).fetch("http://site.example.az/")
    assert res.final_url == "http://site.example.az/home"
    assert [h.status for h in res.hops] == [301, 200]


def test_too_many_redirects(fake_resolver_cls):
    def handler(request):
        return httpx.Response(302, headers={"location": "/again"})

    with pytest.raises(FetchError) as exc:
        make_client(fake_resolver_cls, handler).fetch("https://site.example.az/")
    assert exc.value.kind == "too_many_redirects"


def test_body_is_capped(fake_resolver_cls):
    def handler(request):
        return httpx.Response(200, content=b"x" * 100_000)

    res = make_client(fake_resolver_cls, handler).fetch("https://site.example.az/", max_bytes=1000)
    assert len(res.body) == 1000 and res.truncated


def test_initial_url_with_ip_literal_rejected(fake_resolver_cls):
    with pytest.raises(FetchError):
        make_client(fake_resolver_cls, lambda r: httpx.Response(200)).fetch("http://169.254.169.254/")
