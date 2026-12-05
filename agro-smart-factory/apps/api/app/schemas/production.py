import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.schemas.common import In, Out

Pos = Field(gt=0, max_digits=18, decimal_places=4)


class RecipeLineIn(In):
    item_id: uuid.UUID
    quantity: Decimal = Pos
    unit_id: uuid.UUID | None = None
    loss_pct: Decimal = Field(default=Decimal("0"), ge=0, lt=100)
    notes: str | None = None


class RecipeVersionIn(In):
    batch_quantity: Decimal = Pos
    expected_yield_pct: Decimal = Field(default=Decimal("100"), gt=0, le=200)
    instructions: str | None = None
    change_notes: str | None = None
    lines: list[RecipeLineIn] = Field(min_length=1, max_length=100)


class RecipeIn(In):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    product_item_id: uuid.UUID
    description: str | None = None
    version: RecipeVersionIn


class RecipeLineOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    quantity: Decimal
    unit_id: uuid.UUID
    quantity_base: Decimal
    loss_pct: Decimal
    notes: str | None


class RecipeVersionOut(Out):
    id: uuid.UUID
    recipe_id: uuid.UUID
    version: int
    status: str
    batch_quantity: Decimal
    expected_yield_pct: Decimal
    instructions: str | None
    change_notes: str | None
    created_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    created_at: datetime
    lines: list[RecipeLineOut]


class RecipeOut(Out):
    id: uuid.UUID
    code: str
    name: str
    product_item_id: uuid.UUID
    description: str | None
    versions: list[RecipeVersionOut]


class ProductionLineIn(In):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    site_id: uuid.UUID | None = None
    capacity_per_hour: Decimal | None = Field(default=None, gt=0)
    is_active: bool = True


class ProductionLineOut(Out):
    id: uuid.UUID
    code: str
    name: str
    site_id: uuid.UUID | None
    capacity_per_hour: Decimal | None
    is_active: bool


class OrderIn(In):
    product_item_id: uuid.UUID
    recipe_version_id: uuid.UUID | None = None
    planned_quantity: Decimal = Pos
    source_warehouse_id: uuid.UUID
    output_warehouse_id: uuid.UUID
    line_id: uuid.UUID | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    notes: str | None = None


class OrderOut(Out):
    id: uuid.UUID
    number: str
    product_item_id: uuid.UUID
    recipe_version_id: uuid.UUID
    line_id: uuid.UUID | None
    source_warehouse_id: uuid.UUID
    output_warehouse_id: uuid.UUID
    planned_quantity: Decimal
    planned_start: datetime | None
    planned_end: datetime | None
    status: str
    actual_start: datetime | None
    actual_end: datetime | None
    labor_hours: Decimal
    machine_hours: Decimal
    energy_kwh: Decimal
    downtime_minutes: int
    notes: str | None
    closed_at: datetime | None
    theoretical_cost: Decimal | None
    actual_cost: Decimal | None
    created_at: datetime


class ConsumeIn(In):
    item_id: uuid.UUID
    quantity: Decimal = Pos
    lot_id: uuid.UUID | None = None


class BackflushIn(In):
    output_quantity: Decimal = Pos


class ConsumptionOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal
    unit_cost: Decimal
    recorded_at: datetime


class OutputIn(In):
    quantity: Decimal = Pos
    lot_number: str | None = Field(default=None, max_length=60)
    expiry_date: date | None = None
    manufactured_at: date | None = None


class OutputOut(Out):
    id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal
    recorded_at: datetime


class LossIn(In):
    quantity: Decimal = Pos
    loss_type: Literal["scrap", "rework", "process_loss", "spill"]
    item_id: uuid.UUID | None = None
    reason: str | None = None


class LossOut(Out):
    id: uuid.UUID
    item_id: uuid.UUID | None
    quantity: Decimal
    loss_type: str
    reason: str | None
    recorded_at: datetime


class OperatorIn(In):
    employee_id: uuid.UUID
    role: str | None = None
    hours: Decimal = Field(default=Decimal("0"), ge=0, le=1000)


class OperatorOut(Out):
    id: uuid.UUID
    employee_id: uuid.UUID
    role: str | None
    hours: Decimal


class TimesIn(In):
    labor_hours: Decimal | None = Field(default=None, ge=0)
    machine_hours: Decimal | None = Field(default=None, ge=0)
    energy_kwh: Decimal | None = Field(default=None, ge=0)
    downtime_minutes: int | None = Field(default=None, ge=0)


class CancelIn(In):
    reason: str = Field(min_length=3, max_length=500)
