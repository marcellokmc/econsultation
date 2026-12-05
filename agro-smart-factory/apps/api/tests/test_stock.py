"""Stock ledger: receipts, FEFO/FIFO, negative-stock protection, transfers, inventories, isolation."""

import threading
from datetime import date, timedelta

from tests.conftest import Tenant
from tests.helpers import available, make_item, make_supplier, receive, unit_id, warehouse_id


def test_receipt_creates_lot_and_movement(tenant_a: Tenant):
    item = make_item(tenant_a, "PIM-01", name="Piment séché")
    sup = make_supplier(tenant_a)
    rec = receive(tenant_a, sup, item, "250", price="1200", expiry_date=str(date.today() + timedelta(days=200)))
    assert rec["number"].startswith("REC-")
    line = rec["lines"][0]
    assert float(line["quantity_base"]) == 250
    assert float(line["unit_cost"]) == 1200
    assert available(tenant_a, item["id"]) == 250
    mv = tenant_a.ok("get", f"/stock/movements?lot_id={line['lot_id']}")
    assert mv["total"] == 1 and mv["items"][0]["movement_type"] == "receipt"


def test_receipt_unit_conversion_and_cost(tenant_a: Tenant):
    item = make_item(tenant_a, "SEL-01", name="Sel")
    sup = make_supplier(tenant_a, "F002")
    # 2 sacs de 50 kg à 15 000 XOF le sac → 100 kg à 300 XOF/kg
    sac = next(u for u in tenant_a.ok("get", "/catalog/units") if u["code"] == "sac50")
    rec = receive(tenant_a, sup, item, "2", price="15000", unit_id=sac["id"])
    assert float(rec["lines"][0]["quantity_base"]) == 100
    assert float(rec["lines"][0]["unit_cost"]) == 300


def test_mass_volume_conversion_refused_without_density(tenant_a: Tenant):
    item = make_item(tenant_a, "HUI-01", name="Huile")
    r = tenant_a.post(
        "/stock/receipts",
        {
            "supplier_id": make_supplier(tenant_a, "F003")["id"],
            "warehouse_id": warehouse_id(tenant_a, "MP"),
            "lines": [{"item_id": item["id"], "quantity": "10", "unit_id": unit_id(tenant_a, "L")}],
        },
    )
    assert r.status_code == 422
    # quality manager validates density → conversion allowed
    tenant_a.ok("put", f"/catalog/items/{item['id']}/density", {"density_kg_per_l": "0.92"})
    r = tenant_a.ok(
        "post",
        "/stock/receipts",
        {
            "supplier_id": make_supplier(tenant_a, "F004")["id"],
            "warehouse_id": warehouse_id(tenant_a, "MP"),
            "lines": [{"item_id": item["id"], "quantity": "10", "unit_id": unit_id(tenant_a, "L")}],
        },
    )
    assert float(r["lines"][0]["quantity_base"]) == 9.2


def test_issue_fefo_and_negative_protection(tenant_a: Tenant):
    item = make_item(tenant_a, "GIN-01", name="Gingembre")
    sup = make_supplier(tenant_a, "F005")
    late = receive(tenant_a, sup, item, "100", expiry_date=str(date.today() + timedelta(days=300)))
    early = receive(tenant_a, sup, item, "50", expiry_date=str(date.today() + timedelta(days=30)))
    mvs = tenant_a.ok(
        "post",
        "/stock/issues",
        {
            "item_id": item["id"],
            "warehouse_id": warehouse_id(tenant_a, "MP"),
            "quantity": "70",
            "reason": "Échantillons labo",
        },
    )
    # FEFO: the lot expiring first is consumed first
    assert mvs[0]["lot_id"] == early["lines"][0]["lot_id"] and float(mvs[0]["quantity"]) == -50
    assert mvs[1]["lot_id"] == late["lines"][0]["lot_id"] and float(mvs[1]["quantity"]) == -20
    assert available(tenant_a, item["id"]) == 80
    r = tenant_a.post(
        "/stock/issues",
        {"item_id": item["id"], "warehouse_id": warehouse_id(tenant_a, "MP"), "quantity": "81", "reason": "Trop"},
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert available(tenant_a, item["id"]) == 80


def test_fifo_strategy(tenant_a: Tenant):
    item = make_item(tenant_a, "MAI-01", name="Maïs", stock_strategy="FIFO")
    sup = make_supplier(tenant_a, "F006")
    first = receive(tenant_a, sup, item, "10", expiry_date=str(date.today() + timedelta(days=300)))
    receive(tenant_a, sup, item, "10", expiry_date=str(date.today() + timedelta(days=20)))
    mvs = tenant_a.ok(
        "post",
        "/stock/issues",
        {"item_id": item["id"], "warehouse_id": warehouse_id(tenant_a, "MP"), "quantity": "5", "reason": "Test FIFO"},
    )
    assert mvs[0]["lot_id"] == first["lines"][0]["lot_id"]


def test_expired_lots_not_allocated(tenant_a: Tenant):
    item = make_item(tenant_a, "ANI-01", name="Anis")
    sup = make_supplier(tenant_a, "F007")
    receive(tenant_a, sup, item, "10", expiry_date=str(date.today() - timedelta(days=1)))
    r = tenant_a.post(
        "/stock/issues",
        {"item_id": item["id"], "warehouse_id": warehouse_id(tenant_a, "MP"), "quantity": "1", "reason": "Test"},
    )
    assert r.status_code == 409
    alerts = tenant_a.ok("get", "/stock/alerts")
    assert any(e["item_id"] == item["id"] and e["expired"] for e in alerts["expiring"])


def test_concurrent_issues_never_go_negative(tenant_a: Tenant, client):
    item = make_item(tenant_a, "CON-01", name="Concurrence")
    sup = make_supplier(tenant_a, "F008")
    rec = receive(tenant_a, sup, item, "10")
    lot_id = rec["lines"][0]["lot_id"]
    wh = warehouse_id(tenant_a, "MP")
    results: list[int] = []

    def worker() -> None:
        r = client.post(
            "/api/v1/stock/issues",
            headers=tenant_a.headers,
            json={"item_id": item["id"], "warehouse_id": wh, "quantity": "3", "lot_id": lot_id, "reason": "concurrent"},
        )
        results.append(r.status_code)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert results.count(201) == 3 and results.count(409) == 3
    assert available(tenant_a, item["id"]) == 1


def test_transfer(tenant_a: Tenant):
    item = make_item(tenant_a, "TRF-01")
    rec = receive(tenant_a, make_supplier(tenant_a, "F009"), item, "40")
    lot_id = rec["lines"][0]["lot_id"]
    tenant_a.ok(
        "post",
        "/stock/transfers",
        {
            "lot_id": lot_id,
            "from_warehouse_id": warehouse_id(tenant_a, "MP"),
            "to_warehouse_id": warehouse_id(tenant_a, "PF"),
            "quantity": "15",
        },
    )
    bal = {b["warehouse_name"]: float(b["quantity"]) for b in tenant_a.ok("get", f"/stock/balances?lot_id={lot_id}")}
    assert bal == {"Magasin matières premières": 25, "Magasin produits finis": 15}
    assert available(tenant_a, item["id"]) == 40


def test_adjustment_requires_permission_and_reason(tenant_a: Tenant, client):
    item = make_item(tenant_a, "ADJ-01")
    rec = receive(tenant_a, make_supplier(tenant_a, "F010"), item, "10")
    body = {
        "lot_id": rec["lines"][0]["lot_id"],
        "warehouse_id": warehouse_id(tenant_a, "MP"),
        "delta": "-2",
        "reason": "Casse",
    }
    operator = tenant_a.add_user("operator")
    assert client.post("/api/v1/stock/adjustments", headers=operator, json=body).status_code == 403
    tenant_a.ok("post", "/stock/adjustments", body)
    assert available(tenant_a, item["id"]) == 8
    assert tenant_a.post("/stock/adjustments", {**body, "reason": ""}).status_code == 422


def test_inventory_count_generates_adjustments(tenant_a: Tenant):
    item = make_item(tenant_a, "INV-01")
    rec = receive(tenant_a, make_supplier(tenant_a, "F011"), item, "100")
    lot_id = rec["lines"][0]["lot_id"]
    inv = tenant_a.ok("post", "/stock/inventories", {"warehouse_id": warehouse_id(tenant_a, "MP")})
    assert any(line["lot_id"] == lot_id for line in inv["lines"])
    # second open inventory on same warehouse refused
    assert tenant_a.post("/stock/inventories", {"warehouse_id": warehouse_id(tenant_a, "MP")}).status_code == 409
    tenant_a.ok(
        "put", f"/stock/inventories/{inv['id']}/counts", {"counts": [{"lot_id": lot_id, "counted_quantity": "97"}]}
    )
    done = tenant_a.ok("post", f"/stock/inventories/{inv['id']}/validate")
    assert done["status"] == "validated"
    assert available(tenant_a, item["id"]) == 97
    types = [m["movement_type"] for m in tenant_a.ok("get", f"/stock/movements?lot_id={lot_id}")["items"]]
    assert "inventory_adjustment" in types


def test_low_stock_alert(tenant_a: Tenant):
    item = make_item(tenant_a, "LOW-01", min_stock="50", reorder_quantity="200")
    receive(tenant_a, make_supplier(tenant_a, "F012"), item, "20")
    low = tenant_a.ok("get", "/stock/alerts")["low_stock"]
    row = next(r for r in low if r["item_id"] == item["id"])
    assert float(row["suggested_quantity"]) == 200


def test_purchase_order_received(tenant_a: Tenant):
    item = make_item(tenant_a, "PO-01")
    sup = make_supplier(tenant_a, "F013")
    po = tenant_a.ok(
        "post",
        "/stock/purchase-orders",
        {
            "supplier_id": sup["id"],
            "order_date": str(date.today()),
            "lines": [{"item_id": item["id"], "quantity": "100", "unit_price": "500"}],
        },
    )
    assert po["number"].startswith("BC-") and float(po["total_amount"]) == 50000
    tenant_a.ok("post", f"/stock/purchase-orders/{po['id']}/send")
    tenant_a.ok(
        "post",
        "/stock/receipts",
        {
            "supplier_id": sup["id"],
            "warehouse_id": warehouse_id(tenant_a, "MP"),
            "purchase_order_id": po["id"],
            "lines": [{"item_id": item["id"], "quantity": "60", "unit_price": "500"}],
        },
    )
    assert tenant_a.ok("get", f"/stock/purchase-orders/{po['id']}")["status"] == "partially_received"


def test_quarantine_lots_not_issued(tenant_a: Tenant):
    item = make_item(tenant_a, "QUA-01", requires_quality_release=True)
    rec = receive(tenant_a, make_supplier(tenant_a, "F014"), item, "10")
    assert rec["lines"][0]["lot"]["quality_status"] == "quarantine"
    r = tenant_a.post(
        "/stock/issues",
        {"item_id": item["id"], "warehouse_id": warehouse_id(tenant_a, "MP"), "quantity": "1", "reason": "Test"},
    )
    assert r.status_code == 409


def test_stock_isolation(tenant_a: Tenant, tenant_b: Tenant):
    item = make_item(tenant_a, "ISO-01")
    rec = receive(tenant_a, make_supplier(tenant_a, "F015"), item, "10")
    lot_id = rec["lines"][0]["lot_id"]
    assert tenant_b.get(f"/catalog/items/{item['id']}").status_code == 404
    assert tenant_b.get(f"/stock/lots/{lot_id}").status_code == 404
    assert tenant_b.get(f"/stock/receipts/{rec['id']}").status_code == 404
    assert all(r["item_id"] != item["id"] for r in tenant_b.ok("get", "/stock/summary"))
    # B tries to issue A's lot from its own warehouse
    r = tenant_b.post(
        "/stock/issues",
        {
            "item_id": item["id"],
            "warehouse_id": warehouse_id(tenant_b, "MP"),
            "quantity": "1",
            "lot_id": lot_id,
            "reason": "vol",
        },
    )
    assert r.status_code == 404
    # B uses A's warehouse id
    r = tenant_b.post(
        "/stock/receipts",
        {
            "supplier_id": make_supplier(tenant_b, "FB1")["id"],
            "warehouse_id": warehouse_id(tenant_a, "MP"),
            "lines": [{"item_id": make_item(tenant_b, "B-1")["id"], "quantity": "1"}],
        },
    )
    assert r.status_code == 404
