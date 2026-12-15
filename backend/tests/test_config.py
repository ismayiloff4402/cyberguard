"""Production configuration guard."""
import pytest

from app.core.config import Settings

GOOD = dict(
    environment="production",
    supabase_url="https://abc.supabase.co",
    frontend_url="https://app.example.az",
    cors_origins="https://app.example.az",
    database_url="postgresql+psycopg://cyberguard:long-random-password@db:5432/cyberguard",
    scan_dispatch="celery",
)


def test_valid_production_settings_have_no_problems():
    assert Settings(_env_file=None, **GOOD).production_problems() == []


def test_development_is_never_blocked():
    assert Settings(_env_file=None, environment="development", supabase_url="").production_problems() == []


@pytest.mark.parametrize(
    "override, fragment",
    [
        ({"supabase_url": ""}, "SUPABASE_URL"),
        ({"frontend_url": "http://app.example.az"}, "FRONTEND_URL"),
        ({"cors_origins": "https://app.example.az,http://evil.test"}, "CORS_ORIGINS"),
        ({"cors_origins": ""}, "CORS_ORIGINS"),
        ({"database_url": "postgresql+psycopg://postgres:postgres@db:5432/cyberguard"}, "DATABASE_URL"),
        ({"database_url": "postgresql+psycopg://cyberguard:change-me-to-a-long-random-value@db:5432/cyberguard"}, "DATABASE_URL"),
        ({"scan_dispatch": "inline"}, "SCAN_DISPATCH"),
        ({"scanner_ca_bundle": "/etc/ssl/mitm.pem"}, "SCANNER_CA_BUNDLE"),
        ({"supabase_jwt_secret": "none"}, "SUPABASE_JWT_SECRET"),
    ],
)
def test_unsafe_production_settings_are_reported(override, fragment):
    problems = Settings(_env_file=None, **{**GOOD, **override}).production_problems()
    assert any(fragment in p for p in problems)
    # Messages name the setting but never echo its value.
    assert not any("long-random-password" in p or "evil.test" in p for p in problems)


def test_app_refuses_to_start_with_unsafe_production_settings(monkeypatch):
    from app.core import config
    from app.main import create_app

    monkeypatch.setattr(config, "get_settings", lambda: Settings(_env_file=None, **{**GOOD, "supabase_url": ""}))
    monkeypatch.setattr("app.main.get_settings", config.get_settings)
    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        create_app()


@pytest.mark.parametrize(
    "given",
    [
        "postgres://u:p@db.internal:5432/cg",
        "postgresql://u:p@db.internal:5432/cg",
        "postgresql+psycopg://u:p@db.internal:5432/cg",
    ],
)
def test_database_url_always_uses_psycopg_driver(given):
    # Render and similar hosts provide postgres:// or postgresql:// URLs.
    assert Settings(_env_file=None, database_url=given).database_url == "postgresql+psycopg://u:p@db.internal:5432/cg"


def test_client_ip_header_must_be_a_header_name():
    assert Settings(_env_file=None, client_ip_header=" CF-Connecting-IP ").client_ip_header == "cf-connecting-ip"
    with pytest.raises(ValueError):
        Settings(_env_file=None, client_ip_header="X-Real-IP: 1.2.3.4")


def _request(headers: dict[str, str], peer: str = "10.0.0.9"):
    from starlette.requests import Request

    return Request({
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": (peer, 1234),
    })


@pytest.mark.parametrize(
    "settings, headers, expected",
    [
        # Default: proxy headers are ignored, the TCP peer is used.
        ({}, {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "198.51.100.1"}, "10.0.0.9"),
        # Edge header configured (Render): its value wins over a spoofable X-Forwarded-For.
        ({"client_ip_header": "CF-Connecting-IP"},
         {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "198.51.100.1, 172.68.1.1"}, "203.0.113.7"),
        ({"client_ip_header": "CF-Connecting-IP"}, {"CF-Connecting-IP": "2001:db8::1"}, "2001:db8::1"),
        # Garbage in the header is not trusted: fall back to the peer.
        ({"client_ip_header": "CF-Connecting-IP"}, {"CF-Connecting-IP": "not-an-ip"}, "10.0.0.9"),
        ({"client_ip_header": "CF-Connecting-IP"}, {}, "10.0.0.9"),
        # One trusted proxy (Caddy): the right-most X-Forwarded-For entry.
        ({"trusted_proxy_count": 1}, {"X-Forwarded-For": "6.6.6.6, 203.0.113.7"}, "203.0.113.7"),
    ],
)
def test_client_ip(monkeypatch, settings, headers, expected):
    from app.core import net

    monkeypatch.setattr(net, "get_settings", lambda: Settings(_env_file=None, **settings))
    assert net.client_ip(_request(headers)) == expected
