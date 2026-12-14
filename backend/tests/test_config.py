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
