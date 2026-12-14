"""Test configuration. Runs against PostgreSQL (TEST_DATABASE_URL) with the real migrations."""
from __future__ import annotations

import os
import time
import uuid

os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5432/cyberguard_test"),
    "SUPABASE_URL": "https://unit-test.supabase.co",
    "SUPABASE_JWT_SECRET": "unit-test-secret-which-is-long-enough-1234567890",
    "SCAN_DISPATCH": "inline",
    "ADMIN_EMAILS": "admin@cyberguard.test",
    "SMTP_HOST": "",
    "CORS_ORIGINS": "http://localhost:3000",
})

import dns.resolver  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.ratelimit import get_limiter  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.scanner.netguard import PublicResolver  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    command.upgrade(cfg, "head")
    yield


TABLES = ["findings", "notifications", "scans", "billing_requests", "domains", "usage_events", "audit_logs",
          "support_tickets", "email_log", "memberships", "users", "organizations"]


@pytest.fixture(autouse=True)
def clean_db():
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE " + ", ".join(TABLES) + " CASCADE"))
    get_limiter().reset()


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


def make_token(user_id: uuid.UUID | None = None, email: str = "owner@example.az", **overrides) -> str:
    now = int(time.time())
    claims = {
        "sub": str(user_id or uuid.uuid4()), "email": email, "aud": "authenticated", "role": "authenticated",
        "iss": "https://unit-test.supabase.co/auth/v1", "iat": now, "exp": now + 3600, **overrides,
    }
    return jwt.encode(claims, os.environ["SUPABASE_JWT_SECRET"], algorithm="HS256")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


class AuthClient:
    def __init__(self, client, email: str):
        self.client = client
        self.user_id = uuid.uuid4()
        self.email = email
        self.headers = {"Authorization": f"Bearer {make_token(self.user_id, email)}"}

    def get(self, url, **kw):
        return self.client.get(url, headers=self.headers, **kw)

    def post(self, url, **kw):
        return self.client.post(url, headers=self.headers, **kw)

    def patch(self, url, **kw):
        return self.client.patch(url, headers=self.headers, **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, headers=self.headers, **kw)


@pytest.fixture
def alice(client):
    return AuthClient(client, "alice@example.az")


@pytest.fixture
def bob(client):
    return AuthClient(client, "bob@example.com")


@pytest.fixture
def admin(client):
    return AuthClient(client, "admin@cyberguard.test")


# --------------------------------------------------------------------------- fake DNS
class _RR:
    def __init__(self, rdtype: str, value):
        self.rdtype, self.value = rdtype, value

    def to_text(self):
        if self.rdtype == "MX":
            return f"{self.value[0]} {self.value[1]}"
        return str(self.value)

    # TXT
    @property
    def strings(self):
        v = self.value
        return [v[i:i + 255].encode() for i in range(0, len(v), 255)] or [b""]

    # MX
    @property
    def preference(self):
        return self.value[0]

    @property
    def exchange(self):
        return _Name(self.value[1])

    # NS
    @property
    def target(self):
        return _Name(self.value)


class _Name:
    def __init__(self, v):
        self.v = v

    def to_text(self):
        return self.v if self.v.endswith(".") else self.v + "."


class FakeResolver(PublicResolver):
    """In-memory DNS: records[(name, type)] = [values]. Unknown names behave as NXDOMAIN."""

    def __init__(self, records: dict | None = None, timeout_names: set | None = None):
        self.records = {(k[0].lower().rstrip("."), k[1].upper()): v for k, v in (records or {}).items()}
        self.timeout_names = timeout_names or set()
        self.queries: list[tuple[str, str]] = []

    nx_names: set = set()

    def domain_exists(self, name: str) -> bool | None:
        return name.lower().rstrip(".") not in self.nx_names

    def query(self, name: str, rdtype: str) -> list:
        name = name.lower().rstrip(".")
        self.queries.append((name, rdtype))
        if name in self.timeout_names:
            raise dns.resolver.LifetimeTimeout(timeout=1.0, errors=[])
        return [_RR(rdtype.upper(), v) for v in self.records.get((name, rdtype.upper()), [])]


@pytest.fixture
def fake_resolver_cls():
    return FakeResolver
