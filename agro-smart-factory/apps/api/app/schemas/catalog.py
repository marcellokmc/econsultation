import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import EmailStr, Field

from app.schemas.common import In, Out

ItemKind = Literal["raw_material", "packaging", "semi_finished", "finished_product", "consumable", "spare_part"]
Pos = Field(gt=0, max_digits=18, decimal_places=4)
NonNeg = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=4)


class UnitIn(In):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=60)
    dimension: Literal["mass", "volume", "count"]
    factor_to_base: Decimal = Field(gt=0, max_digits=20, decimal_places=8)


class UnitOut(Out):
    id: uuid.UUID
    code: str
    name: str
    dimension: str
    factor_to_base: Decimal


class CategoryIn(In):
    name: str = Field(min_length=1, max_length=120)
    kind: ItemKind | None = None


class CategoryOut(Out):
    id: uuid.UUID
    name: str
    kind: str | None


class ItemIn(In):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    kind: ItemKind
    description: str | None = None
    category_id: uuid.UUID | None = None
    base_unit_id: uuid.UUID
    standard_cost: Decimal = NonNeg
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    min_stock: Decimal = NonNeg
    reorder_quantity: Decimal = NonNeg
    shelf_life_days: int | None = Field(default=None, ge=1, le=3650)
    stock_strategy: Literal["FEFO", "FIFO"] | None = None
    requires_quality_release: bool | None = None
    barcode: str | None = Field(default=None, max_length=64)
    is_active: bool = True
    attributes: dict[str, Any] = {}


class ItemUpdateIn(In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    category_id: uuid.UUID | None = None
    standard_cost: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    min_stock: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    reorder_quantity: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    shelf_life_days: int | None = Field(default=None, ge=1, le=3650)
    stock_strategy: Literal["FEFO", "FIFO"] | None = None
    requires_quality_release: bool | None = None
    barcode: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    attributes: dict[str, Any] | None = None


class DensityIn(In):
    density_kg_per_l: Decimal = Field(gt=0, lt=5, max_digits=12, decimal_places=6)


class ItemConversionIn(In):
    unit_id: uuid.UUID
    factor: Decimal = Field(gt=0, max_digits=20, decimal_places=8)


class ItemConversionOut(Out):
    id: uuid.UUID
    unit_id: uuid.UUID
    factor: Decimal


class ItemOut(Out):
    id: uuid.UUID
    code: str
    name: str
    kind: str
    description: str | None
    category_id: uuid.UUID | None
    base_unit_id: uuid.UUID
    base_unit_code: str
    density_kg_per_l: Decimal | None
    density_validated_at: datetime | None
    standard_cost: Decimal
    sale_price: Decimal | None
    min_stock: Decimal
    reorder_quantity: Decimal
    shelf_life_days: int | None
    stock_strategy: str
    requires_quality_release: bool
    barcode: str | None
    is_active: bool
    attributes: dict[str, Any]


class PartnerBase(In):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    contact_name: str | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    address: str | None = None
    country: str | None = Field(default=None, min_length=2, max_length=2)
    notes: str | None = None


class SupplierIn(PartnerBase):
    is_approved: bool = False
    rating: int | None = Field(default=None, ge=1, le=5)


class SupplierOut(Out):
    id: uuid.UUID
    code: str
    name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    country: str | None
    is_approved: bool
    rating: int | None
    notes: str | None


class CustomerIn(PartnerBase):
    customer_type: Literal[
        "distributor", "wholesaler", "retailer", "supermarket", "institution", "export", "individual"
    ] = "retailer"
    city: str | None = None
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    sales_rep_user_id: uuid.UUID | None = None


class CustomerOut(Out):
    id: uuid.UUID
    code: str
    name: str
    customer_type: str
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    city: str | None
    country: str | None
    credit_limit: Decimal | None
    sales_rep_user_id: uuid.UUID | None
    notes: str | None


class WarehouseIn(In):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    site_id: uuid.UUID | None = None
    kind: Literal["raw", "finished", "quarantine", "general"] = "general"
    temperature_min: Decimal | None = None
    temperature_max: Decimal | None = None
    is_active: bool = True


class WarehouseOut(Out):
    id: uuid.UUID
    code: str
    name: str
    site_id: uuid.UUID | None
    kind: str
    temperature_min: Decimal | None
    temperature_max: Decimal | None
    is_active: bool


# ------------------------------------------------------------------ stock


class ReceiptLineIn(In):
    item_id: uuid.UUID
    quantity: Decimal = Pos
    unit_id: uuid.UUID | None = None
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    lot_number: str | None = Field(default=None, max_length=60)
    supplier_lot_number: str | None = Field(default=None, max_length=60)
    expiry_date: date | None = None
    manufactured_at: date | None = None


class ReceiptIn(In):
    supplier_id: uuid.UUID
    warehouse_id: uuid.UUID
    purchase_order_id: uuid.UUID | None = None
    received_at: datetime | None = None
    delivery_note_ref: str | None = Field(default=None, max_length=60)
    notes: str | None = None
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=200)


class LotOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    lot_number: str
    origin: str
    supplier_id: uuid.UUID | None
    supplier_lot_number: str | None
    production_order_id: uuid.UUID | None
    received_at: datetime
    manufactured_at: date | None
    expiry_date: date | None
    quality_status: str
    unit_cost: Decimal
    notes: str | None


class ReceiptLineOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal
    unit_id: uuid.UUID
    quantity_base: Decimal
    unit_cost: Decimal
    lot: LotOut


class ReceiptOut(Out):
    id: uuid.UUID
    number: str
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    warehouse_id: uuid.UUID
    received_at: datetime
    delivery_note_ref: str | None
    notes: str | None
    lines: list[ReceiptLineOut]


class IssueIn(In):
    item_id: uuid.UUID
    warehouse_id: uuid.UUID
    quantity: Decimal = Pos
    lot_id: uuid.UUID | None = None
    reason: str = Field(min_length=3, max_length=500)


class TransferIn(In):
    lot_id: uuid.UUID
    from_warehouse_id: uuid.UUID
    to_warehouse_id: uuid.UUID
    quantity: Decimal = Pos
    reason: str | None = None


class AdjustIn(In):
    lot_id: uuid.UUID
    warehouse_id: uuid.UUID
    delta: Decimal = Field(max_digits=18, decimal_places=4)
    reason: str = Field(min_length=3, max_length=500)


class OpeningIn(In):
    item_id: uuid.UUID
    warehouse_id: uuid.UUID
    quantity: Decimal = Pos
    lot_number: str | None = Field(default=None, max_length=60)
    expiry_date: date | None = None
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)


class MovementOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    lot_id: uuid.UUID
    warehouse_id: uuid.UUID
    movement_type: str
    quantity: Decimal
    unit_cost: Decimal
    reference_type: str | None
    reference_id: uuid.UUID | None
    reason: str | None
    performed_by: uuid.UUID | None
    occurred_at: datetime


class InventoryStartIn(In):
    warehouse_id: uuid.UUID
    notes: str | None = None


class CountIn(In):
    lot_id: uuid.UUID
    counted_quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=4)


class CountsIn(In):
    counts: list[CountIn] = Field(min_length=1)


class InventoryLineOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    lot_id: uuid.UUID
    system_quantity: Decimal
    counted_quantity: Decimal | None


class InventoryOut(Out):
    id: uuid.UUID
    number: str
    warehouse_id: uuid.UUID
    status: str
    validated_at: datetime | None
    notes: str | None
    created_at: datetime
    lines: list[InventoryLineOut]


class POLineIn(In):
    item_id: uuid.UUID
    quantity: Decimal = Pos
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=4)


class PurchaseOrderIn(In):
    supplier_id: uuid.UUID
    order_date: date
    expected_date: date | None = None
    notes: str | None = None
    lines: list[POLineIn] = Field(min_length=1)


class POLineOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    quantity: Decimal
    unit_price: Decimal
    received_quantity: Decimal


class PurchaseOrderOut(Out):
    id: uuid.UUID
    number: str
    supplier_id: uuid.UUID
    status: str
    order_date: date
    expected_date: date | None
    notes: str | None
    total_amount: Decimal
    lines: list[POLineOut]
