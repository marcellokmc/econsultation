"""Sales, maintenance, HR, energy/environment, documents, traceability events, notifications,
AI conversations and offline sync operations."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Money, SoftDelete, TenantMixin, Timestamps, UUIDPk, utcnow
from app.models.catalog import Customer, Item
from app.models.identity import JsonB
from app.models.stock import StockLot

# ---------------------------------------------------------------- Sales


class CustomerPrice(UUIDPk, Timestamps, TenantMixin, Base):
    """Price list entry. customer_id NULL = general tariff."""

    __tablename__ = "customer_prices"

    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class SalesOrder(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "sales_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    order_date: Mapped[date] = mapped_column(Date, index=True)
    requested_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    # draft | confirmed | partially_shipped | shipped | invoiced | cancelled
    sales_rep_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    total_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    customer: Mapped[Customer] = relationship(lazy="joined")
    lines: Mapped[list["SalesOrderLine"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="SalesOrderLine.sort_order"
    )


class SalesOrderLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "sales_order_lines"

    sales_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales_orders.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[Decimal]
    unit_price: Mapped[Decimal] = mapped_column(Money)
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    shipped_quantity: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    item: Mapped[Item] = relationship(lazy="joined")


class Shipment(UUIDPk, Timestamps, TenantMixin, Base):
    """Delivery note (bon de livraison)."""

    __tablename__ = "shipments"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    sales_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("warehouses.id"))
    shipped_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    carrier: Mapped[str | None] = mapped_column(String(120))
    vehicle: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)
    shipped_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    customer: Mapped[Customer] = relationship(lazy="joined")
    lines: Mapped[list["ShipmentLine"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ShipmentLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "shipment_lines"

    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), index=True)
    sales_order_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales_order_lines.id"))
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    quantity: Mapped[Decimal]
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_movements.id"))

    item: Mapped[Item] = relationship(lazy="joined")
    lot: Mapped[StockLot] = relationship(lazy="joined")


class Invoice(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales_orders.id"))
    shipment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shipments.id"))
    issue_date: Mapped[date] = mapped_column(Date, index=True)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="issued")  # issued | paid | cancelled
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("18"))
    total_excl_tax: Mapped[Decimal] = mapped_column(Money)
    tax_amount: Mapped[Decimal] = mapped_column(Money)
    total_incl_tax: Mapped[Decimal] = mapped_column(Money)
    paid_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))

    customer: Mapped[Customer] = relationship(lazy="joined")
    lines: Mapped[list["InvoiceLine"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class InvoiceLine(UUIDPk, TenantMixin, Base):
    __tablename__ = "invoice_lines"

    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    description: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[Decimal]
    unit_price: Mapped[Decimal] = mapped_column(Money)
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    line_total: Mapped[Decimal] = mapped_column(Money)


# ---------------------------------------------------------------- Maintenance


class Machine(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    __tablename__ = "machines"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"))
    line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("production_lines.id"))
    category: Mapped[str | None] = mapped_column(String(60))
    manufacturer: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120))
    serial_number: Mapped[str | None] = mapped_column(String(120))
    commissioned_at: Mapped[date | None] = mapped_column(Date)
    power_kw: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="operational")
    # operational | down | maintenance | retired
    notes: Mapped[str | None] = mapped_column(Text)


class MaintenancePlan(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "maintenance_plans"

    machine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("machines.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    frequency_days: Mapped[int] = mapped_column(Integer)
    instructions: Mapped[str | None] = mapped_column(Text)
    last_done_at: Mapped[date | None] = mapped_column(Date)
    next_due_at: Mapped[date] = mapped_column(Date, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class MaintenanceOrder(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "maintenance_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    machine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("machines.id"), index=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("maintenance_plans.id"))
    order_type: Mapped[str] = mapped_column(String(20))  # corrective | preventive | improvement
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low | normal | high | urgent
    status: Mapped[str] = mapped_column(String(20), default="requested", index=True)
    # requested | planned | in_progress | done | cancelled
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    failure_mode: Mapped[str | None] = mapped_column(String(120))
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    planned_for: Mapped[date | None] = mapped_column(Date)
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    downtime_minutes: Mapped[int] = mapped_column(Integer, default=0)
    labor_hours: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    labor_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    parts_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    external_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    resolution_notes: Mapped[str | None] = mapped_column(Text)

    machine: Mapped[Machine] = relationship(lazy="joined")


class MaintenancePartUsage(UUIDPk, TenantMixin, Base):
    __tablename__ = "maintenance_part_usages"

    maintenance_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("maintenance_orders.id"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"))
    quantity: Mapped[Decimal]
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_movements.id"))


# ---------------------------------------------------------------- HR


class Position(UUIDPk, TenantMixin, Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("tenant_id", "title"),)

    title: Mapped[str] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(120))


class Team(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)

    name: Mapped[str] = mapped_column(String(120))
    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"))
    shift: Mapped[str | None] = mapped_column(String(20))  # morning | afternoon | night | day
    shift_start: Mapped[str | None] = mapped_column(String(5))  # HH:MM
    shift_end: Mapped[str | None] = mapped_column(String(5))


class Employee(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("tenant_id", "matricule"),)

    matricule: Mapped[str] = mapped_column(String(30))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    position_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("positions.id"))
    team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teams.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    hire_date: Mapped[date | None] = mapped_column(Date)
    contract_type: Mapped[str | None] = mapped_column(String(30))
    hourly_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | inactive


class Attendance(UUIDPk, TenantMixin, Base):
    __tablename__ = "attendances"
    __table_args__ = (UniqueConstraint("employee_id", "work_date"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    work_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20))  # present | absent | late | leave | sick
    check_in: Mapped[str | None] = mapped_column(String(5))
    check_out: Mapped[str | None] = mapped_column(String(5))
    hours_worked: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class Training(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "trainings"

    title: Mapped[str] = mapped_column(String(200))
    topic: Mapped[str | None] = mapped_column(String(120))  # hygiene | haccp | safety | machine ...
    provider: Mapped[str | None] = mapped_column(String(200))
    session_date: Mapped[date] = mapped_column(Date)
    duration_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    validity_months: Mapped[int | None] = mapped_column(Integer)


class TrainingParticipation(UUIDPk, TenantMixin, Base):
    __tablename__ = "training_participations"
    __table_args__ = (UniqueConstraint("training_id", "employee_id"),)

    training_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trainings.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    result: Mapped[str] = mapped_column(String(20), default="attended")  # attended | passed | failed
    valid_until: Mapped[date | None] = mapped_column(Date)


class Qualification(UUIDPk, TenantMixin, Base):
    """Habilitation (e.g. forklift, electrical, CCP monitoring)."""

    __tablename__ = "qualifications"

    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    issuer: Mapped[str | None] = mapped_column(String(200))
    issued_at: Mapped[date] = mapped_column(Date)
    expires_at: Mapped[date | None] = mapped_column(Date, index=True)


# ---------------------------------------------------------------- Energy & environment


class EnergyReading(UUIDPk, TenantMixin, Base):
    __tablename__ = "energy_readings"

    resource_type: Mapped[str] = mapped_column(String(20), index=True)
    # electricity | water | diesel | gas | firewood | other_fuel
    quantity: Mapped[Decimal]
    unit: Mapped[str] = mapped_column(String(10))  # kWh | m3 | L | kg
    cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    period_start: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date] = mapped_column(Date)
    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"))
    machine_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("machines.id"), index=True)
    source: Mapped[str | None] = mapped_column(String(30))  # grid | generator | solar | borehole | utility
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class WasteRecord(UUIDPk, TenantMixin, Base):
    __tablename__ = "waste_records"

    waste_type: Mapped[str] = mapped_column(String(20))  # organic | plastic | paper | hazardous | other
    quantity_kg: Mapped[Decimal]
    destination: Mapped[str] = mapped_column(String(20))  # recycling|composting|animal_feed|landfill|other
    recorded_on: Mapped[date] = mapped_column(Date, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sites.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


# ---------------------------------------------------------------- Documents


class Document(UUIDPk, Timestamps, SoftDelete, TenantMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(30), index=True)
    # procedure | instruction | technical_sheet | quality | haccp | report | certificate | other
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active")  # draft | active | archived
    current_version: Mapped[int] = mapped_column(Integer, default=0)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    related_type: Mapped[str | None] = mapped_column(String(40))
    related_id: Mapped[uuid.UUID | None]

    versions: Mapped[list["DocumentVersion"]] = relationship(lazy="selectin", order_by="DocumentVersion.version")


class DocumentVersion(UUIDPk, TenantMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version"),)

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(255))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    change_notes: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(default=utcnow)


class DocumentAccessLog(UUIDPk, TenantMixin, Base):
    __tablename__ = "document_access_logs"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_versions.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(20))  # view | download
    accessed_at: Mapped[datetime] = mapped_column(default=utcnow)


# ---------------------------------------------------------------- Traceability


class TraceabilityEvent(UUIDPk, TenantMixin, Base):
    """Chronological journal of significant lot events (complements the movement ledger)."""

    __tablename__ = "traceability_events"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(30))
    # received | consumed | produced | quality_check | released | rejected | blocked | shipped |
    # transferred | adjusted
    quantity: Mapped[Decimal | None]
    reference_type: Mapped[str | None] = mapped_column(String(40))
    reference_id: Mapped[uuid.UUID | None]
    related_lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_lots.id"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    occurred_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)


# ---------------------------------------------------------------- Notifications


class Notification(UUIDPk, TenantMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("tenant_id", "dedup_key"),)

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)  # NULL = broadcast
    required_permission: Mapped[str | None] = mapped_column(String(60))
    category: Mapped[str] = mapped_column(String(30))  # stock | expiry | quality | maintenance | system
    level: Mapped[str] = mapped_column(String(10), default="info")  # info | warning | critical
    title: Mapped[str] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(255))
    dedup_key: Mapped[str | None] = mapped_column(String(160))
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


# ---------------------------------------------------------------- AI


class AIConversation(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "ai_conversations"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))

    messages: Mapped[list["AIMessage"]] = relationship(lazy="selectin", order_by="AIMessage.created_at")


class AIMessage(UUIDPk, TenantMixin, Base):
    __tablename__ = "ai_messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)  # tool results, sources, missing data
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AIAuditLog(UUIDPk, TenantMixin, Base):
    __tablename__ = "ai_audit_logs"

    conversation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ai_conversations.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str | None] = mapped_column(String(80))
    question: Mapped[str] = mapped_column(Text)
    tools_called: Mapped[list[dict[str, Any]]] = mapped_column(JsonB, default=list)
    tools_denied: Mapped[list[str]] = mapped_column(JsonB, default=list)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))  # ok | error
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


# ---------------------------------------------------------------- Offline sync


class SyncOperation(UUIDPk, TenantMixin, Base):
    __tablename__ = "sync_operations"
    __table_args__ = (UniqueConstraint("tenant_id", "client_op_id"),)

    client_op_id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    op_type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JsonB)
    status: Mapped[str] = mapped_column(String(20))  # applied | rejected
    result: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)
    client_timestamp: Mapped[datetime]
    processed_at: Mapped[datetime] = mapped_column(default=utcnow)


# ---------------------------------------------------------------- Integrations (outbox)


class IntegrationEvent(UUIDPk, TenantMixin, Base):
    """Transactional outbox: written in the same transaction as the business change, dispatched later
    (signed webhook to n8n / e-mail). Guarantees no event is lost and none is sent for a rolled-back change."""

    __tablename__ = "integration_events"

    event_type: Mapped[str] = mapped_column(String(60), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending | sent | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    sent_at: Mapped[datetime | None]
