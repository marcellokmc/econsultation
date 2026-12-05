"""Stock service. The movement ledger is the single source of truth (ADR-005).

Invariants enforced here:
- every quantity change is a StockMovement (append-only, also enforced in DB);
- outgoing movements lock the lot row and re-check the balance → never negative, even concurrently;
- automatic allocation follows the item's FEFO / FIFO strategy and only uses released lots.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.core.context import TenantContext
from app.core.errors import Conflict, InsufficientStock, NotFound, ValidationFailed
from app.models.catalog import Item, Supplier, Unit, Warehouse
from app.models.operations import TraceabilityEvent
from app.models.stock import (
    InventoryCount,
    InventoryCountLine,
    PurchaseOrder,
    Receipt,
    ReceiptLine,
    StockLot,
    StockMovement,
)
from app.services.common import audit_ctx, get_owned, next_number
from app.services.units import q4, to_item_base

ZERO = Decimal("0")

_EVENT_FOR_MOVEMENT = {
    "receipt": "received",
    "issue": "issued",
    "transfer_out": "transferred",
    "transfer_in": "transferred",
    "adjustment": "adjusted",
    "inventory_adjustment": "adjusted",
    "production_consumption": "consumed",
    "production_output": "produced",
    "shipment": "shipped",
    "maintenance_consumption": "issued",
    "opening": "received",
}


# ------------------------------------------------------------------ balances


def lot_balance(db: Session, lot_id: uuid.UUID, warehouse_id: uuid.UUID | None = None) -> Decimal:
    stmt = select(func.coalesce(func.sum(StockMovement.quantity), 0)).where(StockMovement.lot_id == lot_id)
    if warehouse_id is not None:
        stmt = stmt.where(StockMovement.warehouse_id == warehouse_id)
    return Decimal(db.scalar(stmt) or 0)


def lot_balances(
    ctx: TenantContext,
    *,
    item_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    lot_id: uuid.UUID | None = None,
    include_empty: bool = False,
) -> list[dict[str, Any]]:
    """Balances per (lot, warehouse)."""
    qty = func.sum(StockMovement.quantity).label("quantity")
    stmt = (
        select(StockMovement.lot_id, StockMovement.warehouse_id, StockMovement.item_id, qty)
        .where(StockMovement.tenant_id == ctx.tenant_id)
        .group_by(StockMovement.lot_id, StockMovement.warehouse_id, StockMovement.item_id)
    )
    if item_id:
        stmt = stmt.where(StockMovement.item_id == item_id)
    if warehouse_id:
        stmt = stmt.where(StockMovement.warehouse_id == warehouse_id)
    if lot_id:
        stmt = stmt.where(StockMovement.lot_id == lot_id)
    if not include_empty:
        stmt = stmt.having(func.sum(StockMovement.quantity) != 0)
    rows = ctx.db.execute(stmt).all()
    if not rows:
        return []
    lots = {lot.id: lot for lot in ctx.db.scalars(select(StockLot).where(StockLot.id.in_({r[0] for r in rows})))}
    whs = {w.id: w for w in ctx.db.scalars(select(Warehouse).where(Warehouse.id.in_({r[1] for r in rows})))}
    out = []
    for lot_id_, wh_id, item_id_, quantity in rows:
        lot = lots[lot_id_]
        out.append(
            {
                "lot_id": lot_id_,
                "lot_number": lot.lot_number,
                "item_id": item_id_,
                "item_code": lot.item.code,
                "item_name": lot.item.name,
                "unit": lot.item.base_unit.code,
                "warehouse_id": wh_id,
                "warehouse_name": whs[wh_id].name,
                "quantity": Decimal(quantity),
                "quality_status": lot.quality_status,
                "expiry_date": lot.expiry_date,
                "received_at": lot.received_at,
                "unit_cost": lot.unit_cost,
            }
        )
    out.sort(key=lambda r: (r["item_code"], r["expiry_date"] or date.max, r["lot_number"]))
    return out


def item_stock_summary(ctx: TenantContext, search: str | None = None, kind: str | None = None) -> list[dict[str, Any]]:
    """Per item: on hand, released (available), quarantine, blocked, value, low-stock flag."""
    released = func.sum(case((StockLot.quality_status == "released", StockMovement.quantity), else_=0))
    quarantine = func.sum(case((StockLot.quality_status == "quarantine", StockMovement.quantity), else_=0))
    blocked = func.sum(case((StockLot.quality_status.in_(("blocked", "rejected")), StockMovement.quantity), else_=0))
    value = func.sum(StockMovement.quantity * StockLot.unit_cost)
    sub = (
        select(
            StockMovement.item_id.label("item_id"),
            func.sum(StockMovement.quantity).label("on_hand"),
            released.label("released"),
            quarantine.label("quarantine"),
            blocked.label("blocked"),
            value.label("value"),
        )
        .join(StockLot, StockLot.id == StockMovement.lot_id)
        .where(StockMovement.tenant_id == ctx.tenant_id)
        .group_by(StockMovement.item_id)
        .subquery()
    )
    stmt = (
        select(Item, sub.c.on_hand, sub.c.released, sub.c.quarantine, sub.c.blocked, sub.c.value)
        .outerjoin(sub, sub.c.item_id == Item.id)
        .where(Item.tenant_id == ctx.tenant_id, Item.deleted_at.is_(None), Item.is_active.is_(True))
        .order_by(Item.code)
    )
    if search:
        like = f"%{search.lower()}%"
        stmt = stmt.where(func.lower(Item.name).like(like) | func.lower(Item.code).like(like))
    if kind:
        stmt = stmt.where(Item.kind == kind)
    out = []
    for item, on_hand, rel, qua, blk, val in ctx.db.execute(stmt).unique().all():
        on_hand = Decimal(on_hand or 0)
        rel = Decimal(rel or 0)
        out.append(
            {
                "item_id": item.id,
                "item_code": item.code,
                "item_name": item.name,
                "kind": item.kind,
                "unit": item.base_unit.code,
                "on_hand": on_hand,
                "available": rel,
                "quarantine": Decimal(qua or 0),
                "blocked": Decimal(blk or 0),
                "value": q4(Decimal(val or 0)),
                "min_stock": item.min_stock,
                "reorder_quantity": item.reorder_quantity,
                "below_min": item.min_stock > 0 and rel < item.min_stock,
            }
        )
    return out


# ------------------------------------------------------------------ posting


def _lock_lot(db: Session, lot_id: uuid.UUID) -> None:
    """Row lock on the lot: serializes concurrent outgoing movements of the same lot."""
    locked = db.scalar(select(StockLot.id).where(StockLot.id == lot_id).with_for_update())
    if locked is None:
        raise NotFound("Lot introuvable")


def post_movement(
    ctx: TenantContext,
    *,
    lot: StockLot,
    warehouse: Warehouse,
    quantity: Decimal,
    movement_type: str,
    unit_cost: Decimal | None = None,
    reference_type: str | None = None,
    reference_id: uuid.UUID | None = None,
    reason: str | None = None,
    occurred_at: datetime | None = None,
    transfer_group_id: uuid.UUID | None = None,
    related_lot_id: uuid.UUID | None = None,
) -> StockMovement:
    """The ONLY function allowed to create stock movements."""
    if quantity == 0:
        raise ValidationFailed("La quantité doit être non nulle")
    if lot.tenant_id != ctx.tenant_id or warehouse.tenant_id != ctx.tenant_id:
        raise NotFound("Lot ou entrepôt introuvable")
    quantity = q4(quantity)
    if quantity < 0:
        _lock_lot(ctx.db, lot.id)
        available = lot_balance(ctx.db, lot.id, warehouse.id)
        if available + quantity < 0:
            raise InsufficientStock(
                f"Stock insuffisant pour le lot {lot.lot_number} : disponible {q4(available)}, demandé {-quantity}",
                {"lot_id": str(lot.id), "available": str(q4(available)), "requested": str(-quantity)},
            )
    movement = StockMovement(
        tenant_id=ctx.tenant_id,
        item_id=lot.item_id,
        lot_id=lot.id,
        warehouse_id=warehouse.id,
        movement_type=movement_type,
        quantity=quantity,
        unit_cost=lot.unit_cost if unit_cost is None else unit_cost,
        reference_type=reference_type,
        reference_id=reference_id,
        transfer_group_id=transfer_group_id,
        reason=reason,
        performed_by=ctx.user_id,
        occurred_at=occurred_at or datetime.now(UTC),
    )
    ctx.db.add(movement)
    ctx.db.flush()
    trace_event(
        ctx,
        lot_id=lot.id,
        event_type=_EVENT_FOR_MOVEMENT.get(movement_type, movement_type),
        quantity=quantity,
        reference_type=reference_type,
        reference_id=reference_id,
        related_lot_id=related_lot_id,
        details={"warehouse": warehouse.code, "movement_type": movement_type, "movement_id": str(movement.id)},
        occurred_at=movement.occurred_at,
    )
    return movement


def trace_event(
    ctx: TenantContext,
    *,
    lot_id: uuid.UUID,
    event_type: str,
    quantity: Decimal | None = None,
    reference_type: str | None = None,
    reference_id: uuid.UUID | None = None,
    related_lot_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
) -> None:
    ctx.db.add(
        TraceabilityEvent(
            tenant_id=ctx.tenant_id,
            lot_id=lot_id,
            event_type=event_type,
            quantity=quantity,
            reference_type=reference_type,
            reference_id=reference_id,
            related_lot_id=related_lot_id,
            actor_id=ctx.user_id,
            details=details or {},
            occurred_at=occurred_at or datetime.now(UTC),
        )
    )


# ------------------------------------------------------------------ lots


def create_lot(
    ctx: TenantContext,
    item: Item,
    *,
    origin: str,
    lot_number: str | None = None,
    supplier: Supplier | None = None,
    supplier_lot_number: str | None = None,
    expiry_date: date | None = None,
    manufactured_at: date | None = None,
    unit_cost: Decimal = ZERO,
    quality_status: str | None = None,
    production_order_id: uuid.UUID | None = None,
    notes: str | None = None,
) -> StockLot:
    if lot_number:
        exists = ctx.db.scalar(
            select(func.count())
            .select_from(StockLot)
            .where(StockLot.tenant_id == ctx.tenant_id, StockLot.item_id == item.id, StockLot.lot_number == lot_number)
        )
        if exists:
            raise Conflict(f"Le lot {lot_number} existe déjà pour cet article")
    else:
        lot_number = next_number(ctx, "lot")
    if expiry_date is None and item.shelf_life_days:
        base = manufactured_at or datetime.now(UTC).date()
        expiry_date = base + timedelta(days=item.shelf_life_days)
    if quality_status is None:
        quality_status = "quarantine" if item.requires_quality_release else "released"
    lot = StockLot(
        tenant_id=ctx.tenant_id,
        item_id=item.id,
        lot_number=lot_number,
        origin=origin,
        supplier_id=supplier.id if supplier else None,
        supplier_lot_number=supplier_lot_number,
        expiry_date=expiry_date,
        manufactured_at=manufactured_at,
        unit_cost=unit_cost,
        quality_status=quality_status,
        production_order_id=production_order_id,
        notes=notes,
    )
    ctx.db.add(lot)
    ctx.db.flush()
    return lot


@dataclass
class Allocation:
    lot: StockLot
    quantity: Decimal


def allocate(
    ctx: TenantContext,
    item: Item,
    warehouse: Warehouse,
    quantity: Decimal,
    *,
    statuses: tuple[str, ...] = ("released",),
) -> list[Allocation]:
    """Pick lots for an outgoing quantity following the item's FEFO / FIFO strategy."""
    if quantity <= 0:
        raise ValidationFailed("La quantité doit être positive")
    bal = func.sum(StockMovement.quantity)
    stmt = (
        select(StockLot, bal)
        .join(StockMovement, and_(StockMovement.lot_id == StockLot.id, StockMovement.warehouse_id == warehouse.id))
        .where(
            StockLot.tenant_id == ctx.tenant_id,
            StockLot.item_id == item.id,
            StockLot.quality_status.in_(statuses),
        )
        .group_by(StockLot.id)
        .having(bal > 0)
    )
    today = datetime.now(UTC).date()
    rows = [(lot, Decimal(q)) for lot, q in ctx.db.execute(stmt).unique().all()]
    rows = [(lot, q) for lot, q in rows if lot.expiry_date is None or lot.expiry_date >= today]
    if item.stock_strategy == "FEFO":
        rows.sort(key=lambda r: (r[0].expiry_date or date.max, r[0].received_at, r[0].lot_number))
    else:
        rows.sort(key=lambda r: (r[0].received_at, r[0].lot_number))
    remaining = q4(quantity)
    allocations: list[Allocation] = []
    for lot, available in rows:
        if remaining <= 0:
            break
        take = min(available, remaining)
        allocations.append(Allocation(lot, take))
        remaining -= take
    if remaining > 0:
        total = sum((q for _, q in rows), ZERO)
        raise InsufficientStock(
            f"Stock disponible (libéré, non périmé) insuffisant pour {item.name} : {q4(total)} {item.base_unit.code}"
            f", demandé {q4(quantity)}",
            {"item_id": str(item.id), "available": str(q4(total)), "requested": str(q4(quantity))},
        )
    return allocations


# ------------------------------------------------------------------ operations


def receive(ctx: TenantContext, data: Any) -> Receipt:
    """Goods receipt: one lot + one `receipt` movement per line."""
    supplier = get_owned(ctx, Supplier, data.supplier_id, "Fournisseur")
    warehouse = get_owned(ctx, Warehouse, data.warehouse_id, "Entrepôt")
    po = get_owned(ctx, PurchaseOrder, data.purchase_order_id, "Bon de commande") if data.purchase_order_id else None
    if po is not None and po.supplier_id != supplier.id:
        raise ValidationFailed("Le bon de commande ne correspond pas au fournisseur")
    if not data.lines:
        raise ValidationFailed("La réception doit contenir au moins une ligne")
    receipt = Receipt(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "receipt"),
        supplier_id=supplier.id,
        purchase_order_id=po.id if po else None,
        warehouse_id=warehouse.id,
        received_at=data.received_at or datetime.now(UTC),
        received_by=ctx.user_id,
        delivery_note_ref=data.delivery_note_ref,
        notes=data.notes,
    )
    ctx.db.add(receipt)
    ctx.db.flush()
    for line in data.lines:
        item = get_owned(ctx, Item, line.item_id, "Article")
        unit = get_owned(ctx, Unit, line.unit_id, "Unité") if line.unit_id else item.base_unit
        qty_base = to_item_base(ctx.db, item, line.quantity, unit)
        if qty_base <= 0:
            raise ValidationFailed("Quantité reçue invalide")
        # unit_price is per entered unit → cost per base unit
        unit_cost = (
            q4(line.unit_price * line.quantity / qty_base) if line.unit_price is not None else item.standard_cost
        )
        lot = create_lot(
            ctx,
            item,
            origin="receipt",
            lot_number=line.lot_number,
            supplier=supplier,
            supplier_lot_number=line.supplier_lot_number,
            expiry_date=line.expiry_date,
            manufactured_at=line.manufactured_at,
            unit_cost=unit_cost,
        )
        mv = post_movement(
            ctx,
            lot=lot,
            warehouse=warehouse,
            quantity=qty_base,
            movement_type="receipt",
            unit_cost=unit_cost,
            reference_type="receipt",
            reference_id=receipt.id,
            occurred_at=receipt.received_at,
        )
        ctx.db.add(
            ReceiptLine(
                tenant_id=ctx.tenant_id,
                receipt_id=receipt.id,
                item_id=item.id,
                lot_id=lot.id,
                quantity=line.quantity,
                unit_id=unit.id,
                quantity_base=qty_base,
                unit_cost=unit_cost,
                movement_id=mv.id,
            )
        )
        if po is not None:
            for pol in po.lines:
                if pol.item_id == item.id:
                    pol.received_quantity = q4(pol.received_quantity + qty_base)
                    break
    if po is not None:
        fully = all(pol.received_quantity >= pol.quantity for pol in po.lines)
        po.status = "received" if fully else "partially_received"
    ctx.db.flush()
    ctx.db.refresh(receipt)
    audit_ctx(ctx, "stock.receipt", "receipt", receipt.id, number=receipt.number)
    return receipt


def issue(
    ctx: TenantContext,
    *,
    item_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    quantity: Decimal,
    lot_id: uuid.UUID | None,
    reason: str,
    movement_type: str = "issue",
    reference_type: str | None = None,
    reference_id: uuid.UUID | None = None,
) -> list[StockMovement]:
    item = get_owned(ctx, Item, item_id, "Article")
    warehouse = get_owned(ctx, Warehouse, warehouse_id, "Entrepôt")
    if lot_id:
        lot = get_owned(ctx, StockLot, lot_id, "Lot")
        if lot.item_id != item.id:
            raise ValidationFailed("Le lot ne correspond pas à l'article")
        if lot.quality_status in ("rejected", "blocked"):
            raise Conflict(f"Lot {lot.lot_number} {lot.quality_status} : sortie interdite")
        allocations = [Allocation(lot, q4(quantity))]
    else:
        allocations = allocate(ctx, item, warehouse, quantity)
    return [
        post_movement(
            ctx,
            lot=a.lot,
            warehouse=warehouse,
            quantity=-a.quantity,
            movement_type=movement_type,
            reason=reason,
            reference_type=reference_type,
            reference_id=reference_id,
        )
        for a in allocations
    ]


def transfer(
    ctx: TenantContext,
    *,
    lot_id: uuid.UUID,
    from_warehouse_id: uuid.UUID,
    to_warehouse_id: uuid.UUID,
    quantity: Decimal,
    reason: str | None,
) -> list[StockMovement]:
    if from_warehouse_id == to_warehouse_id:
        raise ValidationFailed("Les entrepôts source et destination doivent différer")
    if quantity <= 0:
        raise ValidationFailed("La quantité doit être positive")
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    src = get_owned(ctx, Warehouse, from_warehouse_id, "Entrepôt source")
    dst = get_owned(ctx, Warehouse, to_warehouse_id, "Entrepôt destination")
    group = uuid.uuid4()
    out = post_movement(
        ctx,
        lot=lot,
        warehouse=src,
        quantity=-quantity,
        movement_type="transfer_out",
        reason=reason,
        transfer_group_id=group,
        reference_type="transfer",
        reference_id=group,
    )
    inn = post_movement(
        ctx,
        lot=lot,
        warehouse=dst,
        quantity=quantity,
        movement_type="transfer_in",
        reason=reason,
        transfer_group_id=group,
        reference_type="transfer",
        reference_id=group,
    )
    return [out, inn]


def adjust(
    ctx: TenantContext, *, lot_id: uuid.UUID, warehouse_id: uuid.UUID, delta: Decimal, reason: str
) -> StockMovement:
    if not reason or len(reason.strip()) < 3:
        raise ValidationFailed("Un motif d'ajustement est obligatoire")
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    wh = get_owned(ctx, Warehouse, warehouse_id, "Entrepôt")
    mv = post_movement(
        ctx,
        lot=lot,
        warehouse=wh,
        quantity=delta,
        movement_type="adjustment",
        reason=reason,
        reference_type="adjustment",
    )
    audit_ctx(ctx, "stock.adjustment", "stock_lot", lot.id, delta=delta, reason=reason, warehouse=wh.code)
    return mv


def opening_balance(
    ctx: TenantContext,
    *,
    item_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    quantity: Decimal,
    lot_number: str | None,
    expiry_date: date | None,
    unit_cost: Decimal | None,
) -> StockLot:
    """Initial stock at go-live (audited, permission stock.adjust)."""
    item = get_owned(ctx, Item, item_id, "Article")
    wh = get_owned(ctx, Warehouse, warehouse_id, "Entrepôt")
    if quantity <= 0:
        raise ValidationFailed("La quantité doit être positive")
    lot = create_lot(
        ctx,
        item,
        origin="opening",
        lot_number=lot_number,
        expiry_date=expiry_date,
        unit_cost=unit_cost if unit_cost is not None else item.standard_cost,
        quality_status="released",
    )
    post_movement(
        ctx,
        lot=lot,
        warehouse=wh,
        quantity=quantity,
        movement_type="opening",
        reference_type="opening",
        reason="Stock initial",
    )
    audit_ctx(ctx, "stock.opening", "stock_lot", lot.id, quantity=quantity)
    return lot


# ------------------------------------------------------------------ inventory counts


def start_inventory(ctx: TenantContext, warehouse_id: uuid.UUID, notes: str | None) -> InventoryCount:
    wh = get_owned(ctx, Warehouse, warehouse_id, "Entrepôt")
    open_count = ctx.db.scalar(
        select(func.count())
        .select_from(InventoryCount)
        .where(InventoryCount.warehouse_id == wh.id, InventoryCount.status == "open")
    )
    if open_count:
        raise Conflict("Un inventaire est déjà ouvert pour cet entrepôt")
    inv = InventoryCount(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "inventory"),
        warehouse_id=wh.id,
        started_by=ctx.user_id,
        notes=notes,
    )
    ctx.db.add(inv)
    ctx.db.flush()
    for row in lot_balances(ctx, warehouse_id=wh.id):
        ctx.db.add(
            InventoryCountLine(
                tenant_id=ctx.tenant_id,
                inventory_count_id=inv.id,
                item_id=row["item_id"],
                lot_id=row["lot_id"],
                system_quantity=row["quantity"],
            )
        )
    ctx.db.flush()
    ctx.db.refresh(inv)
    return inv


def record_counts(ctx: TenantContext, inventory_id: uuid.UUID, counts: list[Any]) -> InventoryCount:
    inv = get_owned(ctx, InventoryCount, inventory_id, "Inventaire")
    if inv.status != "open":
        raise Conflict("Inventaire déjà clôturé")
    by_lot = {line.lot_id: line for line in inv.lines}
    for c in counts:
        if c.counted_quantity < 0:
            raise ValidationFailed("Quantité comptée négative")
        line = by_lot.get(c.lot_id)
        if line is None:  # lot found physically but absent from the system snapshot
            lot = get_owned(ctx, StockLot, c.lot_id, "Lot")
            line = InventoryCountLine(
                tenant_id=ctx.tenant_id,
                inventory_count_id=inv.id,
                item_id=lot.item_id,
                lot_id=lot.id,
                system_quantity=lot_balance(ctx.db, lot.id, inv.warehouse_id),
            )
            ctx.db.add(line)
            by_lot[lot.id] = line
        line.counted_quantity = q4(c.counted_quantity)
    ctx.db.flush()
    ctx.db.refresh(inv)
    return inv


def validate_inventory(ctx: TenantContext, inventory_id: uuid.UUID) -> InventoryCount:
    """Post inventory adjustments for every counted difference (vs. CURRENT balance)."""
    inv = get_owned(ctx, InventoryCount, inventory_id, "Inventaire")
    if inv.status != "open":
        raise Conflict("Inventaire déjà clôturé")
    wh = inv.warehouse
    for line in inv.lines:
        if line.counted_quantity is None:
            continue
        current = lot_balance(ctx.db, line.lot_id, wh.id)
        delta = q4(line.counted_quantity - current)
        if delta != 0:
            post_movement(
                ctx,
                lot=line.lot,
                warehouse=wh,
                quantity=delta,
                movement_type="inventory_adjustment",
                reference_type="inventory",
                reference_id=inv.id,
                reason=f"Inventaire {inv.number}",
            )
    inv.status = "validated"
    inv.validated_by = ctx.user_id
    inv.validated_at = datetime.now(UTC)
    audit_ctx(ctx, "stock.inventory_validated", "inventory", inv.id, number=inv.number)
    ctx.db.flush()
    return inv


# ------------------------------------------------------------------ alerts


def expiring_lots(ctx: TenantContext, within_days: int = 30) -> list[dict[str, Any]]:
    limit = datetime.now(UTC).date() + timedelta(days=within_days)
    rows = [r for r in lot_balances(ctx) if r["expiry_date"] is not None and r["expiry_date"] <= limit]
    today = datetime.now(UTC).date()
    for r in rows:
        r["days_left"] = (r["expiry_date"] - today).days
        r["expired"] = r["days_left"] < 0
    return sorted(rows, key=lambda r: r["expiry_date"])


def reorder_needs(ctx: TenantContext) -> list[dict[str, Any]]:
    out = []
    for row in item_stock_summary(ctx):
        if row["below_min"]:
            suggested = max(row["reorder_quantity"], row["min_stock"] - row["available"])
            out.append({**row, "suggested_quantity": q4(suggested)})
    return out
