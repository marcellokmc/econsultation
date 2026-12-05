"""Lots, the append-only stock movement ledger, receipts, purchase orders and inventory counts."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Money, TenantMixin, Timestamps, UUIDPk, utcnow
from app.models.catalog import Item, Supplier, Warehouse

LOT_QUALITY_STATUSES = ("quarantine", "released", "rejected", "blocked")

MOVEMENT_TYPES = (
    "receipt",
    "issue",
    "transfer_out",
    "transfer_in",
    "adjustment",
    "inventory_adjustment",
    "production_consumption",
    "production_output",
    "shipment",
    "maintenance_consumption",
    "opening",
)


class StockLot(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "stock_lots"
    __table_args__ = (UniqueConstraint("tenant_id", "item_id", "lot_number"),)

    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"), index=True)
    lot_number: Mapped[str] = mapped_column(String(60), index=True)
    origin: Mapped[str] = mapped_column(String(20))  # receipt|production|opening|adjustment
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    supplier_lot_number: Mapped[str | None] = mapped_column(String(60))
    production_order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("production_orders.id", use_alter=True), index=True
    )
    received_at: Mapped[datetime] = mapped_column(default=utcnow)
    manufactured_at: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date, index=True)
    quality_status: Mapped[str] = mapped_column(String(20), default="released")
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text)

    item: Mapped[Item] = relationship(lazy="joined")
    supplier: Mapped[Supplier | None] = relationship(lazy="joined")


class StockMovement(UUIDPk, TenantMixin, Base):
    """Append-only ledger: the single source of truth for stock quantities (ADR-005).

    quantity is signed and expressed in the item's base unit.
    """

    __tablename__ = "stock_movements"
    __table_args__ = (
        Index("ix_stock_movements_balance", "tenant_id", "item_id", "lot_id", "warehouse_id"),
        Index("ix_stock_movements_ref", "reference_type", "reference_id"),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    movement_type: Mapped[str] = mapped_column(String(30), index=True)
    quantity: Mapped[Decimal]
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    reference_type: Mapped[str | None] = mapped_column(String(40))
    reference_id: Mapped[uuid.UUID | None]
    transfer_group_id: Mapped[uuid.UUID | None]
    reason: Mapped[str | None] = mapped_column(Text)
    performed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    occurred_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    lot: Mapped[StockLot] = relationship(lazy="joined")
    warehouse: Mapped[Warehouse] = relationship(lazy="joined")


class PurchaseOrder(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    # draft | sent | partially_received | received | cancelled
    order_date: Mapped[date] = mapped_column(Date)
    expected_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    total_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    supplier: Mapped[Supplier] = relationship(lazy="joined")
    lines: Mapped[list["PurchaseOrderLine"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="PurchaseOrderLine.sort_order"
    )


class PurchaseOrderLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "purchase_order_lines"

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[Decimal]  # base unit of the item
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    received_quantity: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    sort_order: Mapped[int] = mapped_column(default=0)

    item: Mapped[Item] = relationship(lazy="joined")


class Receipt(UUIDPk, Timestamps, TenantMixin, Base):
    """Goods receipt document. Each line creates a lot and a `receipt` movement."""

    __tablename__ = "receipts"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("purchase_orders.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    received_at: Mapped[datetime] = mapped_column(default=utcnow)
    received_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    delivery_note_ref: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)

    supplier: Mapped[Supplier] = relationship(lazy="joined")
    lines: Mapped[list["ReceiptLine"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ReceiptLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "receipt_lines"

    receipt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("receipts.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"))
    quantity: Mapped[Decimal]  # as entered
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"))
    quantity_base: Mapped[Decimal]
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4))  # per base unit
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_movements.id"))

    item: Mapped[Item] = relationship(lazy="joined")
    lot: Mapped[StockLot] = relationship(lazy="joined")


class InventoryCount(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "inventory_counts"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | validated | cancelled
    started_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    validated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    validated_at: Mapped[datetime | None]
    notes: Mapped[str | None] = mapped_column(Text)

    warehouse: Mapped[Warehouse] = relationship(lazy="joined")
    lines: Mapped[list["InventoryCountLine"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class InventoryCountLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "inventory_count_lines"
    __table_args__ = (UniqueConstraint("inventory_count_id", "lot_id"),)

    inventory_count_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("inventory_counts.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"))
    system_quantity: Mapped[Decimal]
    counted_quantity: Mapped[Decimal | None]

    lot: Mapped[StockLot] = relationship(lazy="joined")
