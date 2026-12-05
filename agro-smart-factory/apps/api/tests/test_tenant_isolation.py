"""Multi-tenant isolation: API layer AND PostgreSQL Row Level Security tested independently."""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

from tests.conftest import APP_URL, Tenant


def test_tenant_header_without_membership_is_forbidden(client, tenant_a: Tenant, tenant_b: Tenant):
    headers = {**tenant_a.headers, "X-Tenant-Id": tenant_b.id}
    r = client.get("/api/v1/company", headers=headers)
    assert r.status_code == 403


def test_tenant_header_garbage(client, tenant_a: Tenant):
    r = client.get("/api/v1/company", headers={**tenant_a.headers, "X-Tenant-Id": "not-a-uuid"})
    assert r.status_code == 403


def test_each_tenant_sees_only_its_sites(tenant_a: Tenant, tenant_b: Tenant):
    a_sites = {s["id"] for s in tenant_a.ok("get", "/company/sites")}
    b_sites = {s["id"] for s in tenant_b.ok("get", "/company/sites")}
    assert a_sites and b_sites and not (a_sites & b_sites)


def test_cannot_update_foreign_site_by_id(tenant_a: Tenant, tenant_b: Tenant):
    b_site = tenant_b.ok("get", "/company/sites")[0]
    r = tenant_a.put(f"/company/sites/{b_site['id']}", {"code": "HACK", "name": "Hacked"})
    assert r.status_code == 404
    assert tenant_b.ok("get", "/company/sites")[0]["name"] != "Hacked"


def test_cannot_manage_foreign_user(tenant_a: Tenant, tenant_b: Tenant, client):
    b_users = tenant_b.ok("get", "/company/users")
    r = tenant_a.patch(f"/company/users/{b_users[0]['user_id']}", {"is_active": False})
    assert r.status_code == 404


def test_user_with_two_memberships_switches_explicitly(client, root_headers, tenant_a: Tenant, tenant_b: Tenant):
    # Add tenant_a's admin to tenant_b as viewer → tenant chosen by header, validated server-side.
    r = client.post(
        f"/api/v1/platform/companies/{tenant_b.id}/users",
        headers=root_headers,
        json={
            "email": tenant_a.admin_email,
            "full_name": "Admin A",
            "password": "Ignored-Pass-123",
            "role_code": "viewer",
        },
    )
    assert r.status_code == 201
    headers_b = {**tenant_a.headers, "X-Tenant-Id": tenant_b.id}
    me = client.get("/api/v1/auth/me", headers=headers_b).json()
    assert me["active_company_id"] == tenant_b.id
    assert "users.manage" not in me["permissions"]
    assert client.get("/api/v1/company/users", headers=headers_b).status_code == 403


# ---------------------------------------------------------------- raw RLS (database layer)


@pytest.fixture()
def app_conn():
    engine = create_engine(APP_URL)
    with engine.connect() as conn:
        yield conn
    engine.dispose()


def test_rls_hides_rows_without_tenant(app_conn, tenant_a: Tenant):
    with app_conn.begin():
        count = app_conn.execute(text("SELECT count(*) FROM sites")).scalar()
    assert count == 0


def test_rls_filters_by_tenant(app_conn, tenant_a: Tenant, tenant_b: Tenant):
    with app_conn.begin():
        app_conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_a.id})
        tenants = {str(r[0]) for r in app_conn.execute(text("SELECT DISTINCT tenant_id FROM units"))}
    assert tenants == {tenant_a.id}


def test_rls_blocks_cross_tenant_insert(app_conn, tenant_a: Tenant, tenant_b: Tenant):
    trans = app_conn.begin()
    app_conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_a.id})
    with pytest.raises(ProgrammingError, match="row-level security"):
        app_conn.execute(
            text(
                "INSERT INTO sites (id, tenant_id, code, name, kind, is_active, created_at, updated_at) "
                "VALUES (:id, :tid, 'X', 'X', 'factory', true, now(), now())"
            ),
            {"id": str(uuid.uuid4()), "tid": tenant_b.id},
        )
    trans.rollback()


def test_rls_blocks_cross_tenant_update(app_conn, tenant_a: Tenant, tenant_b: Tenant):
    with app_conn.begin():
        app_conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_a.id})
        res = app_conn.execute(text("UPDATE sites SET name='pwned' WHERE tenant_id = :b"), {"b": tenant_b.id})
        assert res.rowcount == 0


def test_app_role_cannot_bypass_rls(app_conn):
    with app_conn.begin():
        row = app_conn.execute(text("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user"))
        bypass, superuser = row.one()
    assert bypass is False and superuser is False


def test_every_tenant_table_has_rls(app_conn):
    import app.models as m
    from app.core.db import Base

    expected = {t for t in Base.metadata.tables if t not in m.GLOBAL_TABLES}
    with app_conn.begin():
        rows = app_conn.execute(
            text(
                "SELECT c.relname FROM pg_class c JOIN pg_policies p ON p.tablename = c.relname "
                "WHERE c.relrowsecurity AND c.relforcerowsecurity AND p.policyname = 'tenant_isolation'"
            )
        )
        protected = {r[0] for r in rows}
    assert expected - protected == set()


def test_stock_ledger_is_append_only_for_app_role(app_conn):
    trans = app_conn.begin()
    with pytest.raises(ProgrammingError, match="permission denied"):
        app_conn.execute(text("UPDATE stock_movements SET quantity = 0"))
    trans.rollback()
