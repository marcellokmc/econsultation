import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.schemas.common import In, Out

Pos = Field(gt=0, max_digits=18, decimal_places=4)


class PriceIn(In):
    item_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    valid_from: date
    valid_to: date | None = None


class PriceOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    customer_id: uuid.UUID | None
    unit_price: Decimal
    valid_from: date
    valid_to: date | None


class SOLineIn(In):
    item_id: uuid.UUID
    quantity: Decimal = Pos
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    discount_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)


class SalesOrderIn(In):
    customer_id: uuid.UUID
    order_date: date | None = None
    requested_date: date | None = None
    sales_rep_user_id: uuid.UUID | None = None
    notes: str | None = None
    lines: list[SOLineIn] = Field(min_length=1, max_length=200)


class SOLineOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    quantity: Decimal
    unit_price: Decimal
    discount_pct: Decimal
    shipped_quantity: Decimal


class SalesOrderOut(Out):
    id: uuid.UUID
    number: str
    customer_id: uuid.UUID
    order_date: date
    requested_date: date | None
    status: str
    sales_rep_user_id: uuid.UUID | None
    notes: str | None
    total_amount: Decimal
    lines: list[SOLineOut]


class ShipLineIn(In):
    sales_order_line_id: uuid.UUID
    quantity: Decimal = Pos
    lot_id: uuid.UUID | None = None


class ShipIn(In):
    warehouse_id: uuid.UUID
    carrier: str | None = None
    vehicle: str | None = None
    notes: str | None = None
    lines: list[ShipLineIn] = Field(min_length=1)


class ShipmentLineOut(Out):
    id: uuid.UUID
    sales_order_line_id: uuid.UUID
    item_id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal


class ShipmentOut(Out):
    id: uuid.UUID
    number: str
    sales_order_id: uuid.UUID
    customer_id: uuid.UUID
    warehouse_id: uuid.UUID
    shipped_at: datetime
    carrier: str | None
    vehicle: str | None
    notes: str | None
    lines: list[ShipmentLineOut]


class InvoiceIn(In):
    due_days: int = Field(default=30, ge=0, le=365)


class PaymentIn(In):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


class InvoiceLineOut(Out):
    item_id: uuid.UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    discount_pct: Decimal
    line_total: Decimal


class InvoiceOut(Out):
    id: uuid.UUID
    number: str
    customer_id: uuid.UUID
    sales_order_id: uuid.UUID | None
    shipment_id: uuid.UUID | None
    issue_date: date
    due_date: date | None
    status: str
    tax_rate_pct: Decimal
    total_excl_tax: Decimal
    tax_amount: Decimal
    total_incl_tax: Decimal
    paid_amount: Decimal
    lines: list[InvoiceLineOut]
