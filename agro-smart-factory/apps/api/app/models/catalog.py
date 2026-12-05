"""Master data: units, items (raw materials, packaging, semi-finished, finished...), partners, warehouses."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Money, SoftDelete, TenantMixin, Timestamps, UUIDPk
from app.models.identity import JsonB

ITEM_KINDS = ("raw_material", "packaging", "semi_finished", "finished_product", "consumable", "spare_part")


class Unit(UUIDPk, TenantMixin, Base):
    """Measurement unit. factor_to_base converts to the dimension base (kg, L, unit)."""

    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(60))
    dimension: Mapped[str] = mapped_column(String(10))  # mass | volume | count
    factor_to_base: Mapped[Decimal] = mapped_column(Numeric(20, 8))


class ItemCategory(UUIDPk, TenantMixin, Base):
    __tablename__ = "item_categories"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)

    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str | None] = mapped_column(String(30))


class Item(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    """Stockable article. Product / Ingredient / Packaging are logical views by `kind` (ADR-004)."""

    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("item_categories.id"))
    base_unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"))
    density_kg_per_l: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    density_validated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    density_validated_at: Mapped[datetime | None]
    standard_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))  # per base unit
    sale_price: Mapped[Decimal | None] = mapped_column(Money)
    min_stock: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    reorder_quantity: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    shelf_life_days: Mapped[int | None] = mapped_column(Integer)
    stock_strategy: Mapped[str] = mapped_column(String(4), default="FEFO")  # FEFO | FIFO
    requires_quality_release: Mapped[bool] = mapped_column(Boolean, default=False)
    barcode: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)

    base_unit: Mapped[Unit] = relationship(lazy="joined")
    category: Mapped[ItemCategory | None] = relationship(lazy="joined")

    @property
    def base_unit_code(self) -> str:
        return self.base_unit.code


class ItemUnitConversion(UUIDPk, TenantMixin, Base):
    """Item-specific packaging unit: 1 `unit` = `factor` base units of the item (e.g. carton = 12)."""

    __tablename__ = "item_unit_conversions"
    __table_args__ = (UniqueConstraint("item_id", "unit_id"),)

    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"))
    factor: Mapped[Decimal] = mapped_column(Numeric(20, 8))


class Supplier(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(String(2))
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    rating: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)


class Customer(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    customer_type: Mapped[str] = mapped_column(String(30), default="retailer")
    contact_name: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(2))
    credit_limit: Mapped[Decimal | None] = mapped_column(Money)
    sales_rep_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text)


class Warehouse(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "warehouses"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="general")  # raw|finished|quarantine|general
    temperature_min: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    temperature_max: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
