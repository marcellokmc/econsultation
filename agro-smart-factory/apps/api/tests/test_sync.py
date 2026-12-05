"""Offline sync: idempotency, per-operation isolation, conflicts, forbidden ops, permissions, tenancy."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from tests.conftest import Tenant
from tests.helpers import available, create_order, make_item, make_supplier, setup_recipe, warehouse_id


def _op(op_type: str, payload: dict[str, Any], minutes_ago: int = 5, op_id: str | None = None) -> dict[str, Any]:
    return {
        "client_op_id": op_id or str(uuid.uuid4()),
        "op_type": op_type,
        "payload": payload,
        "client_timestamp": (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat(),
    }


def test_snapshot_scoped_to_permissions(tenant_a: Tenant) -> None:
    make_item(tenant_a, "SNAP-1", name="Arachide")
    s = tenant_a.ok("get", "/sync/snapshot")
    assert any(i["code"] == "SNAP-1" for i in s["items"]) and s["units"] and s["warehouses"]
    assert "stock.receipt" in s["allowed_op_types"] and "quality.release" in s["forbidden_offline"]
    hr = tenant_a.add_user("hr")
    s2 = tenant_a.client.get("/api/v1/sync/snapshot", headers=hr).json()
    assert s2["items"] == [] and s2["lots"] == [] and s2["allowed_op_types"] == ["hr.attendance"]
    assert all("hourly_cost" not in e for e in s2["employees"])


def test_batch_applies_in_order_and_replay_is_idempotent(tenant_a: Tenant) -> None:
    data = setup_recipe(tenant_a, "SYN")
    order = create_order(tenant_a, data, "10")
    sup = make_supplier(tenant_a, "F-SYN")
    before = available(tenant_a, data["piment"]["id"])
    ops = [
        _op(
            "stock.receipt",
            {
                "supplier_id": sup["id"],
                "warehouse_id": warehouse_id(tenant_a, "MP"),
                "lines": [{"item_id": data["piment"]["id"], "quantity": "20", "unit_price": "1000"}],
            },
            minutes_ago=30,
        ),
        _op(
            "production.consume",
            {"order_id": order["id"], "item_id": data["piment"]["id"], "quantity": "6"},
            minutes_ago=20,
        ),
        _op(
            "production.output", {"order_id": order["id"], "quantity": "9.8", "lot_number": "SYN-OFF-1"}, minutes_ago=10
        ),
    ]
    r = tenant_a.ok("post", "/sync/operations", {"operations": list(reversed(ops))})  # sent out of order
    assert [x["status"] for x in r["results"]] == ["applied", "applied", "applied"]
    assert available(tenant_a, data["piment"]["id"]) == before + 20 - 6
    # network drop: the terminal resends the same batch → nothing is applied twice
    r2 = tenant_a.ok("post", "/sync/operations", {"operations": ops})
    assert all(x["status"] == "duplicate" and x["original_status"] == "applied" for x in r2["results"])
    assert r2["results"][2]["result"]["quantity"] == r["results"][2]["result"]["quantity"]
    assert available(tenant_a, data["piment"]["id"]) == before + 20 - 6
    # the offline output stays in quarantine: sync never releases a lot
    lot = next(x for x in tenant_a.ok("get", "/sync/snapshot")["lots"] if x["lot_number"] == "SYN-OFF-1")
    assert lot["quality_status"] == "quarantine" and lot["usable"] is False


def test_failures_are_isolated_per_operation(tenant_a: Tenant) -> None:
    data = setup_recipe(tenant_a, "ISO")
    order = create_order(tenant_a, data, "10")
    ops = [
        _op("production.consume", {"order_id": order["id"], "item_id": data["piment"]["id"], "quantity": "99999"}),
        _op("production.loss", {"order_id": order["id"], "quantity": "0.5", "loss_type": "spill"}),
        _op("quality.release", {"lot_id": str(uuid.uuid4())}),
        _op("stock.adjustment", {"quantity": "-5"}),
        _op("production.loss", {"order_id": order["id"], "quantity": "-1", "loss_type": "spill"}),
        _op(
            "energy.reading",
            {
                "resource_type": "electricity",
                "quantity": "10",
                "unit": "kWh",
                "period_start": "2026-12-01",
                "period_end": "2026-12-01",
            },
            minutes_ago=-60,
        ),
    ]
    res = tenant_a.ok("post", "/sync/operations", {"operations": ops})["results"]
    by_id = {x["client_op_id"]: x for x in res}
    get = lambda i: by_id[ops[i]["client_op_id"]]  # noqa: E731
    assert get(0)["status"] == "rejected" and get(0)["error_code"] == "insufficient_stock"
    assert get(1)["status"] == "applied"
    assert get(2)["error_code"] == "forbidden_offline" and get(3)["error_code"] == "forbidden_offline"
    assert get(4)["error_code"] == "validation_failed"
    assert get(5)["error_code"] == "invalid_timestamp"
    # a rejected op replayed stays rejected (duplicate of the original outcome), never re-executed
    again = tenant_a.ok("post", "/sync/operations", {"operations": [ops[0]]})["results"][0]
    assert again["status"] == "duplicate" and again["original_status"] == "rejected"


def test_conflict_on_closed_order_and_permissions(tenant_a: Tenant) -> None:
    data = setup_recipe(tenant_a, "CNF")
    order = create_order(tenant_a, data, "10")
    tenant_a.ok("post", f"/production/orders/{order['id']}/cancel", {"reason": "Annulé au bureau"})
    r = tenant_a.ok(
        "post",
        "/sync/operations",
        {"operations": [_op("production.loss", {"order_id": order["id"], "quantity": "1", "loss_type": "scrap"})]},
    )
    assert r["results"][0]["status"] == "rejected" and r["results"][0]["error_code"] == "conflict"
    op_user = tenant_a.add_user("operator")  # no stock.write
    sup = make_supplier(tenant_a, "F-CNF")
    body = {
        "operations": [
            _op(
                "stock.receipt",
                {
                    "supplier_id": sup["id"],
                    "warehouse_id": warehouse_id(tenant_a, "MP"),
                    "lines": [{"item_id": data["piment"]["id"], "quantity": "1", "unit_price": "1"}],
                },
            )
        ]
    }
    res = tenant_a.client.post("/api/v1/sync/operations", headers=op_user, json=body).json()["results"][0]
    assert res["status"] == "rejected" and res["error_code"] == "permission_denied"


def test_sync_tenant_isolation(tenant_a: Tenant, tenant_b: Tenant) -> None:
    data = setup_recipe(tenant_a, "TEN")
    order = create_order(tenant_a, data, "10")
    shared_id = str(uuid.uuid4())
    loss = {"order_id": order["id"], "quantity": "1", "loss_type": "scrap"}
    rb = tenant_b.ok("post", "/sync/operations", {"operations": [_op("production.loss", loss, op_id=shared_id)]})
    assert rb["results"][0]["status"] == "rejected" and rb["results"][0]["error_code"] == "not_found"
    # same client_op_id in another tenant is a different operation
    ra = tenant_a.ok("post", "/sync/operations", {"operations": [_op("production.loss", loss, op_id=shared_id)]})
    assert ra["results"][0]["status"] == "applied"
    assert tenant_b.ok("get", "/sync/snapshot")["open_orders"] == []


def test_batch_limits(tenant_a: Tenant) -> None:
    assert tenant_a.post("/sync/operations", {"operations": []}).status_code == 422
    too_many = [_op("hr.attendance", {}) for _ in range(101)]
    assert tenant_a.post("/sync/operations", {"operations": too_many}).status_code == 422
