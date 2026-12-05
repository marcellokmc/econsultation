"""Upstream / downstream traceability graph derived from receipts, production and shipments; recall simulation."""

import io
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any

import segno
from barcode import Code128
from barcode.writer import SVGWriter
from sqlalchemy import select

from app.core.context import TenantContext
from app.models.catalog import Customer
from app.models.operations import Shipment, ShipmentLine, TraceabilityEvent
from app.models.production import ProductionConsumption, ProductionOrder, ProductionRecord
from app.models.stock import Receipt, ReceiptLine, StockLot
from app.services.common import get_owned
from app.services.stock import lot_balances

MAX_DEPTH = 12
ZERO = Decimal("0")


def _lot_info(lot: StockLot) -> dict[str, Any]:
    return {
        "lot_id": lot.id,
        "lot_number": lot.lot_number,
        "item_id": lot.item_id,
        "item_code": lot.item.code,
        "item_name": lot.item.name,
        "kind": lot.item.kind,
        "unit": lot.item.base_unit.code,
        "origin": lot.origin,
        "quality_status": lot.quality_status,
        "expiry_date": lot.expiry_date,
        "received_at": lot.received_at,
        "manufactured_at": lot.manufactured_at,
        "supplier": {"id": lot.supplier.id, "name": lot.supplier.name} if lot.supplier else None,
        "supplier_lot_number": lot.supplier_lot_number,
    }


def _receipt_of(ctx: TenantContext, lot: StockLot) -> dict[str, Any] | None:
    line = ctx.db.scalars(select(ReceiptLine).where(ReceiptLine.lot_id == lot.id)).first()
    if line is None:
        return None
    receipt = ctx.db.get(Receipt, line.receipt_id)
    assert receipt is not None
    return {
        "receipt_id": receipt.id,
        "number": receipt.number,
        "received_at": receipt.received_at,
        "quantity": line.quantity_base,
        "delivery_note_ref": receipt.delivery_note_ref,
        "supplier": receipt.supplier.name,
    }


def backward(
    ctx: TenantContext, lot_id: uuid.UUID, depth: int = 0, seen: set[uuid.UUID] | None = None
) -> dict[str, Any]:
    """Where does this lot come from? (supplier receipts, production inputs recursively)."""
    seen = seen if seen is not None else set()
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    node: dict[str, Any] = {**_lot_info(lot), "receipt": _receipt_of(ctx, lot), "production": None, "inputs": []}
    if lot.id in seen or depth >= MAX_DEPTH:
        return node
    seen.add(lot.id)
    if lot.production_order_id:
        order = ctx.db.get(ProductionOrder, lot.production_order_id)
        assert order is not None
        node["production"] = {
            "order_id": order.id,
            "number": order.number,
            "status": order.status,
            "actual_start": order.actual_start,
            "actual_end": order.actual_end,
        }
        cons = ctx.db.scalars(
            select(ProductionConsumption).where(ProductionConsumption.production_order_id == order.id)
        )
        grouped: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
        for c in cons:
            grouped[c.lot_id] += c.quantity
        for input_lot_id, qty in grouped.items():
            child = backward(ctx, input_lot_id, depth + 1, seen)
            child["quantity_used"] = qty
            node["inputs"].append(child)
    return node


def forward(
    ctx: TenantContext, lot_id: uuid.UUID, depth: int = 0, seen: set[uuid.UUID] | None = None
) -> dict[str, Any]:
    """Where did this lot go? (production orders → output lots recursively, shipments → customers)."""
    seen = seen if seen is not None else set()
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    node: dict[str, Any] = {**_lot_info(lot), "used_in": [], "shipments": []}
    if lot.id in seen or depth >= MAX_DEPTH:
        return node
    seen.add(lot.id)
    cons = list(ctx.db.scalars(select(ProductionConsumption).where(ProductionConsumption.lot_id == lot.id)))
    by_order: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for c in cons:
        by_order[c.production_order_id] += c.quantity
    for order_id, qty in by_order.items():
        order = ctx.db.get(ProductionOrder, order_id)
        assert order is not None
        outputs = ctx.db.scalars(select(ProductionRecord).where(ProductionRecord.production_order_id == order_id))
        node["used_in"].append(
            {
                "order_id": order.id,
                "number": order.number,
                "quantity_used": qty,
                "outputs": [forward(ctx, rec_lot, depth + 1, seen) for rec_lot in {r.lot_id for r in outputs}],
            }
        )
    for sl in ctx.db.scalars(select(ShipmentLine).where(ShipmentLine.lot_id == lot.id)):
        sh = ctx.db.get(Shipment, sl.shipment_id)
        assert sh is not None
        node["shipments"].append(
            {
                "shipment_id": sh.id,
                "number": sh.number,
                "shipped_at": sh.shipped_at,
                "quantity": sl.quantity,
                "customer": {
                    "id": sh.customer.id,
                    "name": sh.customer.name,
                    "phone": sh.customer.phone,
                    "city": sh.customer.city,
                },
            }
        )
    return node


def _flatten_forward(node: dict[str, Any], out: dict[uuid.UUID, dict[str, Any]]) -> None:
    out[node["lot_id"]] = node
    for usage in node["used_in"]:
        for child in usage["outputs"]:
            _flatten_forward(child, out)


def recall_simulation(ctx: TenantContext, lot_id: uuid.UUID) -> dict[str, Any]:
    """Every downstream lot, where it is stocked, which customers received what."""
    tree = forward(ctx, lot_id)
    lots: dict[uuid.UUID, dict[str, Any]] = {}
    _flatten_forward(tree, lots)
    affected = []
    customers: dict[uuid.UUID, dict[str, Any]] = {}
    total_in_stock = ZERO
    total_shipped = ZERO
    orders: set[str] = set()
    for lid, node in lots.items():
        stock = lot_balances(ctx, lot_id=lid)
        in_stock = sum((r["quantity"] for r in stock), ZERO)
        shipped = sum((s["quantity"] for s in node["shipments"]), ZERO)
        total_in_stock += in_stock
        total_shipped += shipped
        for usage in node["used_in"]:
            orders.add(usage["number"])
        affected.append(
            {
                "lot_id": lid,
                "lot_number": node["lot_number"],
                "item_name": node["item_name"],
                "kind": node["kind"],
                "unit": node["unit"],
                "quality_status": node["quality_status"],
                "in_stock": in_stock,
                "locations": [{"warehouse": r["warehouse_name"], "quantity": r["quantity"]} for r in stock],
                "shipped": shipped,
            }
        )
        for s in node["shipments"]:
            c = customers.setdefault(s["customer"]["id"], {**s["customer"], "shipments": [], "total_quantity": ZERO})
            c["shipments"].append(
                {
                    "number": s["number"],
                    "shipped_at": s["shipped_at"],
                    "lot_number": node["lot_number"],
                    "quantity": s["quantity"],
                }
            )
            c["total_quantity"] += s["quantity"]
    return {
        "source_lot": {k: tree[k] for k in ("lot_id", "lot_number", "item_name", "kind", "supplier")},
        "affected_lots": affected,
        "production_orders": sorted(orders),
        "customers": sorted(customers.values(), key=lambda c: c["name"]),
        "summary": {
            "lots_count": len(affected),
            "customers_count": len(customers),
            "quantity_in_stock": total_in_stock,
            "quantity_shipped": total_shipped,
        },
        "simulation": True,
        "notice": "Simulation : aucun blocage n'a été appliqué. Le blocage des lots reste une décision du "
        "responsable qualité.",
    }


def timeline(ctx: TenantContext, lot_id: uuid.UUID) -> list[dict[str, Any]]:
    get_owned(ctx, StockLot, lot_id, "Lot")
    events = ctx.db.scalars(
        select(TraceabilityEvent).where(TraceabilityEvent.lot_id == lot_id).order_by(TraceabilityEvent.occurred_at)
    )
    return [
        {
            "id": e.id,
            "event_type": e.event_type,
            "quantity": e.quantity,
            "reference_type": e.reference_type,
            "reference_id": e.reference_id,
            "occurred_at": e.occurred_at,
            "actor_id": e.actor_id,
            "details": e.details,
        }
        for e in events
    ]


def search_lots(ctx: TenantContext, q: str) -> list[dict[str, Any]]:
    stmt = (
        select(StockLot)
        .where(
            StockLot.tenant_id == ctx.tenant_id,
            (StockLot.lot_number.ilike(f"%{q}%")) | (StockLot.supplier_lot_number.ilike(f"%{q}%")),
        )
        .order_by(StockLot.received_at.desc())
        .limit(30)
    )
    return [_lot_info(lot) for lot in ctx.db.scalars(stmt)]


def customers_of_lot(ctx: TenantContext, lot_id: uuid.UUID) -> list[Customer]:
    ids = {c["id"] for c in recall_simulation(ctx, lot_id)["customers"]}
    return list(ctx.db.scalars(select(Customer).where(Customer.id.in_(ids)))) if ids else []


def qr_code_svg(ctx: TenantContext, lot_id: uuid.UUID) -> str:
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    payload = f"ASF|LOT|{lot.id}|{lot.lot_number}|{lot.item.code}|EXP:{lot.expiry_date or '-'}"
    buf = io.BytesIO()
    segno.make(payload, error="m").save(buf, kind="svg", scale=4, border=2)
    return buf.getvalue().decode()


def barcode_svg(ctx: TenantContext, lot_id: uuid.UUID) -> str:
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    buf = io.BytesIO()
    Code128(lot.lot_number, writer=SVGWriter()).write(buf, options={"module_height": 12, "font_size": 8})
    return buf.getvalue().decode()
