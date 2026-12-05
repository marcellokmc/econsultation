"""End-to-end acceptance scenario: reception → stock → OF → consumption → output → QC → release →
sales order → shipment → invoice → traceability & recall simulation."""

from datetime import date, timedelta
from decimal import Decimal

from tests.conftest import Tenant
from tests.helpers import make_item, make_supplier, unit_id, warehouse_id


def test_full_industrial_flow(tenant_a: Tenant, tenant_b: Tenant):
    t = tenant_a
    # --- master data
    arachide = make_item(t, "E2E-ARA", name="Arachide décortiquée", standard_cost="600", shelf_life_days=180)
    sel = make_item(t, "E2E-SEL", name="Sel iodé", standard_cost="300")
    sachet = make_item(t, "E2E-SAC", kind="packaging", unit="u", name="Sachet 500 g", standard_cost="25")
    pate = make_item(
        t,
        "E2E-PATE",
        kind="finished_product",
        unit="u",
        name="Pâte d'arachide 500 g",
        sale_price="1500",
        requires_quality_release=True,
        shelf_life_days=270,
    )
    sup = make_supplier(t, "E2E-F1")
    customer = t.ok(
        "post",
        "/catalog/customers",
        {
            "code": "C-E2E",
            "name": "Supermarché Kwamé",
            "customer_type": "supermarket",
            "city": "Ouagadougou",
            "phone": "+22670000000",
        },
    )
    # recipe: 100 sachets = 49 kg arachide + 1 kg sel + 100 sachets (1% sachet loss)
    recipe = t.ok(
        "post",
        "/recipes",
        {
            "code": "R-E2E",
            "name": "Pâte d'arachide",
            "product_item_id": pate["id"],
            "version": {
                "batch_quantity": "100",
                "lines": [
                    {"item_id": arachide["id"], "quantity": "49"},
                    {"item_id": sel["id"], "quantity": "1000", "unit_id": unit_id(t, "g")},
                    {"item_id": sachet["id"], "quantity": "100", "loss_pct": "1"},
                ],
            },
        },
    )
    t.ok("post", f"/recipe-versions/{recipe['versions'][0]['id']}/approve")

    # --- 1. reception with reception control plan
    rec_plan = t.ok(
        "post",
        "/quality/plans",
        {
            "code": "E2E-REC",
            "name": "Réception arachide",
            "stage": "reception",
            "item_id": arachide["id"],
            "checkpoints": [
                {
                    "name": "Aflatoxines",
                    "value_type": "numeric",
                    "unit": "µg/kg",
                    "max_value": "10",
                    "is_critical": True,
                }
            ],
        },
    )
    rec_plan = t.ok("post", f"/quality/plans/{rec_plan['id']}/validate")
    receipt = t.ok(
        "post",
        "/stock/receipts",
        {
            "supplier_id": sup["id"],
            "warehouse_id": warehouse_id(t, "MP"),
            "delivery_note_ref": "BL-778",
            "lines": [
                {
                    "item_id": arachide["id"],
                    "quantity": "200",
                    "unit_price": "650",
                    "supplier_lot_number": "ARA-2026-11",
                    "expiry_date": str(date.today() + timedelta(days=150)),
                },
                {"item_id": sel["id"], "quantity": "20", "unit_price": "300"},
                {"item_id": sachet["id"], "quantity": "1000", "unit_price": "25"},
            ],
        },
    )
    ara_lot = receipt["lines"][0]["lot_id"]
    t.ok(
        "post",
        "/quality/checks",
        {
            "plan_id": rec_plan["id"],
            "lot_id": ara_lot,
            "results": [{"checkpoint_id": rec_plan["checkpoints"][0]["id"], "numeric_value": "4.2"}],
        },
    )

    # --- 2. production order, consumption (FEFO), output, loss
    order = t.ok(
        "post",
        "/production/orders",
        {
            "product_item_id": pate["id"],
            "planned_quantity": "200",
            "source_warehouse_id": warehouse_id(t, "MP"),
            "output_warehouse_id": warehouse_id(t, "PF"),
        },
    )
    t.ok("post", f"/production/orders/{order['id']}/backflush", {"output_quantity": "200"})
    out = t.ok("post", f"/production/orders/{order['id']}/outputs", {"quantity": "196", "lot_number": "PATE-E2E-01"})
    t.ok(
        "post",
        f"/production/orders/{order['id']}/losses",
        {"quantity": "4", "loss_type": "scrap", "reason": "Sachets mal scellés"},
    )
    t.ok("put", f"/production/orders/{order['id']}/times", {"labor_hours": "12", "energy_kwh": "35"})
    t.ok("post", f"/production/orders/{order['id']}/complete")
    closed = t.ok("post", f"/production/orders/{order['id']}/close")
    assert closed["status"] == "closed" and Decimal(closed["actual_cost"]) > 0
    report = t.ok("get", f"/production/orders/{order['id']}/report")
    assert report["quantities"]["yield_vs_plan_pct"] == 98.0

    # --- 3. finished product: quarantined → cannot ship → QC → release
    pf_plan = t.ok(
        "post",
        "/quality/plans",
        {
            "code": "E2E-PF",
            "name": "Contrôle pâte",
            "stage": "finished_product",
            "item_id": pate["id"],
            "checkpoints": [
                {"name": "Étanchéité sachet", "value_type": "boolean", "expected_bool": True, "is_critical": True}
            ],
        },
    )
    pf_plan = t.ok("post", f"/quality/plans/{pf_plan['id']}/validate")
    so = t.ok(
        "post", "/sales/orders", {"customer_id": customer["id"], "lines": [{"item_id": pate["id"], "quantity": "120"}]}
    )
    assert Decimal(so["total_amount"]) == Decimal("180000.00")  # default sale price 1500
    t.ok("post", f"/sales/orders/{so['id']}/confirm")
    ship_body = {
        "warehouse_id": warehouse_id(t, "PF"),
        "lines": [{"sales_order_line_id": so["lines"][0]["id"], "quantity": "120"}],
    }
    assert t.post(f"/sales/orders/{so['id']}/shipments", ship_body).status_code == 409  # quarantine
    t.ok(
        "post",
        "/quality/checks",
        {
            "plan_id": pf_plan["id"],
            "lot_id": out["lot_id"],
            "results": [{"checkpoint_id": pf_plan["checkpoints"][0]["id"], "bool_value": True}],
        },
    )
    t.ok("post", f"/quality/lots/{out['lot_id']}/decision", {"decision": "released", "reason": "Conforme"})

    # --- 4. shipment + invoice + payment
    shipment = t.ok("post", f"/sales/orders/{so['id']}/shipments", ship_body)
    assert shipment["lines"][0]["lot_id"] == out["lot_id"]
    inv = t.ok("post", f"/sales/shipments/{shipment['id']}/invoice", {"due_days": 30})
    assert Decimal(inv["total_excl_tax"]) == Decimal("180000.00")
    assert Decimal(inv["tax_amount"]) == Decimal("32400.00")
    inv = t.ok("post", f"/sales/invoices/{inv['id']}/payments", {"amount": inv["total_incl_tax"]})
    assert inv["status"] == "paid"
    assert t.post(f"/sales/shipments/{shipment['id']}/invoice", {}).status_code == 409  # no double invoicing

    # --- 5. traceability backward from finished lot
    back = t.ok("get", f"/traceability/lots/{out['lot_id']}/backward")
    assert back["production"]["number"] == order["number"]
    inputs = {i["item_name"]: i for i in back["inputs"]}
    assert inputs["Arachide décortiquée"]["supplier"]["name"] == sup["name"]
    assert inputs["Arachide décortiquée"]["receipt"]["delivery_note_ref"] == "BL-778"
    assert inputs["Arachide décortiquée"]["supplier_lot_number"] == "ARA-2026-11"

    # --- 6. forward + recall simulation from the raw material lot
    fwd = t.ok("get", f"/traceability/lots/{ara_lot}/forward")
    assert fwd["used_in"][0]["number"] == order["number"]
    recall = t.ok("get", f"/traceability/lots/{ara_lot}/recall-simulation")
    assert recall["summary"]["customers_count"] == 1
    assert recall["customers"][0]["name"] == "Supermarché Kwamé"
    assert Decimal(recall["summary"]["quantity_shipped"]) == Decimal("120")
    pate_lot = next(a for a in recall["affected_lots"] if a["lot_id"] == out["lot_id"])
    assert Decimal(pate_lot["in_stock"]) == Decimal("76")
    timeline = t.ok("get", f"/traceability/lots/{out['lot_id']}/timeline")
    assert [e["event_type"] for e in timeline][:1] == ["produced"]
    assert {"quality_check", "released", "shipped"} <= {e["event_type"] for e in timeline}
    assert t.get(f"/traceability/lots/{out['lot_id']}/qrcode.svg").text.startswith("<?xml")

    # --- 7. the other company sees none of it
    assert tenant_b.get(f"/traceability/lots/{ara_lot}/recall-simulation").status_code == 404
    assert tenant_b.get(f"/sales/invoices/{inv['id']}").status_code == 404
    analytics = t.ok("get", "/sales/analytics")
    assert Decimal(analytics["total_excl_tax"]) == Decimal("180000.00")
