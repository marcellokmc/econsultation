"""Regression tests for the findings of the 2026-12-05 security review (docs/security/audit-report.md)."""

import io
from datetime import UTC, date, datetime, timedelta

from openpyxl import load_workbook

from tests.conftest import Tenant
from tests.helpers import create_order, make_item, make_supplier, receive, setup_recipe, warehouse_id
from tests.test_insights import _produce_and_sell


def test_company_admin_cannot_attach_or_profile_foreign_users(client, root_headers, tenant_a: Tenant, tenant_b: Tenant):
    body = {
        "email": tenant_b.admin_email,
        "full_name": "Compte existant",
        "password": "Whatever-Pass-123",
        "role_code": "viewer",
    }
    r = tenant_a.post("/company/users", body)
    assert r.status_code == 409
    assert "phone" not in r.text and "last_login" not in r.text
    r = tenant_a.post("/company/users", {**body, "email": "root@platform.example.com"})
    assert r.status_code == 409
    # the platform administration may attach an existing account, but never a platform admin
    r = client.post(
        f"/api/v1/platform/companies/{tenant_a.id}/users",
        headers=root_headers,
        json={**body, "email": "root@platform.example.com"},
    )
    assert r.status_code == 422


def test_nc_severity_change_requires_quality_manage(tenant_a: Tenant):
    nc = tenant_a.ok("post", "/quality/non-conformities", {"severity": "critical", "title": "Corps étranger"})
    operator = tenant_a.add_user("operator")
    path = f"/api/v1/quality/non-conformities/{nc['id']}"
    assert tenant_a.client.patch(path, headers=operator, json={"severity": "minor"}).status_code == 403
    assert tenant_a.client.patch(path, headers=operator, json={"root_cause": "Tamis percé"}).status_code == 200
    qm = tenant_a.add_user("quality_manager")
    r = tenant_a.client.patch(path, headers=qm, json={"severity": "major"})
    assert r.status_code == 200 and r.json()["severity"] == "major"


def test_future_dated_quality_check_is_refused(tenant_a: Tenant):
    from tests.test_quality import make_plan

    item = make_item(tenant_a, "SEC-QC", requires_quality_release=True)
    lot_id = receive(tenant_a, make_supplier(tenant_a, "FSEC"), item, "5")["lines"][0]["lot_id"]
    plan = make_plan(tenant_a, "reception", item["id"], code="PSEC")
    cps = plan["checkpoints"]
    future = (datetime.now(UTC) + timedelta(days=365)).isoformat()
    r = tenant_a.post(
        "/quality/checks",
        {
            "plan_id": plan["id"],
            "lot_id": lot_id,
            "performed_at": future,
            "results": [
                {"checkpoint_id": cps[0]["id"], "numeric_value": "5"},
                {"checkpoint_id": cps[1]["id"], "bool_value": True},
            ],
        },
    )
    assert r.status_code == 422


def test_only_quality_manager_disables_quality_release(tenant_a: Tenant):
    item = make_item(tenant_a, "SEC-REL", requires_quality_release=True)
    store = tenant_a.add_user("storekeeper")
    path = f"/api/v1/catalog/items/{item['id']}"
    r = tenant_a.client.patch(path, headers=store, json={"requires_quality_release": False})
    assert r.status_code == 403
    assert tenant_a.client.patch(path, headers=store, json={"name": "Renommé"}).status_code == 200
    qm_admin = tenant_a.patch(f"/catalog/items/{item['id']}", {"requires_quality_release": False})
    assert qm_admin.status_code == 200 and qm_admin.json()["requires_quality_release"] is False


def test_order_costs_hidden_without_finance_read(tenant_a: Tenant):
    data = setup_recipe(tenant_a, "SECC")
    order = create_order(tenant_a, data, "10")
    tenant_a.ok("post", f"/production/orders/{order['id']}/backflush", {"output_quantity": "10"})
    tenant_a.ok("post", f"/production/orders/{order['id']}/outputs", {"quantity": "10"})
    tenant_a.ok("post", f"/production/orders/{order['id']}/complete")
    tenant_a.ok("post", f"/production/orders/{order['id']}/close")
    for role in ("quality_manager", "operator"):
        h = tenant_a.add_user(role)
        rep = tenant_a.client.get(f"/api/v1/production/orders/{order['id']}/report", headers=h).json()
        assert "costs" not in rep
        assert all("actual_cost" not in m and "theoretical_cost" not in m for m in rep["materials"])
        o = tenant_a.client.get(f"/api/v1/production/orders/{order['id']}", headers=h).json()
        assert o["actual_cost"] is None and o["theoretical_cost"] is None
        listed = tenant_a.client.get("/api/v1/production/orders", headers=h).json()["items"]
        assert all(x["actual_cost"] is None for x in listed)
    fin = tenant_a.add_user("finance")
    rep = tenant_a.client.get(f"/api/v1/production/orders/{order['id']}/report", headers=fin).json()
    assert "costs" in rep
    assert tenant_a.ok("get", f"/production/orders/{order['id']}")["actual_cost"] is not None


def test_material_needs_forecast_requires_recipes_read(tenant_a: Tenant):
    sales = tenant_a.add_user("sales")
    r = tenant_a.client.get("/api/v1/ai/forecast/material_needs", headers=sales)
    assert r.status_code == 403
    tools = tenant_a.client.get("/api/v1/ai/suggestions", headers=sales).json()["tools"]
    assert "forecast_material_needs" not in {t["name"] for t in tools}


def test_xlsx_export_neutralises_formulas(tenant_a: Tenant):
    make_item(tenant_a, "SEC-XL", name='=HYPERLINK("https://evil.example.com","x")')
    r = tenant_a.get("/reports/stock?format=xlsx")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    values = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
    assert not any(v.startswith("=") for v in values)
    assert all(c.data_type != "f" for row in ws.iter_rows() for c in row)


def test_expired_lot_cannot_be_shipped_explicitly(tenant_a: Tenant):
    data = _produce_and_sell(tenant_a)
    product = data["product"]
    lot = receive(
        tenant_a,
        make_supplier(tenant_a, "FEXP"),
        product,
        "5",
        wh="PF",
        lot_number="EXP-OLD",
        expiry_date=(date.today() - timedelta(days=1)).isoformat(),
    )["lines"][0]["lot_id"]
    cust = tenant_a.ok("post", "/catalog/customers", {"code": "C-EXP", "name": "Client périmé"})
    so = tenant_a.ok(
        "post", "/sales/orders", {"customer_id": cust["id"], "lines": [{"item_id": product["id"], "quantity": "1"}]}
    )
    tenant_a.ok("post", f"/sales/orders/{so['id']}/confirm")
    r = tenant_a.post(
        f"/sales/orders/{so['id']}/shipments",
        {
            "warehouse_id": warehouse_id(tenant_a, "PF"),
            "lines": [{"sales_order_line_id": so["lines"][0]["id"], "quantity": "1", "lot_id": lot}],
        },
    )
    assert r.status_code == 409 and "périmé" in r.text


def test_user_references_must_be_company_members(tenant_a: Tenant, tenant_b: Tenant):
    foreign_user_id = tenant_b.ok("get", "/company/users")[0]["user_id"]
    r = tenant_a.post("/catalog/customers", {"code": "C-REP", "name": "x", "sales_rep_user_id": foreign_user_id})
    assert r.status_code == 422
    nc = tenant_a.ok("post", "/quality/non-conformities", {"severity": "minor", "title": "Membre"})
    r = tenant_a.post(
        f"/quality/non-conformities/{nc['id']}/actions",
        {"description": "Corriger", "responsible_user_id": foreign_user_id},
    )
    assert r.status_code == 422
