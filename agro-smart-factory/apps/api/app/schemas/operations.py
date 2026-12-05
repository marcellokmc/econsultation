"""Maintenance, HR, energy/environment, documents schemas."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import EmailStr, Field

from app.schemas.common import In, Out

# ------------------------------------------------------------------ maintenance


class MachineIn(In):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=60)
    manufacturer: str | None = None
    model: str | None = None
    serial_number: str | None = None
    line_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    power_kw: Decimal | None = Field(default=None, ge=0)
    status: Literal["operational", "down", "maintenance", "retired"] = "operational"
    commissioned_at: date | None = None
    notes: str | None = None


class MachineOut(Out):
    id: uuid.UUID
    code: str
    name: str
    category: str | None
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    line_id: uuid.UUID | None
    site_id: uuid.UUID | None
    power_kw: Decimal | None
    status: str
    commissioned_at: date | None
    notes: str | None


class MaintenancePlanIn(In):
    machine_id: uuid.UUID
    title: str = Field(min_length=2, max_length=200)
    frequency_days: int = Field(ge=1, le=3650)
    instructions: str | None = None
    next_due_at: date
    is_active: bool = True


class MaintenancePlanOut(Out):
    id: uuid.UUID
    machine_id: uuid.UUID
    title: str
    frequency_days: int
    instructions: str | None
    last_done_at: date | None
    next_due_at: date
    is_active: bool


class MaintenanceOrderIn(In):
    machine_id: uuid.UUID
    order_type: Literal["corrective", "preventive", "improvement"]
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    title: str = Field(min_length=2, max_length=255)
    description: str | None = None
    failure_mode: str | None = Field(default=None, max_length=120)
    planned_for: date | None = None
    assigned_to: uuid.UUID | None = None
    machine_down: bool = False


class MaintenanceCompleteIn(In):
    downtime_minutes: int = Field(default=0, ge=0)
    labor_hours: Decimal = Field(default=Decimal("0"), ge=0)
    labor_cost: Decimal = Field(default=Decimal("0"), ge=0)
    external_cost: Decimal = Field(default=Decimal("0"), ge=0)
    resolution_notes: str | None = None


class PartUsageIn(In):
    item_id: uuid.UUID
    warehouse_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    lot_id: uuid.UUID | None = None


class MaintenanceOrderOut(Out):
    id: uuid.UUID
    number: str
    machine_id: uuid.UUID
    plan_id: uuid.UUID | None
    order_type: str
    priority: str
    status: str
    title: str
    description: str | None
    failure_mode: str | None
    requested_by: uuid.UUID | None
    assigned_to: uuid.UUID | None
    requested_at: datetime
    planned_for: date | None
    started_at: datetime | None
    completed_at: datetime | None
    downtime_minutes: int
    labor_hours: Decimal
    labor_cost: Decimal
    parts_cost: Decimal
    external_cost: Decimal
    resolution_notes: str | None


# ------------------------------------------------------------------ HR


class PositionIn(In):
    title: str = Field(min_length=2, max_length=120)
    department: str | None = None


class PositionOut(Out):
    id: uuid.UUID
    title: str
    department: str | None


class TeamIn(In):
    name: str = Field(min_length=1, max_length=120)
    site_id: uuid.UUID | None = None
    shift: Literal["morning", "afternoon", "night", "day"] | None = None
    shift_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    shift_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")


class TeamOut(Out):
    id: uuid.UUID
    name: str
    site_id: uuid.UUID | None
    shift: str | None
    shift_start: str | None
    shift_end: str | None


class EmployeeIn(In):
    matricule: str = Field(min_length=1, max_length=30)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    position_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    phone: str | None = None
    email: EmailStr | None = None
    hire_date: date | None = None
    contract_type: str | None = None
    hourly_cost: Decimal = Field(default=Decimal("0"), ge=0)
    status: Literal["active", "inactive"] = "active"


class EmployeeOut(Out):
    id: uuid.UUID
    matricule: str
    first_name: str
    last_name: str
    position_id: uuid.UUID | None
    team_id: uuid.UUID | None
    phone: str | None
    email: str | None
    hire_date: date | None
    contract_type: str | None
    hourly_cost: Decimal
    status: str


class AttendanceIn(In):
    employee_id: uuid.UUID
    work_date: date
    status: Literal["present", "absent", "late", "leave", "sick"]
    check_in: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    check_out: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    hours_worked: Decimal = Field(default=Decimal("0"), ge=0, le=24)
    notes: str | None = None


class AttendanceOut(Out):
    id: uuid.UUID
    employee_id: uuid.UUID
    work_date: date
    status: str
    check_in: str | None
    check_out: str | None
    hours_worked: Decimal
    notes: str | None


class TrainingIn(In):
    title: str = Field(min_length=2, max_length=200)
    topic: str | None = None
    provider: str | None = None
    session_date: date
    duration_hours: Decimal = Field(gt=0, le=1000)
    validity_months: int | None = Field(default=None, ge=1, le=240)


class ParticipantIn(In):
    employee_id: uuid.UUID
    result: Literal["attended", "passed", "failed"] = "attended"
    valid_until: date | None = None


class ParticipantOut(Out):
    id: uuid.UUID
    employee_id: uuid.UUID
    result: str
    valid_until: date | None


class TrainingOut(Out):
    id: uuid.UUID
    title: str
    topic: str | None
    provider: str | None
    session_date: date
    duration_hours: Decimal
    validity_months: int | None


class QualificationIn(In):
    employee_id: uuid.UUID
    name: str = Field(min_length=2, max_length=200)
    issuer: str | None = None
    issued_at: date
    expires_at: date | None = None


class QualificationOut(Out):
    id: uuid.UUID
    employee_id: uuid.UUID
    name: str
    issuer: str | None
    issued_at: date
    expires_at: date | None


# ------------------------------------------------------------------ energy


class EnergyReadingIn(In):
    resource_type: Literal["electricity", "water", "diesel", "gas", "firewood", "other_fuel"]
    quantity: Decimal = Field(gt=0)
    unit: Literal["kWh", "m3", "L", "kg"]
    cost: Decimal = Field(default=Decimal("0"), ge=0)
    period_start: date
    period_end: date
    site_id: uuid.UUID | None = None
    machine_id: uuid.UUID | None = None
    source: Literal["grid", "generator", "solar", "borehole", "utility", "other"] | None = None
    notes: str | None = None


class EnergyReadingOut(Out):
    id: uuid.UUID
    resource_type: str
    quantity: Decimal
    unit: str
    cost: Decimal
    period_start: date
    period_end: date
    site_id: uuid.UUID | None
    machine_id: uuid.UUID | None
    source: str | None
    notes: str | None


class WasteIn(In):
    waste_type: Literal["organic", "plastic", "paper", "hazardous", "other"]
    quantity_kg: Decimal = Field(gt=0)
    destination: Literal["recycling", "composting", "animal_feed", "landfill", "other"]
    recorded_on: date
    site_id: uuid.UUID | None = None
    notes: str | None = None


class WasteOut(Out):
    id: uuid.UUID
    waste_type: str
    quantity_kg: Decimal
    destination: str
    recorded_on: date
    site_id: uuid.UUID | None
    notes: str | None


# ------------------------------------------------------------------ documents


class DocumentVersionOut(Out):
    id: uuid.UUID
    version: int
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    change_notes: str | None
    uploaded_by: uuid.UUID | None
    uploaded_at: datetime


class DocumentOut(Out):
    id: uuid.UUID
    code: str
    title: str
    doc_type: str
    description: str | None
    status: str
    current_version: int
    owner_user_id: uuid.UUID | None
    created_at: datetime
    versions: list[DocumentVersionOut]


class AccessLogOut(Out):
    id: uuid.UUID
    version_id: uuid.UUID | None
    user_id: uuid.UUID
    action: str
    accessed_at: datetime
