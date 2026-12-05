import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.context import TenantContext, require
from app.models.catalog import Customer, Item
from app.models.operations import CustomerPrice, Invoice, SalesOrder, Shipment
from app.schemas.common import Page
from app.schemas.sales import (
    InvoiceIn,
    InvoiceOut,
    PaymentIn,
    PriceIn,
    PriceOut,
    SalesOrderIn,
    SalesOrderOut,
    ShipIn,
    ShipmentOut,
)
from app.services import sales as svc
from app.services.common import get_owned, paginate

router = APIRouter(prefix="/sales", tags=["sales"])
Read = Annotated[TenantContext, Depends(require("sales.read"))]
Write = Annotated[TenantContext, Depends(require("sales.write"))]
Invoicing = Annotated[TenantContext, Depends(require("invoices.write"))]


@router.get("/prices", response_model=list[PriceOut])
def list_prices(ctx: Read, item_id: uuid.UUID | None = None) -> list[CustomerPrice]:
    stmt = select(CustomerPrice).where(CustomerPrice.tenant_id == ctx.tenant_id)
    if item_id:
        stmt = stmt.where(CustomerPrice.item_id == item_id)
    return list(ctx.db.scalars(stmt.order_by(CustomerPrice.valid_from.desc())))


@router.post("/prices", response_model=PriceOut, status_code=201)
def create_price(data: PriceIn, ctx: Write) -> CustomerPrice:
    get_owned(ctx, Item, data.item_id, "Article")
    if data.customer_id:
        get_owned(ctx, Customer, data.customer_id, "Client")
    p = CustomerPrice(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(p)
    ctx.db.flush()
    return p


@router.get("/orders", response_model=Page[SalesOrderOut])
def list_orders(
    ctx: Read,
    status: str | None = None,
    customer_id: uuid.UUID | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(SalesOrder).where(SalesOrder.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(SalesOrder.status.in_(status.split(",")))
    if customer_id:
        stmt = stmt.where(SalesOrder.customer_id == customer_id)
    if q:
        stmt = stmt.where(SalesOrder.number.ilike(f"%{q}%"))
    return paginate(ctx.db, stmt.order_by(SalesOrder.order_date.desc(), SalesOrder.number.desc()), page, page_size)


@router.post("/orders", response_model=SalesOrderOut, status_code=201)
def create_order(data: SalesOrderIn, ctx: Write) -> SalesOrder:
    return svc.create_order(ctx, data)


@router.get("/orders/{order_id}", response_model=SalesOrderOut)
def get_order(order_id: uuid.UUID, ctx: Read) -> SalesOrder:
    return get_owned(ctx, SalesOrder, order_id, "Commande")


@router.post("/orders/{order_id}/confirm", response_model=SalesOrderOut)
def confirm(order_id: uuid.UUID, ctx: Write) -> SalesOrder:
    return svc.set_status(ctx, order_id, "confirmed")


@router.post("/orders/{order_id}/cancel", response_model=SalesOrderOut)
def cancel(order_id: uuid.UUID, ctx: Write) -> SalesOrder:
    return svc.set_status(ctx, order_id, "cancelled")


@router.post("/orders/{order_id}/shipments", response_model=ShipmentOut, status_code=201)
def ship(order_id: uuid.UUID, data: ShipIn, ctx: Write) -> Shipment:
    return svc.ship(ctx, order_id, data)


@router.get("/shipments", response_model=Page[ShipmentOut])
def list_shipments(ctx: Read, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
    stmt = select(Shipment).where(Shipment.tenant_id == ctx.tenant_id).order_by(Shipment.shipped_at.desc())
    return paginate(ctx.db, stmt, page, page_size)


@router.get("/shipments/{shipment_id}", response_model=ShipmentOut)
def get_shipment(shipment_id: uuid.UUID, ctx: Read) -> Shipment:
    return get_owned(ctx, Shipment, shipment_id, "Bon de livraison")


@router.post("/shipments/{shipment_id}/invoice", response_model=InvoiceOut, status_code=201)
def invoice(shipment_id: uuid.UUID, data: InvoiceIn, ctx: Invoicing) -> Invoice:
    return svc.invoice_shipment(ctx, shipment_id, data.due_days)


@router.get("/invoices", response_model=Page[InvoiceOut])
def list_invoices(
    ctx: Read, status: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)
) -> dict[str, Any]:
    stmt = select(Invoice).where(Invoice.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(Invoice.status == status)
    return paginate(ctx.db, stmt.order_by(Invoice.issue_date.desc(), Invoice.number.desc()), page, page_size)


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: uuid.UUID, ctx: Read) -> Invoice:
    return get_owned(ctx, Invoice, invoice_id, "Facture")


@router.post("/invoices/{invoice_id}/payments", response_model=InvoiceOut)
def pay(invoice_id: uuid.UUID, data: PaymentIn, ctx: Invoicing) -> Invoice:
    return svc.record_payment(ctx, invoice_id, data.amount)


@router.get("/analytics")
def analytics(ctx: Read, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    today = datetime.now(UTC).date()
    return svc.analytics(ctx, date_from or today - timedelta(days=365), date_to or today)
