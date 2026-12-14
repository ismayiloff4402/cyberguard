"""SSRF guard: address classification, hostname validation, resolution policy."""
import pytest

from app.scanner.netguard import (
    BlockedTargetError,
    ResolutionError,
    TargetValidationError,
    is_public_ip,
    normalize_hostname,
    registrable_domain,
)


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.1.2.3", "172.16.5.4", "192.168.1.1", "169.254.169.254", "100.100.100.200", "0.0.0.0",
    "100.64.0.1", "198.18.0.1", "224.0.0.1", "255.255.255.255", "192.0.2.10", "203.0.113.5", "240.0.0.1",
    "::1", "::", "fe80::1", "fd00:ec2::254", "fc00::1", "ff02::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1",
    "64:ff9b::a00:1", "2002:7f00:1::1", "2001:db8::1", "2001:0:4136:e378:8000:63bf:3fff:fdd2",
])
def test_non_public_addresses_are_blocked(ip):
    assert not is_public_ip(ip)


@pytest.mark.parametrize("ip", ["1.1.1.1", "8.8.8.8", "140.82.113.4", "2606:4700:4700::1111", "2a00:1450:4001:80b::200e"])
def test_public_addresses_are_allowed(ip):
    assert is_public_ip(ip)


def test_garbage_is_not_public():
    assert not is_public_ip("not-an-ip")


@pytest.mark.parametrize("raw,expected", [
    ("Example.AZ", "example.az"),
    ("https://www.example.az/path?q=1", "www.example.az"),
    ("example.com.", "example.com"),
    ("  shop.example.co.uk ", "shop.example.co.uk"),
    ("bakı.az", "xn--bak-lua.az"),
])
def test_normalize_valid(raw, expected):
    assert normalize_hostname(raw) == expected


@pytest.mark.parametrize("raw", [
    "", "localhost", "127.0.0.1", "http://127.0.0.1/", "[::1]", "10.0.0.1", "example.az:8080", "user:pass@example.az",
    "intranet.local", "db.internal", "printer.lan", "foo.test", "metadata.google.internal", "az", "com.az", "co.uk",
    "ftp://example.az", "exa mple.az", "-bad.example.az", "a" * 64 + ".com", "example.invalidtld12345", "kubernetes.default.svc",
    "0x7f.0.0.1", "2130706433",
])
def test_normalize_rejects(raw):
    with pytest.raises(TargetValidationError):
        normalize_hostname(raw)


def test_registrable_domain():
    assert registrable_domain("mail.shop.example.com.az") == "example.com.az"
    assert registrable_domain("example.az") == "example.az"


def test_resolve_public_blocks_any_private_record(fake_resolver_cls):
    r = fake_resolver_cls({("mixed.example.az", "A"): ["93.184.216.34", "10.0.0.5"]})
    with pytest.raises(BlockedTargetError) as exc:
        r.resolve_public("mixed.example.az")
    assert "10.0.0.5" in exc.value.addresses


def test_resolve_public_blocks_metadata_ipv6(fake_resolver_cls):
    r = fake_resolver_cls({("v6.example.az", "AAAA"): ["fd00:ec2::254"]})
    with pytest.raises(BlockedTargetError):
        r.resolve_public("v6.example.az")


def test_resolve_public_requires_records(fake_resolver_cls):
    with pytest.raises(ResolutionError):
        fake_resolver_cls({}).resolve_public("nothing.example.az")


def test_resolve_public_ok(fake_resolver_cls):
    r = fake_resolver_cls({("ok.example.az", "A"): ["93.184.216.34"], ("ok.example.az", "AAAA"): ["2606:2800:220:1::1"]})
    host = r.resolve_public("ok.example.az")
    assert host.preferred == "93.184.216.34"
    assert host.addresses == ["93.184.216.34", "2606:2800:220:1::1"]
