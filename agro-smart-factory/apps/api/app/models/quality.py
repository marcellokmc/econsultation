"""Quality & HACCP: control plans, HACCP points (CCP/PRPo), checks, non-conformities, CAPA,
lot release decisions, complaints and audits."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TenantMixin, Timestamps, UUIDPk, utcnow


class HACCPPoint(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "haccp_points"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    point_type: Mapped[str] = mapped_column(String(10))  # CCP | PRPo
    process_step: Mapped[str] = mapped_column(String(200))
    hazard_type: Mapped[str] = mapped_column(String(20))  # biological|chemical|physical|allergen
    hazard_description: Mapped[str | None] = mapped_column(Text)
    parameter: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str | None] = mapped_column(String(20))
    critical_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    critical_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    target_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    monitoring_frequency: Mapped[str | None] = mapped_column(String(120))
    monitoring_method: Mapped[str | None] = mapped_column(Text)
    corrective_action: Mapped[str | None] = mapped_column(Text)
    verification_method: Mapped[str | None] = mapped_column(Text)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))
    line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("production_lines.id"))
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | validated | archived
    validated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    validated_at: Mapped[datetime | None]


class HACCPMonitoringRecord(UUIDPk, TenantMixin, Base):
    __tablename__ = "haccp_monitoring_records"

    haccp_point_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("haccp_points.id"), index=True)
    production_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("production_orders.id"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_lots.id"))
    value: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    is_within_limits: Mapped[bool] = mapped_column(Boolean)
    measured_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    measured_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    non_conformity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("non_conformities.id"))


class QualityPlan(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "quality_plans"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)

    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    stage: Mapped[str] = mapped_column(String(20), index=True)  # reception | in_process | finished_product
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))  # NULL = every item
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | validated
    validated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    validated_at: Mapped[datetime | None]

    checkpoints: Mapped[list["QualityCheckpoint"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="QualityCheckpoint.sort_order"
    )


class QualityCheckpoint(UUIDPk, TenantMixin, Base):
    __tablename__ = "quality_checkpoints"

    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quality_plans.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    value_type: Mapped[str] = mapped_column(String(10))  # numeric | boolean | text
    unit: Mapped[str | None] = mapped_column(String(20))
    min_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    max_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    expected_bool: Mapped[bool | None] = mapped_column(Boolean)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False)
    haccp_point_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("haccp_points.id"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class QualityCheck(UUIDPk, TenantMixin, Base):
    __tablename__ = "quality_checks"

    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quality_plans.id"), index=True)
    stage: Mapped[str] = mapped_column(String(20))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    production_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("production_orders.id"))
    result: Mapped[str] = mapped_column(String(10))  # pass | fail
    performed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    performed_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    notes: Mapped[str | None] = mapped_column(Text)

    plan: Mapped[QualityPlan] = relationship(lazy="joined")
    results: Mapped[list["QualityCheckResult"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class QualityCheckResult(UUIDPk, TenantMixin, Base):
    __tablename__ = "quality_check_results"

    check_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quality_checks.id", ondelete="CASCADE"), index=True)
    checkpoint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quality_checkpoints.id"))
    numeric_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    bool_value: Mapped[bool | None] = mapped_column(Boolean)
    text_value: Mapped[str | None] = mapped_column(Text)
    is_conform: Mapped[bool] = mapped_column(Boolean)


class NonConformity(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "non_conformities"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(20))  # quality_check|haccp|complaint|audit|internal|supplier
    severity: Mapped[str] = mapped_column(String(10))  # minor | major | critical
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    production_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("production_orders.id"))
    quality_check_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("quality_checks.id"))
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    # open | investigating | action_pending | closed
    detected_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    detected_at: Mapped[datetime] = mapped_column(default=utcnow)
    root_cause: Mapped[str | None] = mapped_column(Text)
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None]
    verification_notes: Mapped[str | None] = mapped_column(Text)

    actions: Mapped[list["CorrectiveAction"]] = relationship(lazy="selectin")


class CorrectiveAction(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "corrective_actions"

    non_conformity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("non_conformities.id"), index=True)
    action_type: Mapped[str] = mapped_column(String(20))  # correction | corrective | preventive
    description: Mapped[str] = mapped_column(Text)
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned|in_progress|done|verified
    completed_at: Mapped[datetime | None]
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None]
    effectiveness_notes: Mapped[str | None] = mapped_column(Text)


class LotReleaseDecision(UUIDPk, TenantMixin, Base):
    """Human decision on a lot's quality status (always audited, never automated)."""

    __tablename__ = "lot_release_decisions"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    previous_status: Mapped[str] = mapped_column(String(20))
    decision: Mapped[str] = mapped_column(String(20))  # released | rejected | blocked | quarantine
    reason: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime] = mapped_column(default=utcnow)


class CustomerComplaint(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "customer_complaints"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    number: Mapped[str] = mapped_column(String(40))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_lots.id"))
    received_at: Mapped[datetime] = mapped_column(default=utcnow)
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10), default="minor")
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | investigating | closed
    response: Mapped[str | None] = mapped_column(Text)
    non_conformity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("non_conformities.id"))


class QualityAudit(UUIDPk, Timestamps, TenantMixin, Base):
    __tablename__ = "quality_audits"

    title: Mapped[str] = mapped_column(String(255))
    audit_type: Mapped[str] = mapped_column(String(20))  # internal | external | supplier | certification
    scope: Mapped[str | None] = mapped_column(Text)
    auditor: Mapped[str | None] = mapped_column(String(200))
    planned_date: Mapped[date] = mapped_column(Date)
    performed_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned | done | cancelled
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    findings: Mapped[str | None] = mapped_column(Text)
