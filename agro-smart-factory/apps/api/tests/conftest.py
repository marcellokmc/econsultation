"""Test setup: fresh `asf_test` schema built by Alembic; the app connects as `asf_app` (RLS enforced)."""

import os
import uuid
from collections.abc import Iterator
from typing import Any

OWNER_URL = os.environ.get(
    "TEST_DATABASE_OWNER_URL", "postgresql+psycopg://asf_owner:asf_owner_dev@localhost:5432/asf_test"
)
APP_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://asf_app:asf_app_dev@localhost:5432/asf_test")
os.environ["DATABASE_URL"] = APP_URL
os.environ["DATABASE_OWNER_URL"] = OWNER_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["AI_PROVIDER"] = "rule-based"
os.environ["STORAGE_LOCAL_PATH"] = "/tmp/asf-test-storage"  # noqa: S108

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()


def _reset_schema() -> None:
    engine = create_engine(OWNER_URL, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO asf_app"))
    engine.dispose()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    os.environ["ALEMBIC_DATABASE_URL"] = OWNER_URL
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    _reset_schema()
    yield


@pytest.fixture(scope="session")
def app(database: None) -> Any:
    from app.main import create_app

    return create_app()


@pytest.fixture()
def client(app: Any) -> Iterator[TestClient]:
    from app.services.auth import login_limiter

    login_limiter.reset()
    with TestClient(app) as c:
        yield c


PASSWORD = "Sup3r-Secret-Pass!"


@pytest.fixture(scope="session")
def platform_admin(app: Any) -> dict[str, str]:
    from app.core.db import session_scope
    from app.core.security import hash_password
    from app.models.identity import User
    from app.services.admin import sync_permissions_and_roles

    email = "root@platform.example.com"
    with session_scope() as db:
        sync_permissions_and_roles(db)
        db.add(
            User(email=email, full_name="Platform Root", password_hash=hash_password(PASSWORD), is_platform_admin=True)
        )
    return {"email": email, "password": PASSWORD}


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


class Tenant:
    """A synthetic company with its admin, plus helpers to add users with a given role."""

    def __init__(self, client: TestClient, company: dict[str, Any], admin_email: str) -> None:
        self.client = client
        self.company = company
        self.id = company["id"]
        self.admin_email = admin_email
        self.headers = {**login(client, admin_email), "X-Tenant-Id": self.id}

    def add_user(self, role_code: str) -> dict[str, str]:
        email = f"{role_code}-{uuid.uuid4().hex[:8]}@example.com"
        r = self.client.post(
            "/api/v1/company/users",
            headers=self.headers,
            json={"email": email, "full_name": f"User {role_code}", "password": PASSWORD, "role_code": role_code},
        )
        assert r.status_code == 201, r.text
        return {**login(self.client, email), "X-Tenant-Id": self.id}

    def get(self, path: str, **kw: Any) -> Any:
        return self.client.get(f"/api/v1{path}", headers=self.headers, **kw)

    def post(self, path: str, json: Any = None, **kw: Any) -> Any:
        return self.client.post(f"/api/v1{path}", headers=self.headers, json=json, **kw)

    def put(self, path: str, json: Any = None) -> Any:
        return self.client.put(f"/api/v1{path}", headers=self.headers, json=json)

    def patch(self, path: str, json: Any = None) -> Any:
        return self.client.patch(f"/api/v1{path}", headers=self.headers, json=json)

    def ok(self, method: str, path: str, json: Any = None, status: int | tuple[int, ...] = (200, 201)) -> Any:
        r = getattr(self, method)(path, json) if method != "get" else self.get(path)
        expected = status if isinstance(status, tuple) else (status,)
        assert r.status_code in expected, f"{method.upper()} {path} → {r.status_code}: {r.text}"
        return r.json()


def make_tenant(client: TestClient, admin_headers: dict[str, str], sector: str = "spices", plan: str = "pro") -> Tenant:
    suffix = uuid.uuid4().hex[:8]
    email = f"admin-{suffix}@{sector}.example.com"
    r = client.post(
        "/api/v1/platform/companies",
        headers=admin_headers,
        json={
            "name": f"Entreprise {sector} {suffix}",
            "sector": sector,
            "plan": plan,
            "admin_email": email,
            "admin_full_name": "Admin Test",
            "admin_password": PASSWORD,
        },
    )
    assert r.status_code == 201, r.text
    return Tenant(client, r.json(), email)


@pytest.fixture()
def root_headers(client: TestClient, platform_admin: dict[str, str]) -> dict[str, str]:
    return login(client, platform_admin["email"])


@pytest.fixture()
def tenant_a(client: TestClient, root_headers: dict[str, str]) -> Tenant:
    return make_tenant(client, root_headers, "spices")


@pytest.fixture()
def tenant_b(client: TestClient, root_headers: dict[str, str]) -> Tenant:
    return make_tenant(client, root_headers, "dairy")
