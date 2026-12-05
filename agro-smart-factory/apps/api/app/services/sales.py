"""Sales: price lists, orders, shipments (released lots only, FEFO), invoices, payments, analytics."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from app.core.context import TenantContext
from app.core.errors import Conflict, ValidationFailed
from app.models.catalog import Customer, Item, Warehouse
from app.models.operations import (
    CustomerPrice,
    Invoice,
    InvoiceLine,
    SalesOrder,
    SalesOrderLine,
    Shipment,
    ShipmentLine,
)
from app.models.stock import StockLot
from app.services import stock as stock_svc
from app.services.common import audit_ctx, check_member, get_owned, next_number
from app.services.integrations import emit
from app.services.units import q4

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def m2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"))


def price_for(ctx: TenantContext, item: Item, customer_id: uuid.UUID, on: date) -> Decimal | None:
    rows = ctx.db.scalars(
        select(CustomerPrice)
        .where(
            CustomerPrice.tenant_id == ctx.tenant_id,
            CustomerPrice.item_id == item.id,
            CustomerPrice.valid_from <= on,
            (CustomerPrice.valid_to.is_(None)) | (CustomerPrice.valid_to >= on),
            (CustomerPrice.customer_id == customer_id) | (CustomerPrice.customer_id.is_(None)),
        )
        .order_by(CustomerPrice.customer_id.is_(None), CustomerPrice.valid_from.desc())
    ).first()
    if rows is not None:
        return rows.unit_price
    return item.sale_price


def _line_total(qty: Decimal, price: Decimal, discount: Decimal) -> Decimal:
    return qty * price * (1 - discount / HUNDRED)


def create_order(ctx: TenantContext, data: Any) -> SalesOrder:
    customer = get_owned(ctx, Customer, data.customer_id, "Client")
    check_member(ctx, data.sales_rep_user_id)
    order = SalesOrder(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "sales_order"),
        customer_id=customer.id,
        order_date=data.order_date or datetime.now(UTC).date(),
        requested_date=data.requested_date,
        sales_rep_user_id=data.sales_rep_user_id or customer.sales_rep_user_id or ctx.user_id,
        notes=data.notes,
        created_by=ctx.user_id,
    )
    total = ZERO
    for i, line in enumerate(data.lines):
        item = get_owned(ctx, Item, line.item_id, "Article")
        price = line.unit_price if line.unit_price is not None else price_for(ctx, item, customer.id, order.order_date)
        if price is None:
            raise ValidationFailed(f"Aucun prix défini pour {item.name}")
        order.lines.append(
            SalesOrderLine(
                tenant_id=ctx.tenant_id,
                item_id=item.id,
                quantity=line.quantity,
                unit_price=price,
                discount_pct=line.discount_pct,
                sort_order=i,
            )
        )
        total += _line_total(line.quantity, price, line.discount_pct)
    order.total_amount = m2(total)
    ctx.db.add(order)
    ctx.db.flush()
    return order


def set_status(ctx: TenantContext, order_id: uuid.UUID, status: str) -> SalesOrder:
    order = get_owned(ctx, SalesOrder, order_id, "Commande")
    allowed = {"confirmed": ("draft",), "cancelled": ("draft", "confirmed")}
    if order.status not in allowed[status]:
        raise Conflict(f"Transition {order.status} → {status} impossible")
    order.status = status
    return order


def _locked(ctx: TenantContext, obj: Any) -> Any:
    """Re-read the row under FOR UPDATE: serialises concurrent shipments / invoicing / payments."""
    model = type(obj)
    ctx.db.execute(select(model.id).where(model.id == obj.id).with_for_update())  # plain row lock, no joins
    ctx.db.refresh(obj)
    return obj


def ship(ctx: TenantContext, order_id: uuid.UUID, data: Any) -> Shipment:
    order = _locked(ctx, get_owned(ctx, SalesOrder, order_id, "Commande"))
    if order.status not in ("confirmed", "partially_shipped"):
        raise Conflict("La commande doit être confirmée pour être expédiée")
    warehouse = get_owned(ctx, Warehouse, data.warehouse_id, "Entrepôt")
    lines = {line.id: line for line in order.lines}
    shipment = Shipment(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "shipment"),
        sales_order_id=order.id,
        customer_id=order.customer_id,
        warehouse_id=warehouse.id,
        carrier=data.carrier,
        vehicle=data.vehicle,
        notes=data.notes,
        shipped_by=ctx.user_id,
    )
    ctx.db.add(shipment)
    ctx.db.flush()
    for req in data.lines:
        sol = lines.get(req.sales_order_line_id)
        if sol is None:
            raise ValidationFailed("Ligne de commande inconnue")
        remaining = sol.quantity - sol.shipped_quantity
        if req.quantity > remaining:
            raise ValidationFailed(f"Quantité à expédier supérieure au reste à livrer ({q4(remaining)})")
        item = sol.item
        if req.lot_id:
            lot = get_owned(ctx, StockLot, req.lot_id, "Lot")
            if lot.item_id != item.id:
                raise ValidationFailed("Le lot ne correspond pas à l'article")
            if lot.quality_status != "released":
                raise Conflict(f"Lot {lot.lot_number} non libéré par la qualité : expédition interdite")
            if lot.expiry_date is not None and lot.expiry_date < datetime.now(UTC).date():
                raise Conflict(f"Lot {lot.lot_number} périmé : expédition interdite")
            allocations = [stock_svc.Allocation(lot, q4(req.quantity))]
        else:
            allocations = stock_svc.allocate(ctx, item, warehouse, req.quantity)
        for a in allocations:
            mv = stock_svc.post_movement(
                ctx,
                lot=a.lot,
                warehouse=warehouse,
                quantity=-a.quantity,
                movement_type="shipment",
                reference_type="shipment",
                reference_id=shipment.id,
            )
            shipment.lines.append(
                ShipmentLine(
                    tenant_id=ctx.tenant_id,
                    sales_order_line_id=sol.id,
                    item_id=item.id,
                    lot_id=a.lot.id,
                    quantity=a.quantity,
                    movement_id=mv.id,
                )
            )
        sol.shipped_quantity = q4(sol.shipped_quantity + req.quantity)
    order.status = "shipped" if all(li.shipped_quantity >= li.quantity for li in order.lines) else "partially_shipped"
    ctx.db.flush()
    ctx.db.refresh(shipment)
    audit_ctx(ctx, "sales.shipped", "shipment", shipment.id, number=shipment.number, order=order.number)
    emit(
        ctx,
        "sales.shipment_created",
        {
            "shipment_id": shipment.id,
            "number": shipment.number,
            "order_number": order.number,
            "customer_id": order.customer_id,
            "lines": [{"item_id": li.item_id, "lot_id": li.lot_id, "quantity": li.quantity} for li in shipment.lines],
        },
    )
    return shipment


def invoice_shipment(ctx: TenantContext, shipment_id: uuid.UUID, due_days: int) -> Invoice:
    shipment = _locked(ctx, get_owned(ctx, Shipment, shipment_id, "Bon de livraison"))
    if ctx.db.scalar(
        select(func.count())
        .select_from(Invoice)
        .where(Invoice.shipment_id == shipment.id, Invoice.status != "cancelled")
    ):
        raise Conflict("Ce bon de livraison est déjà facturé")
    order = get_owned(ctx, SalesOrder, shipment.sales_order_id, "Commande")
    sol = {line.id: line for line in order.lines}
    tax_rate = Decimal(str((ctx.company.settings or {}).get("default_tax_rate_pct", 18)))
    issue_date = datetime.now(UTC).date()
    inv = Invoice(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "invoice"),
        customer_id=shipment.customer_id,
        sales_order_id=order.id,
        shipment_id=shipment.id,
        issue_date=issue_date,
        due_date=issue_date + timedelta(days=due_days),
        tax_rate_pct=tax_rate,
        total_excl_tax=ZERO,
        tax_amount=ZERO,
        total_incl_tax=ZERO,
    )
    grouped: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for sl in shipment.lines:
        grouped[sl.sales_order_line_id] += sl.quantity
    total = ZERO
    for line_id, qty in grouped.items():
        line = sol[line_id]
        amount = m2(_line_total(qty, line.unit_price, line.discount_pct))
        inv.lines.append(
            InvoiceLine(
                tenant_id=ctx.tenant_id,
                item_id=line.item_id,
                description=line.item.name,
                quantity=qty,
                unit_price=line.unit_price,
                discount_pct=line.discount_pct,
                line_total=amount,
            )
        )
        total += amount
    inv.total_excl_tax = m2(total)
    inv.tax_amount = m2(total * tax_rate / HUNDRED)
    inv.total_incl_tax = inv.total_excl_tax + inv.tax_amount
    ctx.db.add(inv)
    if all(li.shipped_quantity >= li.quantity for li in order.lines):
        order.status = "invoiced"
    ctx.db.flush()
    audit_ctx(ctx, "sales.invoiced", "invoice", inv.id, number=inv.number, total=inv.total_incl_tax)
    return inv


def record_payment(ctx: TenantContext, invoice_id: uuid.UUID, amount: Decimal) -> Invoice:
    inv = _locked(ctx, get_owned(ctx, Invoice, invoice_id, "Facture"))
    if inv.status == "cancelled":
        raise Conflict("Facture annulée")
    if amount <= 0 or inv.paid_amount + amount > inv.total_incl_tax:
        raise ValidationFailed("Montant de paiement invalide (dépasse le reste dû)")
    inv.paid_amount = m2(inv.paid_amount + amount)
    if inv.paid_amount >= inv.total_incl_tax:
        inv.status = "paid"
    audit_ctx(ctx, "sales.payment", "invoice", inv.id, amount=amount)
    return inv


def analytics(ctx: TenantContext, date_from: date, date_to: date) -> dict[str, Any]:
    """Invoiced sales (excl. tax) by product, customer and month over the period."""
    rows = ctx.db.execute(
        select(
            Invoice.issue_date, Invoice.customer_id, InvoiceLine.item_id, InvoiceLine.quantity, InvoiceLine.line_total
        )
        .join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id)
        .where(
            Invoice.tenant_id == ctx.tenant_id,
            Invoice.status != "cancelled",
            Invoice.issue_date >= date_from,
            Invoice.issue_date <= date_to,
        )
    ).all()
    by_item: dict[uuid.UUID, dict[str, Decimal]] = defaultdict(lambda: {"quantity": ZERO, "amount": ZERO})
    by_customer: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    by_month: dict[str, Decimal] = defaultdict(lambda: ZERO)
    total = ZERO
    for d, cust, item, qty, amount in rows:
        by_item[item]["quantity"] += qty
        by_item[item]["amount"] += amount
        by_customer[cust] += amount
        by_month[d.strftime("%Y-%m")] += amount
        total += amount
    items = {i.id: i for i in ctx.db.scalars(select(Item).where(Item.id.in_(by_item)))} if by_item else {}
    custs = (
        {c.id: c for c in ctx.db.scalars(select(Customer).where(Customer.id.in_(by_customer)))} if by_customer else {}
    )
    return {
        "period": {"from": date_from, "to": date_to},
        "total_excl_tax": m2(total),
        "currency": ctx.company.currency,
        "by_product": sorted(
            (
                {"item_id": k, "item_name": items[k].name, "quantity": q4(v["quantity"]), "amount": m2(v["amount"])}
                for k, v in by_item.items()
            ),
            key=lambda r: r["amount"],
            reverse=True,
        ),
        "by_customer": sorted(
            ({"customer_id": k, "customer_name": custs[k].name, "amount": m2(v)} for k, v in by_customer.items()),
            key=lambda r: r["amount"],
            reverse=True,
        ),
        "by_month": [{"month": k, "amount": m2(v)} for k, v in sorted(by_month.items())],
    }
