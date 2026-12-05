"""Recipes (versioning, approval, cost) and manufacturing orders (consumption, output, yield, costs)."""

from decimal import Decimal

from tests.conftest import Tenant
from tests.helpers import available, create_order, make_item, setup_recipe


def test_recipe_versioning_and_immutability(tenant_a: Tenant):
    d = setup_recipe(tenant_a, "RV")
    v1 = d["version"]
    assert float(next(li for li in v1["lines"] if li["item_id"] == d["coriandre"]["id"])["quantity_base"]) == 4
    # approved version is frozen
    r = tenant_a.put(
        f"/recipe-versions/{v1['id']}",
        {"batch_quantity": "10", "lines": [{"item_id": d["piment"]["id"], "quantity": "10"}]},
    )
    assert r.status_code == 409
    v2 = tenant_a.ok(
        "post",
        f"/recipes/{d['recipe']['id']}/versions",
        {
            "batch_quantity": "10",
            "change_notes": "Plus de piment",
            "lines": [
                {"item_id": d["piment"]["id"], "quantity": "7"},
                {"item_id": d["coriandre"]["id"], "quantity": "3"},
            ],
        },
    )
    assert v2["version"] == 2 and v2["status"] == "draft"
    tenant_a.ok("post", f"/recipe-versions/{v2['id']}/approve")
    recipe = tenant_a.ok("get", f"/recipes/{d['recipe']['id']}")
    assert [v["status"] for v in recipe["versions"]] == ["archived", "approved"]


def test_recipe_theoretical_cost(tenant_a: Tenant):
    d = setup_recipe(tenant_a, "RC")
    cost = tenant_a.ok("get", f"/recipe-versions/{d['version']['id']}/cost")
    # 6 kg × 1000 + 4 kg × 1.02 × 500 = 6000 + 2040 = 8040 per 10 kg batch
    assert Decimal(cost["batch_cost"]) == Decimal("8040.00")
    assert Decimal(cost["unit_cost"]) == Decimal("804.0000")


def test_recipe_validation(tenant_a: Tenant):
    raw = make_item(tenant_a, "RVX-1")
    r = tenant_a.post(
        "/recipes",
        {
            "code": "BAD",
            "name": "x",
            "product_item_id": raw["id"],
            "version": {"batch_quantity": "1", "lines": [{"item_id": raw["id"], "quantity": "1"}]},
        },
    )
    assert r.status_code == 422  # raw material cannot be a recipe product


def test_order_requires_approved_recipe(tenant_a: Tenant):
    product = make_item(tenant_a, "NOREC", kind="finished_product")
    r = tenant_a.post(
        "/production/orders",
        {
            "product_item_id": product["id"],
            "planned_quantity": "10",
            "source_warehouse_id": tenant_a.ok("get", "/catalog/warehouses")[0]["id"],
            "output_warehouse_id": tenant_a.ok("get", "/catalog/warehouses")[0]["id"],
        },
    )
    assert r.status_code == 422


def test_full_order_cycle_with_yield_and_costs(tenant_a: Tenant):
    tenant_a.ok(
        "put",
        "/company/settings",
        {"labor_rate_per_hour": 1000, "energy_cost_per_kwh": 100, "overhead_rate_pct": 10, "machine_rate_per_hour": 0},
    )
    d = setup_recipe(tenant_a, "FO")
    order = create_order(tenant_a, d, "50")
    assert order["number"].startswith("OF-") and order["status"] == "planned"
    # consume: piment 31 kg (theory 30), coriandre via backflush-like explicit quantity 20.4
    tenant_a.ok(
        "post", f"/production/orders/{order['id']}/consumptions", {"item_id": d["piment"]["id"], "quantity": "31"}
    )
    tenant_a.ok(
        "post", f"/production/orders/{order['id']}/consumptions", {"item_id": d["coriandre"]["id"], "quantity": "20.4"}
    )
    assert available(tenant_a, d["piment"]["id"]) == 69
    out = tenant_a.ok("post", f"/production/orders/{order['id']}/outputs", {"quantity": "48"})
    tenant_a.ok(
        "post",
        f"/production/orders/{order['id']}/losses",
        {"quantity": "2.5", "loss_type": "process_loss", "reason": "Poussières de broyage"},
    )
    tenant_a.ok("put", f"/production/orders/{order['id']}/times", {"labor_hours": "8", "energy_kwh": "40"})
    # finished lot in quarantine → not available yet
    lot = tenant_a.ok("get", f"/stock/lots/{out['lot_id']}")
    assert lot["quality_status"] == "quarantine" and lot["production_order_id"] == order["id"]
    rep = tenant_a.ok("get", f"/production/orders/{order['id']}/report")
    q = rep["quantities"]
    assert float(q["produced"]) == 48 and q["yield_vs_plan_pct"] == 96.0
    assert q["material_yield_pct"] == round(48 / 51.4 * 100, 4)
    pim = next(m for m in rep["materials"] if m["item_id"] == d["piment"]["id"])
    assert float(pim["theoretical_for_actual_output"]) == 28.8 and float(pim["actual"]) == 31
    c = rep["costs"]
    # actual materials: 31×1100 + 20.4×450 = 34100 + 9180 = 43280 ; labor 8000 ; energy 4000
    assert Decimal(c["materials_actual"]) == Decimal("43280.00")
    assert Decimal(c["labor"]) == Decimal("8000.00") and Decimal(c["energy"]) == Decimal("4000.00")
    assert Decimal(c["actual_total"]) == Decimal("60808.00")  # 55280 × 1.10
    assert Decimal(c["actual_unit_cost"]) == Decimal("1266.8333")
    # close requires completed
    assert tenant_a.post(f"/production/orders/{order['id']}/close").status_code == 409
    tenant_a.ok("post", f"/production/orders/{order['id']}/complete")
    closed = tenant_a.ok("post", f"/production/orders/{order['id']}/close")
    assert closed["status"] == "closed" and Decimal(closed["actual_cost"]) == Decimal("60808.00")
    assert Decimal(tenant_a.ok("get", f"/stock/lots/{out['lot_id']}")["unit_cost"]) == Decimal("1266.8333")
    # closed order is frozen
    r = tenant_a.post(f"/production/orders/{order['id']}/consumptions", {"item_id": d["piment"]["id"], "quantity": "1"})
    assert r.status_code == 409


def test_backflush_consumes_theoretical(tenant_a: Tenant):
    d = setup_recipe(tenant_a, "BF")
    order = create_order(tenant_a, d, "20")
    cons = tenant_a.ok("post", f"/production/orders/{order['id']}/backflush", {"output_quantity": "20"})
    by_item = {c["item_id"]: float(c["quantity"]) for c in cons}
    assert by_item == {d["piment"]["id"]: 12.0, d["coriandre"]["id"]: 8.16}


def test_insufficient_stock_blocks_consumption(tenant_a: Tenant):
    d = setup_recipe(tenant_a, "IS")
    order = create_order(tenant_a, d, "1000")
    r = tenant_a.post(f"/production/orders/{order['id']}/backflush", {"output_quantity": "1000"})
    assert r.status_code == 409
    assert available(tenant_a, d["piment"]["id"]) == 100  # transaction rolled back entirely


def test_operator_permissions(tenant_a: Tenant, client):
    d = setup_recipe(tenant_a, "OP")
    order = create_order(tenant_a, d, "10")
    op = tenant_a.add_user("operator")
    # operator can execute but not create orders, close or read recipes
    r = client.post(
        f"/api/v1/production/orders/{order['id']}/consumptions",
        headers=op,
        json={"item_id": d["piment"]["id"], "quantity": "1"},
    )
    assert r.status_code == 201
    assert client.get(f"/api/v1/recipes/{d['recipe']['id']}", headers=op).status_code == 403
    assert client.post(f"/api/v1/production/orders/{order['id']}/close", headers=op).status_code == 403
    rep = client.get(f"/api/v1/production/orders/{order['id']}/report", headers=op).json()
    assert "costs" not in rep  # cost data hidden without finance/recipes permission


def test_cancel_only_without_movements(tenant_a: Tenant):
    d = setup_recipe(tenant_a, "CA")
    o1 = create_order(tenant_a, d, "10")
    assert tenant_a.ok("post", f"/production/orders/{o1['id']}/cancel", {"reason": "Erreur"})["status"] == "cancelled"
    o2 = create_order(tenant_a, d, "10")
    tenant_a.ok("post", f"/production/orders/{o2['id']}/consumptions", {"item_id": d["piment"]["id"], "quantity": "1"})
    assert tenant_a.post(f"/production/orders/{o2['id']}/cancel", {"reason": "Erreur"}).status_code == 409


def test_recipes_isolated(tenant_a: Tenant, tenant_b: Tenant):
    d = setup_recipe(tenant_a, "ISO")
    assert tenant_b.get(f"/recipes/{d['recipe']['id']}").status_code == 404
    assert tenant_b.get(f"/recipe-versions/{d['version']['id']}/cost").status_code == 404
    assert tenant_b.ok("get", "/recipes")["total"] == 0
    order = create_order(tenant_a, d, "5")
    assert tenant_b.get(f"/production/orders/{order['id']}/report").status_code == 404
