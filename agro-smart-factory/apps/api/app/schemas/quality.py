import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.schemas.common import In, Out

Severity = Literal["minor", "major", "critical"]


class HACCPPointIn(In):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    point_type: Literal["CCP", "PRPo"]
    process_step: str = Field(min_length=1, max_length=200)
    hazard_type: Literal["biological", "chemical", "physical", "allergen"]
    hazard_description: str | None = None
    parameter: str = Field(min_length=1, max_length=120)
    unit: str | None = Field(default=None, max_length=20)
    critical_min: Decimal | None = None
    critical_max: Decimal | None = None
    target_value: Decimal | None = None
    monitoring_frequency: str | None = Field(default=None, max_length=120)
    monitoring_method: str | None = None
    corrective_action: str | None = None
    verification_method: str | None = None
    item_id: uuid.UUID | None = None
    line_id: uuid.UUID | None = None


class HACCPPointOut(Out):
    id: uuid.UUID
    code: str
    name: str
    point_type: str
    process_step: str
    hazard_type: str
    hazard_description: str | None
    parameter: str
    unit: str | None
    critical_min: Decimal | None
    critical_max: Decimal | None
    target_value: Decimal | None
    monitoring_frequency: str | None
    monitoring_method: str | None
    corrective_action: str | None
    verification_method: str | None
    item_id: uuid.UUID | None
    line_id: uuid.UUID | None
    status: str
    validated_by: uuid.UUID | None
    validated_at: datetime | None


class MonitoringIn(In):
    haccp_point_id: uuid.UUID
    value: Decimal
    lot_id: uuid.UUID | None = None
    production_order_id: uuid.UUID | None = None
    measured_at: datetime | None = None
    notes: str | None = None


class MonitoringOut(Out):
    id: uuid.UUID
    haccp_point_id: uuid.UUID
    value: Decimal
    is_within_limits: bool
    lot_id: uuid.UUID | None
    production_order_id: uuid.UUID | None
    measured_at: datetime
    measured_by: uuid.UUID | None
    notes: str | None
    non_conformity_id: uuid.UUID | None


class CheckpointIn(In):
    name: str = Field(min_length=1, max_length=200)
    value_type: Literal["numeric", "boolean", "text"]
    unit: str | None = None
    min_value: Decimal | None = None
    max_value: Decimal | None = None
    expected_bool: bool | None = None
    is_critical: bool = False
    haccp_point_id: uuid.UUID | None = None


class CheckpointOut(Out):
    id: uuid.UUID
    name: str
    value_type: str
    unit: str | None
    min_value: Decimal | None
    max_value: Decimal | None
    expected_bool: bool | None
    is_critical: bool
    haccp_point_id: uuid.UUID | None


class PlanIn(In):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    stage: Literal["reception", "in_process", "finished_product"]
    item_id: uuid.UUID | None = None
    is_active: bool = True
    checkpoints: list[CheckpointIn] = Field(min_length=1, max_length=100)


class PlanOut(Out):
    id: uuid.UUID
    code: str
    name: str
    stage: str
    item_id: uuid.UUID | None
    is_active: bool
    status: str
    validated_by: uuid.UUID | None
    validated_at: datetime | None
    checkpoints: list[CheckpointOut]


class ResultIn(In):
    checkpoint_id: uuid.UUID
    numeric_value: Decimal | None = None
    bool_value: bool | None = None
    text_value: str | None = None
    is_conform: bool | None = None


class CheckIn(In):
    plan_id: uuid.UUID
    lot_id: uuid.UUID | None = None
    production_order_id: uuid.UUID | None = None
    performed_at: datetime | None = None
    notes: str | None = None
    results: list[ResultIn] = Field(min_length=1)


class ResultOut(Out):
    checkpoint_id: uuid.UUID
    numeric_value: Decimal | None
    bool_value: bool | None
    text_value: str | None
    is_conform: bool


class CheckOut(Out):
    id: uuid.UUID
    plan_id: uuid.UUID
    stage: str
    lot_id: uuid.UUID | None
    production_order_id: uuid.UUID | None
    result: str
    performed_by: uuid.UUID | None
    performed_at: datetime
    notes: str | None
    results: list[ResultOut]


class NCIn(In):
    source: Literal["internal", "supplier", "audit", "complaint", "quality_check", "haccp"] = "internal"
    severity: Severity
    title: str = Field(min_length=3, max_length=255)
    description: str | None = None
    item_id: uuid.UUID | None = None
    lot_id: uuid.UUID | None = None
    production_order_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None


class NCUpdateIn(In):
    status: Literal["open", "investigating", "action_pending"] | None = None
    severity: Severity | None = None
    root_cause: str | None = None
    description: str | None = None


class NCCloseIn(In):
    verification_notes: str = Field(min_length=3)


class ActionIn(In):
    action_type: Literal["correction", "corrective", "preventive"]
    description: str = Field(min_length=3)
    responsible_user_id: uuid.UUID | None = None
    due_date: date | None = None


class ActionUpdateIn(In):
    status: Literal["planned", "in_progress", "done", "verified"]
    effectiveness_notes: str | None = None


class ActionOut(Out):
    id: uuid.UUID
    non_conformity_id: uuid.UUID
    action_type: str
    description: str
    responsible_user_id: uuid.UUID | None
    due_date: date | None
    status: str
    completed_at: datetime | None
    verified_by: uuid.UUID | None
    verified_at: datetime | None
    effectiveness_notes: str | None


class NCOut(Out):
    id: uuid.UUID
    number: str
    source: str
    severity: str
    title: str
    description: str | None
    item_id: uuid.UUID | None
    lot_id: uuid.UUID | None
    production_order_id: uuid.UUID | None
    quality_check_id: uuid.UUID | None
    supplier_id: uuid.UUID | None
    status: str
    detected_by: uuid.UUID | None
    detected_at: datetime
    root_cause: str | None
    closed_at: datetime | None
    verification_notes: str | None
    actions: list[ActionOut]


class LotDecisionIn(In):
    decision: Literal["released", "rejected", "blocked", "quarantine"]
    reason: str | None = Field(default=None, max_length=1000)


class LotDecisionOut(Out):
    id: uuid.UUID
    lot_id: uuid.UUID
    previous_status: str
    decision: str
    reason: str | None
    decided_by: uuid.UUID
    decided_at: datetime


class ComplaintIn(In):
    customer_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    lot_id: uuid.UUID | None = None
    description: str = Field(min_length=3)
    severity: Severity = "minor"
    received_at: datetime | None = None


class ComplaintUpdateIn(In):
    status: Literal["open", "investigating", "closed"]
    response: str | None = None


class ComplaintOut(Out):
    id: uuid.UUID
    number: str
    customer_id: uuid.UUID | None
    item_id: uuid.UUID | None
    lot_id: uuid.UUID | None
    received_at: datetime
    description: str
    severity: str
    status: str
    response: str | None
    non_conformity_id: uuid.UUID | None


class AuditIn(In):
    title: str = Field(min_length=3, max_length=255)
    audit_type: Literal["internal", "external", "supplier", "certification"]
    scope: str | None = None
    auditor: str | None = None
    planned_date: date
    performed_date: date | None = None
    status: Literal["planned", "done", "cancelled"] = "planned"
    score: Decimal | None = Field(default=None, ge=0, le=100)
    findings: str | None = None


class AuditOut(Out):
    id: uuid.UUID
    title: str
    audit_type: str
    scope: str | None
    auditor: str | None
    planned_date: date
    performed_date: date | None
    status: str
    score: Decimal | None
    findings: str | None
