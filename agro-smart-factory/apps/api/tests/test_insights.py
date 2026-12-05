"""Documents, industrial costing, dashboard, reports, notifications, search."""

import io
from datetime import date, timedelta
from decimal import Decimal

from openpyxl import load_workbook

from tests.conftest import Tenant
from tests.helpers import create_order, make_item, setup_recipe, warehouse_id


def _produce_and_sell(t: Tenant) -> dict:
    data = setup_recipe(t, "FIN", {"requires_quality_release": False, "shelf_life_days": 365, "sale_price": "3000"})
    order = create_order(t, data, "10")
    t.ok("post", f"/production/orders/{order['id']}/backflush", {"output_quantity": "10"})
    t.ok("post", f"/production/orders/{order['id']}/outputs", {"quantity": "10", "lot_number": "FIN-L1"})
    t.ok("put", f"/production/orders/{order['id']}/times", {"labor_hours": "2", "energy_kwh": "5"})
    t.ok("post", f"/production/orders/{order['id']}/complete")
    t.ok("post", f"/production/orders/{order['id']}/close")
    cust = t.ok("post", "/catalog/customers", {"code": "C-FIN", "name": "Boutique Test", "customer_type": "retailer"})
    so = t.ok(
        "post",
        "/sales/orders",
        {"customer_id": cust["id"], "lines": [{"item_id": data["product"]["id"], "quantity": "4"}]},
    )
    t.ok("post", f"/sales/orders/{so['id']}/confirm")
    sh = t.ok(
        "post",
        f"/sales/orders/{so['id']}/shipments",
        {
            "warehouse_id": warehouse_id(t, "PF"),
            "lines": [{"sales_order_line_id": so["lines"][0]["id"], "quantity": "4"}],
        },
    )
    t.ok("post", f"/sales/shipments/{sh['id']}/invoice", {"due_days": 30})
    return {**data, "order": order}


def test_finance_costing_and_margin(tenant_a: Tenant) -> None:
    data = _produce_and_sell(tenant_a)
    report = tenant_a.ok("get", f"/production/orders/{data['order']['id']}/report")
    s = tenant_a.ok("get", "/finance/summary")
    assert s["closed_orders"] == 1
    assert Decimal(s["materials"]) == Decimal(report["costs"]["materials_actual"])
    assert Decimal(s["revenue"]) == Decimal("12000.00")
    unit = Decimal(report["costs"]["actual_unit_cost"])
    assert abs(Decimal(s["cost_of_goods_sold"]) - (unit * 4)) < Decimal("0.05")
    assert Decimal(s["gross_margin"]) == Decimal(s["revenue"]) - Decimal(s["cost_of_goods_sold"])
    assert "SYSCOHADA" in s["disclaimer"]
    pc = tenant_a.ok("get", "/finance/product-costs")
    assert len(pc) == 1 and pc[0]["sale_price"] == "3000.0000" and pc[0]["sale_price_source"] == "invoiced"
    assert pc[0]["actual_unit_cost"] == report["costs"]["actual_unit_cost"]
    oc = tenant_a.ok("get", "/finance/order-costs")
    assert oc[0]["number"] == data["order"]["number"]
    # a past window without data
    old = tenant_a.ok("get", "/finance/summary?date_from=2020-01-01&date_to=2020-01-31")
    assert old["closed_orders"] == 0 and old["gross_margin_pct"] is None


def test_finance_requires_permission(tenant_a: Tenant) -> None:
    op = tenant_a.add_user("operator")
    assert tenant_a.client.get("/api/v1/finance/summary", headers=op).status_code == 403


def test_dashboard_sections_and_permissions(tenant_a: Tenant) -> None:
    _produce_and_sell(tenant_a)
    make_item(tenant_a, "LOW-1", min_stock="50", name="Sel iodé")
    d = tenant_a.ok("get", "/dashboard/summary?days=7")
    assert d["production"]["orders_completed"] == 1
    assert len(d["production"]["produced_by_day"]) == 7
    assert Decimal(d["sales"]["revenue"]) == Decimal("12000.00")
    assert d["stock"]["low_stock_count"] >= 1
    assert any(a["category"] == "stock" for a in d["alerts"])
    hr = tenant_a.add_user("hr")
    d2 = tenant_a.client.get("/api/v1/dashboard/summary", headers=hr).json()
    assert d2["sales"] is None and d2["production"] is None and d2["stock"] is None


def test_reports_json_xlsx_pdf(tenant_a: Tenant) -> None:
    _produce_and_sell(tenant_a)
    j = tenant_a.ok("get", "/reports/management")
    titles = [s["title"] for s in j["sections"]]
    assert "Coûts industriels et marge" in titles and "Coût de revient par produit" in titles
    r = tenant_a.get("/reports/monthly?format=xlsx")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxml")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.active["A1"].value == "Rapport mensuel"
    r = tenant_a.get("/reports/production?format=pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    past = tenant_a.ok("get", "/reports/weekly?date_from=2020-01-01&date_to=2020-01-07")
    assert past["period"] == {"from": "2020-01-01", "to": "2020-01-07"}
    assert tenant_a.get("/reports/unknown").status_code == 422
    assert tenant_a.get("/reports/daily?date_from=2026-01-10&date_to=2026-01-01").status_code == 422


def test_reports_filtered_by_permission(tenant_a: Tenant) -> None:
    qm = tenant_a.add_user("quality_manager")  # reports.read but no finance.read
    j = tenant_a.client.get("/api/v1/reports/management", headers=qm)
    assert j.status_code == 200
    titles = [s["title"] for s in j.json()["sections"]]
    assert "Qualité" in titles and "Coûts industriels et marge" not in titles
    hr = tenant_a.add_user("hr")  # no reports.read
    assert tenant_a.client.get("/api/v1/reports/daily", headers=hr).status_code == 403


def test_documents_versions_download_and_logs(tenant_a: Tenant, tenant_b: Tenant) -> None:
    files = {"file": ("procédure nettoyage.pdf", b"%PDF-1.4 synthetic v1", "application/pdf")}
    r = tenant_a.post(
        "/documents", None, data={"code": "PRP-01", "title": "Nettoyage broyeur", "doc_type": "procedure"}, files=files
    )
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["current_version"] == 1 and doc["versions"][0]["filename"] == "procédure nettoyage.pdf"
    r = tenant_a.post(
        f"/documents/{doc['id']}/versions",
        None,
        data={"change_notes": "Ajout étape 4"},
        files={"file": ("v2.pdf", b"%PDF-1.4 synthetic v2", "application/pdf")},
    )
    assert r.status_code == 201 and r.json()["current_version"] == 2
    dl = tenant_a.get(f"/documents/{doc['id']}/versions/1/download")
    assert dl.status_code == 200 and dl.content == b"%PDF-1.4 synthetic v1"
    logs = tenant_a.ok("get", f"/documents/{doc['id']}/access-logs")
    assert any(entry["action"] == "download" for entry in logs)
    # duplicate code / forbidden extension / cross-tenant
    assert (
        tenant_a.post(
            "/documents", None, data={"code": "PRP-01", "title": "Doublon", "doc_type": "procedure"}, files=files
        ).status_code
        == 409
    )
    bad = {"file": ("script.exe", b"MZ", "application/octet-stream")}
    assert (
        tenant_a.post(
            "/documents", None, data={"code": "X-1", "title": "Exe", "doc_type": "other"}, files=bad
        ).status_code
        == 422
    )
    assert tenant_b.get(f"/documents/{doc['id']}").status_code == 404
    assert tenant_b.get(f"/documents/{doc['id']}/versions/1/download").status_code == 404
    # archive blocks new versions and hides from default list
    tenant_a.ok("post", f"/documents/{doc['id']}/archive")
    assert (
        tenant_a.post(
            f"/documents/{doc['id']}/versions", None, files={"file": ("v3.pdf", b"%PDF v3", "application/pdf")}
        ).status_code
        == 409
    )
    assert tenant_a.ok("get", "/documents")["total"] == 0
    assert tenant_a.ok("get", "/documents?include_archived=true")["total"] == 1


def test_notifications_refresh_dedup_and_read(tenant_a: Tenant, tenant_b: Tenant) -> None:
    make_item(tenant_a, "LOW-N", min_stock="10", name="Sachet kraft")
    assert tenant_a.ok("post", "/notifications/refresh")["count"] >= 1
    assert tenant_a.ok("post", "/notifications/refresh")["count"] == 0  # deduplicated
    items = tenant_a.ok("get", "/notifications?unread=true")
    assert items and items[0]["category"] == "stock"
    tenant_a.ok("post", f"/notifications/{items[0]['id']}/read")
    assert tenant_b.post(f"/notifications/{items[0]['id']}/read").status_code == 404
    assert tenant_b.ok("get", "/notifications") == []
    tenant_a.ok("post", "/notifications/read-all")
    assert tenant_a.ok("get", "/notifications?unread=true") == []
    hr = tenant_a.add_user("hr")  # no stock.read: stock alerts are hidden
    assert tenant_a.client.get("/api/v1/notifications", headers=hr).json() == []


def test_global_search_scoped(tenant_a: Tenant, tenant_b: Tenant) -> None:
    make_item(tenant_a, "SRCH-01", name="Gingembre séché")
    res = tenant_a.ok("get", "/search?q=gingem")
    assert res[0]["type"] == "item" and res[0]["label"] == "Gingembre séché"
    assert tenant_b.ok("get", "/search?q=gingem") == []
    assert tenant_a.get("/search?q=g").status_code == 422


def test_maintenance_cost_in_finance(tenant_a: Tenant) -> None:
    m = tenant_a.ok("post", "/maintenance/machines", {"code": "M-F", "name": "Ensacheuse"})
    mo = tenant_a.ok(
        "post", "/maintenance/orders", {"machine_id": m["id"], "order_type": "corrective", "title": "Courroie"}
    )
    tenant_a.ok("post", f"/maintenance/orders/{mo['id']}/complete", {"labor_cost": "4000", "external_cost": "1000"})
    s = tenant_a.ok("get", f"/finance/summary?date_from={date.today() - timedelta(days=1)}")
    assert s["maintenance"] == "5000.00"
