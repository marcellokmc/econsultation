"""Authentication, platform administration, company administration, permissions."""

from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from tests.conftest import PASSWORD, Tenant, login, make_tenant


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200


def test_login_success_and_me(client, tenant_a: Tenant):
    r = client.get("/api/v1/auth/me", headers=tenant_a.headers)
    assert r.status_code == 200
    me = r.json()
    assert me["active_company_id"] == tenant_a.id
    assert "stock.write" in me["permissions"]
    assert me["active_company_sector"] == "spices"


def test_login_wrong_password_and_lockout(client, tenant_a: Tenant):
    for _ in range(get_settings().login_max_attempts):
        r = client.post("/api/v1/auth/login", json={"email": tenant_a.admin_email, "password": "wrong"})
        assert r.status_code == 401
    # account now locked, even with the right password
    r = client.post("/api/v1/auth/login", json={"email": tenant_a.admin_email, "password": PASSWORD})
    assert r.status_code == 401
    assert "verrouillé" in r.json()["error"]["message"]


def test_unknown_email_same_error(client):
    r = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "whatever"})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Identifiants invalides"


def test_requires_auth(client):
    assert client.get("/api/v1/company").status_code == 401
    assert client.get("/api/v1/company", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_expired_token_rejected(client, tenant_a: Tenant):
    s = get_settings()
    me = client.get("/api/v1/auth/me", headers=tenant_a.headers).json()
    token = jwt.encode(
        {"sub": me["id"], "type": "access", "exp": datetime.now(UTC) - timedelta(seconds=5)},
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_forged_token_rejected(client, tenant_a: Tenant):
    me = client.get("/api/v1/auth/me", headers=tenant_a.headers).json()
    token = jwt.encode(
        {"sub": me["id"], "type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        "another-secret-another-secret-another-secret",
        algorithm="HS256",
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_refresh_rotation_and_reuse_detection(client, tenant_a: Tenant):
    r = client.post("/api/v1/auth/login", json={"email": tenant_a.admin_email, "password": PASSWORD})
    rt1 = r.json()["refresh_token"]
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r2.status_code == 200
    rt2 = r2.json()["refresh_token"]
    assert rt2 != rt1
    # reuse of rt1 → revoked family, rt2 also dead
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rt1}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rt2}).status_code == 401


def test_logout_revokes_refresh(client, tenant_a: Tenant):
    r = client.post("/api/v1/auth/login", json={"email": tenant_a.admin_email, "password": PASSWORD})
    rt = r.json()["refresh_token"]
    assert client.post("/api/v1/auth/logout", json={"refresh_token": rt}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rt}).status_code == 401


def test_change_password(client, tenant_a: Tenant):
    new = "An0ther-Secret-Pass!"
    r = client.post(
        "/api/v1/auth/change-password",
        headers=tenant_a.headers,
        json={"current_password": PASSWORD, "new_password": new},
    )
    assert r.status_code == 200
    login(client, tenant_a.admin_email, new)
    r = client.post("/api/v1/auth/login", json={"email": tenant_a.admin_email, "password": PASSWORD})
    assert r.status_code == 401


def test_company_created_with_sector_template(tenant_a: Tenant):
    company = tenant_a.ok("get", "/company")
    assert company["sector"] == "spices"
    assert company["settings"]["default_stock_strategy"] in ("FEFO", "FIFO")
    sites = tenant_a.ok("get", "/company/sites")
    assert sites and sites[0]["code"] == "USINE"


def test_platform_routes_forbidden_for_company_admin(client, tenant_a: Tenant):
    assert client.get("/api/v1/platform/companies", headers=tenant_a.headers).status_code == 403


def test_platform_admin_lists_and_suspends(client, root_headers, tenant_a: Tenant):
    r = client.get("/api/v1/platform/companies", headers=root_headers)
    assert r.status_code == 200
    assert any(c["id"] == tenant_a.id for c in r.json())
    r = client.post(
        f"/api/v1/platform/companies/{tenant_a.id}/suspend", headers=root_headers, json={"reason": "Impayé"}
    )
    assert r.json()["status"] == "suspended"
    # suspended company → 403 for its members
    assert client.get("/api/v1/company", headers=tenant_a.headers).status_code == 403
    client.post(f"/api/v1/platform/companies/{tenant_a.id}/activate", headers=root_headers)
    assert client.get("/api/v1/company", headers=tenant_a.headers).status_code == 200


def test_subscription_quota(client, root_headers):
    t = make_tenant(client, root_headers, "cereals", plan="starter")  # max 5 users
    r = client.put(
        f"/api/v1/platform/companies/{t.id}/subscription",
        headers=root_headers,
        json={"plan": "starter", "status": "active", "max_users": 2, "max_sites": 1, "monthly_price": 25000},
    )
    assert r.status_code == 200
    t.add_user("operator")  # 2nd user
    r = t.post(
        "/company/users",
        {"email": "third@example.com", "full_name": "Third", "password": PASSWORD, "role_code": "viewer"},
    )
    assert r.status_code == 409


def test_operator_cannot_manage_users(tenant_a: Tenant, client):
    op = tenant_a.add_user("operator")
    r = client.get("/api/v1/company/users", headers=op)
    assert r.status_code == 403
    assert r.json()["error"]["details"]["missing"] == ["users.manage"]


def test_custom_role(tenant_a: Tenant, client):
    role = tenant_a.ok(
        "post",
        "/company/roles",
        {"code": "lab_tech", "name": "Laborantin", "permissions": ["quality.read", "quality.write"]},
    )
    assert role["permissions"] == ["quality.read", "quality.write"]
    user = tenant_a.add_user("lab_tech")
    me = client.get("/api/v1/auth/me", headers=user).json()
    assert set(me["permissions"]) == {"quality.read", "quality.write"}
    r = tenant_a.post("/company/roles", {"code": "bad_role", "name": "x", "permissions": ["root.all"]})
    assert r.status_code == 422


def test_cannot_demote_self(tenant_a: Tenant, client):
    me = client.get("/api/v1/auth/me", headers=tenant_a.headers).json()
    r = tenant_a.patch(f"/company/users/{me['id']}", {"role_code": "viewer"})
    assert r.status_code == 422


def test_settings_update_and_audit(tenant_a: Tenant):
    c = tenant_a.ok("put", "/company/settings", {"labor_rate_per_hour": 2000, "overhead_rate_pct": 12})
    assert c["settings"]["labor_rate_per_hour"] == 2000
    logs = tenant_a.ok("get", "/company/audit-logs")
    assert any(log["action"] == "company.settings_updated" for log in logs["items"])


def test_input_rejects_unknown_fields(tenant_a: Tenant):
    r = tenant_a.post("/company/sites", {"code": "S2", "name": "Site 2", "tenant_id": tenant_a.id})
    assert r.status_code == 422
