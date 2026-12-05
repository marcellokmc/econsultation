"""Synthetic master-data builders used across tests."""

from typing import Any

from tests.conftest import Tenant


def unit_id(t: Tenant, code: str) -> str:
    return next(u["id"] for u in t.ok("get", "/catalog/units") if u["code"] == code)


def warehouse_id(t: Tenant, code: str) -> str:
    return next(w["id"] for w in t.ok("get", "/catalog/warehouses") if w["code"] == code)


def make_item(t: Tenant, code: str, kind: str = "raw_material", unit: str = "kg", **kw: Any) -> dict[str, Any]:
    body = {
        "code": code,
        "name": kw.pop("name", f"Article {code}"),
        "kind": kind,
        "base_unit_id": unit_id(t, unit),
        **kw,
    }
    return t.ok("post", "/catalog/items", body)


def make_supplier(t: Tenant, code: str = "F001") -> dict[str, Any]:
    return t.ok("post", "/catalog/suppliers", {"code": code, "name": f"Fournisseur {code}", "is_approved": True})


def receive(
    t: Tenant, supplier: dict, item: dict, qty: str, price: str = "1000", wh: str = "MP", **line: Any
) -> dict[str, Any]:
    return t.ok(
        "post",
        "/stock/receipts",
        {
            "supplier_id": supplier["id"],
            "warehouse_id": warehouse_id(t, wh),
            "lines": [{"item_id": item["id"], "quantity": qty, "unit_price": price, **line}],
        },
    )


def available(t: Tenant, item_id: str) -> float:
    row = next(r for r in t.ok("get", "/stock/summary") if r["item_id"] == item_id)
    return float(row["available"])


def setup_recipe(t: Tenant, prefix: str = "CUR", product_kwargs: dict | None = None) -> dict[str, Any]:
    """Curry powder: 10 kg batch = 6 kg piment + 4 kg coriandre (2% loss) ; packaged in sachets? (mass only)."""
    piment = make_item(t, f"{prefix}-PIM", name="Piment", standard_cost="1000", shelf_life_days=365)
    coriandre = make_item(t, f"{prefix}-COR", name="Coriandre", standard_cost="500", shelf_life_days=365)
    product = make_item(
        t,
        f"{prefix}-PF",
        kind="finished_product",
        name="Curry en poudre",
        **(product_kwargs or {"requires_quality_release": True, "shelf_life_days": 365}),
    )
    recipe = t.ok(
        "post",
        "/recipes",
        {
            "code": f"R-{prefix}",
            "name": "Curry",
            "product_item_id": product["id"],
            "version": {
                "batch_quantity": "10",
                "expected_yield_pct": "98",
                "lines": [
                    {"item_id": piment["id"], "quantity": "6"},
                    {"item_id": coriandre["id"], "quantity": "4000", "unit_id": unit_id(t, "g"), "loss_pct": "2"},
                ],
            },
        },
    )
    version = recipe["versions"][0]
    t.ok("post", f"/recipe-versions/{version['id']}/approve")
    sup = make_supplier(t, f"S-{prefix}")
    lot_p = receive(t, sup, piment, "100", price="1100")
    lot_c = receive(t, sup, coriandre, "100", price="450")
    return {
        "piment": piment,
        "coriandre": coriandre,
        "product": product,
        "recipe": recipe,
        "version": version,
        "supplier": sup,
        "receipt_piment": lot_p,
        "receipt_coriandre": lot_c,
    }


def create_order(t: Tenant, data: dict[str, Any], qty: str = "50") -> dict[str, Any]:
    return t.ok(
        "post",
        "/production/orders",
        {
            "product_item_id": data["product"]["id"],
            "planned_quantity": qty,
            "source_warehouse_id": warehouse_id(t, "MP"),
            "output_warehouse_id": warehouse_id(t, "PF"),
        },
    )
