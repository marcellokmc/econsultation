"""Recipes (versioned formulations), production lines and manufacturing orders."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Money, SoftDelete, TenantMixin, Timestamps, UUIDPk, utcnow
from app.models.catalog import Item, Unit
from app.models.stock import StockLot

ORDER_STATUSES = ("draft", "planned", "released", "in_progress", "completed", "closed", "cancelled")


class Recipe(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    __tablename__ = "recipes"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    product_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"), index=True)
    description: Mapped[str | None] = mapped_column(Text)

    product: Mapped[Item] = relationship(lazy="joined")
    versions: Mapped[list["RecipeVersion"]] = relationship(
        back_populates="recipe", lazy="selectin", order_by="RecipeVersion.version"
    )


class RecipeVersion(UUIDPk, Timestamps, TenantMixin, Base):
    """A formulation version. Once approved it is immutable; changes create a new version."""

    __tablename__ = "recipe_versions"
    __table_args__ = (UniqueConstraint("recipe_id", "version"),)

    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | approved | archived
    batch_quantity: Mapped[Decimal]  # output quantity in product base unit for this formulation
    expected_yield_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("100"))
    instructions: Mapped[str | None] = mapped_column(Text)
    change_notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None]

    recipe: Mapped[Recipe] = relationship(back_populates="versions")
    lines: Mapped[list["RecipeLine"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="RecipeLine.sort_order"
    )


class RecipeLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "recipe_lines"

    recipe_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipe_versions.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[Decimal]  # as entered, in unit_id
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"))
    quantity_base: Mapped[Decimal]  # converted to the ingredient base unit
    loss_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)

    item: Mapped[Item] = relationship(lazy="joined")
    unit: Mapped[Unit] = relationship(lazy="joined")


class ProductionLine(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "production_lines"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    capacity_per_hour: Mapped[Decimal | None]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ProductionOrder(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "production_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    product_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"), index=True)
    recipe_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipe_versions.id"))
    line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("production_lines.id"))
    source_warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    output_warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    planned_quantity: Mapped[Decimal]
    planned_start: Mapped[datetime | None]
    planned_end: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    actual_start: Mapped[datetime | None]
    actual_end: Mapped[datetime | None]
    labor_hours: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    machine_hours: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    energy_kwh: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    downtime_minutes: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None]
    # Snapshots frozen at closure (for reporting stability).
    theoretical_cost: Mapped[Decimal | None] = mapped_column(Money)
    actual_cost: Mapped[Decimal | None] = mapped_column(Money)

    product: Mapped[Item] = relationship(lazy="joined")
    recipe_version: Mapped[RecipeVersion] = relationship(lazy="joined")
    line: Mapped[ProductionLine | None] = relationship(lazy="joined")


class ProductionOperator(UUIDPk, TenantMixin, Base):
    __tablename__ = "production_operators"
    __table_args__ = (UniqueConstraint("production_order_id", "employee_id"),)

    production_order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("production_orders.id", ondelete="CASCADE"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"))
    role: Mapped[str | None] = mapped_column(String(60))
    hours: Mapped[Decimal] = mapped_column(default=Decimal("0"))


class ProductionConsumption(UUIDPk, TenantMixin, Base):
    __tablename__ = "production_consumptions"

    production_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("production_orders.id"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    quantity: Mapped[Decimal]  # positive, base unit
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_movements.id"))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(default=utcnow)

    item: Mapped[Item] = relationship(lazy="joined")
    lot: Mapped[StockLot] = relationship(lazy="joined")


class ProductionRecord(UUIDPk, TenantMixin, Base):
    """Declared output: creates a finished/semi-finished lot."""

    __tablename__ = "production_records"

    production_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("production_orders.id"), index=True)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    quantity: Mapped[Decimal]
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_movements.id"))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(default=utcnow)

    lot: Mapped[StockLot] = relationship(lazy="joined", foreign_keys=[lot_id])


class ProductionLoss(UUIDPk, TenantMixin, Base):
    __tablename__ = "production_losses"

    production_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("production_orders.id"), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[Decimal]
    loss_type: Mapped[str] = mapped_column(String(20))  # scrap | rework | process_loss | spill
    reason: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(default=utcnow)
