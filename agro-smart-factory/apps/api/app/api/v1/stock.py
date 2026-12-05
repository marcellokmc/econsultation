"""Stock operations. Every quantity change goes through app.services.stock (movement ledger)."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.context import TenantContext, require
from app.core.errors import Conflict
from app.models.catalog import Item, Supplier
from app.models.stock import (
    InventoryCount,
    PurchaseOrder,
    PurchaseOrderLine,
    Receipt,
    StockLot,
    StockMovement,
)
from app.schemas.catalog import (
    AdjustIn,
    CountsIn,
    InventoryOut,
    InventoryStartIn,
    IssueIn,
    LotOut,
    MovementOut,
    OpeningIn,
    PurchaseOrderIn,
    PurchaseOrderOut,
    ReceiptIn,
    ReceiptOut,
    TransferIn,
)
from app.schemas.common import Page
from app.services import stock as svc
from app.services.common import get_owned, next_number, paginate

router = APIRouter(prefix="/stock", tags=["stock"])
Read = Annotated[TenantContext, Depends(require("stock.read"))]
Write = Annotated[TenantContext, Depends(require("stock.write"))]
Adjust = Annotated[TenantContext, Depends(require("stock.adjust"))]
Purchasing = Annotated[TenantContext, Depends(require("purchasing.write"))]


@router.get("/summary")
def summary(ctx: Read, q: str | None = None, kind: str | None = None) -> list[dict[str, Any]]:
    return svc.item_stock_summary(ctx, q, kind)


@router.get("/balances")
def balances(
    ctx: Read, item_id: uuid.UUID | None = None, warehouse_id: uuid.UUID | None = None, lot_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    return svc.lot_balances(ctx, item_id=item_id, warehouse_id=warehouse_id, lot_id=lot_id)


@router.get("/lots", response_model=Page[LotOut])
def list_lots(
    ctx: Read,
    item_id: uuid.UUID | None = None,
    quality_status: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(StockLot).where(StockLot.tenant_id == ctx.tenant_id).order_by(StockLot.received_at.desc())
    if item_id:
        stmt = stmt.where(StockLot.item_id == item_id)
    if quality_status:
        stmt = stmt.where(StockLot.quality_status == quality_status)
    if q:
        stmt = stmt.where(StockLot.lot_number.ilike(f"%{q}%"))
    return paginate(ctx.db, stmt, page, page_size)


@router.get("/lots/{lot_id}", response_model=LotOut)
def get_lot(lot_id: uuid.UUID, ctx: Read) -> StockLot:
    return get_owned(ctx, StockLot, lot_id, "Lot")


@router.get("/movements", response_model=Page[MovementOut])
def list_movements(
    ctx: Read,
    item_id: uuid.UUID | None = None,
    lot_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    movement_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(StockMovement).where(StockMovement.tenant_id == ctx.tenant_id)
    for col, val in (
        (StockMovement.item_id, item_id),
        (StockMovement.lot_id, lot_id),
        (StockMovement.warehouse_id, warehouse_id),
        (StockMovement.movement_type, movement_type),
    ):
        if val:
            stmt = stmt.where(col == val)
    if date_from:
        stmt = stmt.where(StockMovement.occurred_at >= date_from)
    if date_to:
        stmt = stmt.where(StockMovement.occurred_at < date_to)
    return paginate(ctx.db, stmt.order_by(StockMovement.occurred_at.desc()), page, page_size)


@router.get("/receipts", response_model=Page[ReceiptOut])
def list_receipts(ctx: Read, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
    stmt = select(Receipt).where(Receipt.tenant_id == ctx.tenant_id).order_by(Receipt.received_at.desc())
    return paginate(ctx.db, stmt, page, page_size)


@router.post("/receipts", response_model=ReceiptOut, status_code=201)
def create_receipt(data: ReceiptIn, ctx: Write) -> Receipt:
    return svc.receive(ctx, data)


@router.get("/receipts/{receipt_id}", response_model=ReceiptOut)
def get_receipt(receipt_id: uuid.UUID, ctx: Read) -> Receipt:
    return get_owned(ctx, Receipt, receipt_id, "Réception")


@router.post("/issues", response_model=list[MovementOut], status_code=201)
def issue(data: IssueIn, ctx: Write) -> list[StockMovement]:
    return svc.issue(
        ctx,
        item_id=data.item_id,
        warehouse_id=data.warehouse_id,
        quantity=data.quantity,
        lot_id=data.lot_id,
        reason=data.reason,
    )


@router.post("/transfers", response_model=list[MovementOut], status_code=201)
def transfer(data: TransferIn, ctx: Write) -> list[StockMovement]:
    return svc.transfer(
        ctx,
        lot_id=data.lot_id,
        from_warehouse_id=data.from_warehouse_id,
        to_warehouse_id=data.to_warehouse_id,
        quantity=data.quantity,
        reason=data.reason,
    )


@router.post("/adjustments", response_model=MovementOut, status_code=201)
def adjust(data: AdjustIn, ctx: Adjust) -> StockMovement:
    return svc.adjust(ctx, lot_id=data.lot_id, warehouse_id=data.warehouse_id, delta=data.delta, reason=data.reason)


@router.post("/opening-balances", response_model=LotOut, status_code=201)
def opening(data: OpeningIn, ctx: Adjust) -> StockLot:
    return svc.opening_balance(
        ctx,
        item_id=data.item_id,
        warehouse_id=data.warehouse_id,
        quantity=data.quantity,
        lot_number=data.lot_number,
        expiry_date=data.expiry_date,
        unit_cost=data.unit_cost,
    )


# ------------------------------------------------------------------ inventory counts


@router.get("/inventories", response_model=list[InventoryOut])
def list_inventories(ctx: Read) -> list[InventoryCount]:
    return list(
        ctx.db.scalars(
            select(InventoryCount)
            .where(InventoryCount.tenant_id == ctx.tenant_id)
            .order_by(InventoryCount.created_at.desc())
            .limit(100)
        )
    )


@router.post("/inventories", response_model=InventoryOut, status_code=201)
def start_inventory(data: InventoryStartIn, ctx: Write) -> InventoryCount:
    return svc.start_inventory(ctx, data.warehouse_id, data.notes)


@router.get("/inventories/{inventory_id}", response_model=InventoryOut)
def get_inventory(inventory_id: uuid.UUID, ctx: Read) -> InventoryCount:
    return get_owned(ctx, InventoryCount, inventory_id, "Inventaire")


@router.put("/inventories/{inventory_id}/counts", response_model=InventoryOut)
def record_counts(inventory_id: uuid.UUID, data: CountsIn, ctx: Write) -> InventoryCount:
    return svc.record_counts(ctx, inventory_id, data.counts)


@router.post("/inventories/{inventory_id}/validate", response_model=InventoryOut)
def validate_inventory(inventory_id: uuid.UUID, ctx: Adjust) -> InventoryCount:
    return svc.validate_inventory(ctx, inventory_id)


# ------------------------------------------------------------------ alerts


@router.get("/alerts")
def alerts(ctx: Read, expiry_days: int | None = Query(None, ge=1, le=365)) -> dict[str, Any]:
    days = expiry_days or int((ctx.company.settings or {}).get("expiry_alert_days", 30))
    return {"low_stock": svc.reorder_needs(ctx), "expiring": svc.expiring_lots(ctx, days), "expiry_days": days}


# ------------------------------------------------------------------ purchase orders


@router.get("/purchase-orders", response_model=Page[PurchaseOrderOut])
def list_pos(
    ctx: Read, status: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)
) -> dict[str, Any]:
    stmt = select(PurchaseOrder).where(PurchaseOrder.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(PurchaseOrder.status == status)
    return paginate(ctx.db, stmt.order_by(PurchaseOrder.order_date.desc()), page, page_size)


@router.post("/purchase-orders", response_model=PurchaseOrderOut, status_code=201)
def create_po(data: PurchaseOrderIn, ctx: Purchasing) -> PurchaseOrder:
    get_owned(ctx, Supplier, data.supplier_id, "Fournisseur")
    po = PurchaseOrder(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "purchase_order"),
        supplier_id=data.supplier_id,
        order_date=data.order_date,
        expected_date=data.expected_date,
        notes=data.notes,
        created_by=ctx.user_id,
    )
    total = Decimal("0")
    for i, line in enumerate(data.lines):
        get_owned(ctx, Item, line.item_id, "Article")
        po.lines.append(
            PurchaseOrderLine(
                tenant_id=ctx.tenant_id,
                item_id=line.item_id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                sort_order=i,
            )
        )
        total += line.quantity * line.unit_price
    po.total_amount = total.quantize(Decimal("0.01"))
    ctx.db.add(po)
    ctx.db.flush()
    return po


@router.get("/purchase-orders/{po_id}", response_model=PurchaseOrderOut)
def get_po(po_id: uuid.UUID, ctx: Read) -> PurchaseOrder:
    return get_owned(ctx, PurchaseOrder, po_id, "Bon de commande")


@router.post("/purchase-orders/{po_id}/send", response_model=PurchaseOrderOut)
def send_po(po_id: uuid.UUID, ctx: Purchasing) -> PurchaseOrder:
    po = get_owned(ctx, PurchaseOrder, po_id, "Bon de commande")
    if po.status != "draft":
        raise Conflict("Seul un bon brouillon peut être envoyé")
    po.status = "sent"
    return po


@router.post("/purchase-orders/{po_id}/cancel", response_model=PurchaseOrderOut)
def cancel_po(po_id: uuid.UUID, ctx: Purchasing) -> PurchaseOrder:
    po = get_owned(ctx, PurchaseOrder, po_id, "Bon de commande")
    if po.status in ("received", "partially_received", "cancelled"):
        raise Conflict("Bon de commande non annulable (déjà réceptionné ou annulé)")
    po.status = "cancelled"
    return po
