"""Offline synchronisation (PWA).

- Snapshot: reference data a terminal needs to keep working without network.
- Operations: queued field entries replayed on reconnect. Each operation:
  * is idempotent on (tenant, client_op_id): a replay returns `duplicate` with the original result;
  * runs in its own SAVEPOINT: one failure never affects the others;
  * goes through the SAME services and permission checks as the online API;
  * is limited to an allow-list. Critical decisions (quality release, recipe approval, order closure,
    stock adjustments) are never accepted offline.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.ai.tools import to_jsonable
from app.core.context import TenantContext
from app.core.errors import DomainError
from app.models.catalog import Item, Unit, Warehouse
from app.models.operations import Employee, EnergyReading, Machine, SyncOperation
from app.models.production import ProductionOrder
from app.models.quality import HACCPPoint, QualityPlan
from app.schemas.catalog import MovementOut, ReceiptIn, ReceiptOut, TransferIn
from app.schemas.operations import AttendanceIn, AttendanceOut, EnergyReadingIn, EnergyReadingOut
from app.schemas.production import ConsumeIn, ConsumptionOut, LossIn, LossOut, OutputIn, OutputOut
from app.schemas.quality import CheckIn, CheckOut, MonitoringIn, MonitoringOut
from app.services import operations as ops_svc
from app.services import production as prod_svc
from app.services import quality as quality_svc
from app.services import stock as stock_svc

MAX_CLOCK_SKEW = timedelta(minutes=10)


class _OrderRef(BaseModel):
    model_config = ConfigDict(extra="allow")
    order_id: uuid.UUID


def _dump(schema: type[BaseModel], obj: Any) -> Any:
    if isinstance(obj, list):
        return [schema.model_validate(o).model_dump(mode="json") for o in obj]
    return schema.model_validate(obj).model_dump(mode="json")


def _split_order(payload: dict[str, Any]) -> tuple[uuid.UUID, dict[str, Any]]:
    ref = _OrderRef.model_validate(payload)
    rest = {k: v for k, v in payload.items() if k != "order_id"}
    return ref.order_id, rest


def _receipt(ctx: TenantContext, p: dict[str, Any]) -> Any:
    return _dump(ReceiptOut, stock_svc.receive(ctx, ReceiptIn.model_validate(p)))


def _transfer(ctx: TenantContext, p: dict[str, Any]) -> Any:
    d = TransferIn.model_validate(p)
    return _dump(
        MovementOut,
        stock_svc.transfer(
            ctx,
            lot_id=d.lot_id,
            from_warehouse_id=d.from_warehouse_id,
            to_warehouse_id=d.to_warehouse_id,
            quantity=d.quantity,
            reason=d.reason,
        ),
    )


def _consume(ctx: TenantContext, p: dict[str, Any]) -> Any:
    order_id, rest = _split_order(p)
    d = ConsumeIn.model_validate(rest)
    return _dump(
        ConsumptionOut, prod_svc.consume(ctx, order_id, item_id=d.item_id, quantity=d.quantity, lot_id=d.lot_id)
    )


def _output(ctx: TenantContext, p: dict[str, Any]) -> Any:
    order_id, rest = _split_order(p)
    d = OutputIn.model_validate(rest)
    return _dump(
        OutputOut,
        prod_svc.record_output(
            ctx,
            order_id,
            quantity=d.quantity,
            lot_number=d.lot_number,
            expiry_date=d.expiry_date,
            manufactured_at=d.manufactured_at,
        ),
    )


def _loss(ctx: TenantContext, p: dict[str, Any]) -> Any:
    order_id, rest = _split_order(p)
    return _dump(LossOut, prod_svc.record_loss(ctx, order_id, LossIn.model_validate(rest)))


def _check(ctx: TenantContext, p: dict[str, Any]) -> Any:
    return _dump(CheckOut, quality_svc.record_check(ctx, CheckIn.model_validate(p)))


def _monitoring(ctx: TenantContext, p: dict[str, Any]) -> Any:
    return _dump(MonitoringOut, quality_svc.record_monitoring(ctx, MonitoringIn.model_validate(p)))


def _energy(ctx: TenantContext, p: dict[str, Any]) -> Any:
    d = EnergyReadingIn.model_validate(p)
    ops_svc.check_energy_refs(ctx, d)
    r = EnergyReading(tenant_id=ctx.tenant_id, recorded_by=ctx.user_id, **d.model_dump())
    ctx.db.add(r)
    ctx.db.flush()
    return _dump(EnergyReadingOut, r)


def _attendance(ctx: TenantContext, p: dict[str, Any]) -> Any:
    return _dump(AttendanceOut, ops_svc.upsert_attendance(ctx, AttendanceIn.model_validate(p)))


@dataclass(frozen=True)
class OpType:
    permission: str
    handler: Callable[[TenantContext, dict[str, Any]], Any]


OP_TYPES: dict[str, OpType] = {
    "stock.receipt": OpType("stock.write", _receipt),
    "stock.transfer": OpType("stock.write", _transfer),
    "production.consume": OpType("production.execute", _consume),
    "production.output": OpType("production.execute", _output),
    "production.loss": OpType("production.execute", _loss),
    "quality.check": OpType("quality.write", _check),
    "quality.monitoring": OpType("quality.write", _monitoring),
    "energy.reading": OpType("energy.write", _energy),
    "hr.attendance": OpType("hr.write", _attendance),
}
# Explicitly refused offline (documented in the API contract and the security plan).
FORBIDDEN_OFFLINE = {"quality.release", "quality.decision", "recipe.approve", "production.close", "stock.adjustment"}


class OperationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_op_id: uuid.UUID
    op_type: str = Field(min_length=3, max_length=40)
    payload: dict[str, Any]
    client_timestamp: datetime


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operations: list[OperationIn] = Field(min_length=1, max_length=100)


def allowed_op_types(ctx: TenantContext) -> list[str]:
    return [name for name, op in OP_TYPES.items() if ctx.has(op.permission)]


def _result(
    op: OperationIn,
    status: str,
    *,
    code: str | None = None,
    message: str | None = None,
    result: Any = None,
    original_status: str | None = None,
) -> dict[str, Any]:
    out = {
        "client_op_id": str(op.client_op_id),
        "status": status,
        "error_code": code,
        "error_message": message,
        "result": result,
    }
    if original_status:
        out["original_status"] = original_status
    return out


def _duplicate(op: OperationIn, existing: SyncOperation) -> dict[str, Any]:
    return _result(
        op,
        "duplicate",
        code=existing.error_code,
        message=existing.error_message,
        result=existing.result or None,
        original_status=existing.status,
    )


def _find(ctx: TenantContext, client_op_id: uuid.UUID) -> SyncOperation | None:
    return ctx.db.scalars(
        select(SyncOperation).where(
            SyncOperation.tenant_id == ctx.tenant_id, SyncOperation.client_op_id == client_op_id
        )
    ).first()


def process_one(ctx: TenantContext, op: OperationIn) -> dict[str, Any]:
    existing = _find(ctx, op.client_op_id)
    if existing is not None:
        return _duplicate(op, existing)
    ts = op.client_timestamp if op.client_timestamp.tzinfo else op.client_timestamp.replace(tzinfo=UTC)
    outer = ctx.db.begin_nested()
    record = SyncOperation(
        tenant_id=ctx.tenant_id,
        client_op_id=op.client_op_id,
        user_id=ctx.user_id,
        op_type=op.op_type,
        payload=to_jsonable(op.payload),
        status="processing",
        client_timestamp=ts,
    )
    ctx.db.add(record)
    try:
        ctx.db.flush()  # the unique index serialises concurrent replays of the same operation
    except IntegrityError:
        outer.rollback()
        existing = _find(ctx, op.client_op_id)
        return (
            _duplicate(op, existing)
            if existing
            else _result(op, "rejected", code="conflict", message="Opération concurrente")
        )
    spec = OP_TYPES.get(op.op_type)
    code: str | None = None
    message: str | None = None
    result: Any = None
    details: Any = None
    if spec is None:
        code = "forbidden_offline" if op.op_type in FORBIDDEN_OFFLINE else "unknown_op_type"
        message = (
            "Opération critique interdite hors ligne : à réaliser en ligne par une personne habilitée"
            if code == "forbidden_offline"
            else f"Type d'opération inconnu : {op.op_type}"
        )
    elif not ctx.has(spec.permission):
        code, message = "permission_denied", f"Permission requise : {spec.permission}"
    elif ts > datetime.now(UTC) + MAX_CLOCK_SKEW:
        code, message = "invalid_timestamp", "Horodatage client dans le futur : vérifiez l'heure du terminal"
    else:
        inner = ctx.db.begin_nested()
        try:
            result = spec.handler(ctx, op.payload)
            inner.commit()
        except ValidationError as exc:
            inner.rollback()
            code, message = "validation_failed", "Données invalides"
            details = to_jsonable([{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()])
        except DomainError as exc:
            inner.rollback()
            code, message, details = exc.code, exc.message, to_jsonable(exc.details) if exc.details else None
        except IntegrityError:
            inner.rollback()
            code, message = "conflict", "Conflit avec une donnée existante (doublon ou référence invalide)"
    record.status = "rejected" if code else "applied"
    record.error_code, record.error_message = code, message
    record.result = (
        (result if isinstance(result, dict) else {"items": result})
        if result is not None
        else ({"details": details} if details else {})
    )
    ctx.db.flush()
    outer.commit()
    if code:
        return _result(op, "rejected", code=code, message=message, result=record.result or None)
    return _result(op, "applied", result=record.result)


def process_batch(ctx: TenantContext, batch: BatchIn) -> dict[str, Any]:
    # Replay in client order: a consumption may depend on a receipt queued just before it.
    ops = sorted(batch.operations, key=lambda o: o.client_timestamp)
    return {"results": [process_one(ctx, op) for op in ops], "server_time": datetime.now(UTC)}


def snapshot(ctx: TenantContext) -> dict[str, Any]:
    t = ctx.tenant_id
    out: dict[str, Any] = {
        "generated_at": datetime.now(UTC),
        "tenant_id": t,
        "allowed_op_types": allowed_op_types(ctx),
        "forbidden_offline": sorted(FORBIDDEN_OFFLINE),
    }
    out["units"] = [
        {"id": u.id, "code": u.code, "name": u.name, "dimension": u.dimension, "factor_to_base": u.factor_to_base}
        for u in ctx.db.scalars(select(Unit).where(Unit.tenant_id == t))
    ]
    if ctx.has("catalog.read") or ctx.has("stock.read") or ctx.has("production.read"):
        out["items"] = [
            {
                "id": i.id,
                "code": i.code,
                "name": i.name,
                "kind": i.kind,
                "base_unit_id": i.base_unit_id,
                "requires_quality_release": i.requires_quality_release,
                "shelf_life_days": i.shelf_life_days,
            }
            for i in ctx.db.scalars(
                select(Item)
                .where(Item.tenant_id == t, Item.is_active.is_(True), Item.deleted_at.is_(None))
                .order_by(Item.code)
            )
        ]
        out["warehouses"] = [
            {"id": w.id, "code": w.code, "name": w.name, "kind": w.kind}
            for w in ctx.db.scalars(select(Warehouse).where(Warehouse.tenant_id == t, Warehouse.is_active.is_(True)))
        ]
    else:
        out["items"], out["warehouses"] = [], []
    out["lots"] = (
        [{**r, "usable": r["quality_status"] == "released" and not _expired(r)} for r in stock_svc.lot_balances(ctx)]
        if ctx.has("stock.read")
        else []
    )
    if ctx.has("production.read"):
        out["open_orders"] = [
            {
                "id": o.id,
                "number": o.number,
                "product_item_id": o.product_item_id,
                "product_name": o.product.name,
                "planned_quantity": o.planned_quantity,
                "status": o.status,
                "source_warehouse_id": o.source_warehouse_id,
                "output_warehouse_id": o.output_warehouse_id,
            }
            for o in ctx.db.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.tenant_id == t, ProductionOrder.status.in_(prod_svc.OPEN_STATUSES)
                )
            )
        ]
    else:
        out["open_orders"] = []
    if ctx.has("quality.read"):
        out["quality_plans"] = [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "stage": p.stage,
                "item_id": p.item_id,
                "checkpoints": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "value_type": c.value_type,
                        "unit": c.unit,
                        "min_value": c.min_value,
                        "max_value": c.max_value,
                        "expected_bool": c.expected_bool,
                        "is_critical": c.is_critical,
                    }
                    for c in p.checkpoints
                ],
            }
            for p in ctx.db.scalars(
                select(QualityPlan).where(
                    QualityPlan.tenant_id == t, QualityPlan.status == "validated", QualityPlan.is_active.is_(True)
                )
            )
        ]
        out["haccp_points"] = [
            {
                "id": h.id,
                "code": h.code,
                "name": h.name,
                "point_type": h.point_type,
                "parameter": h.parameter,
                "unit": h.unit,
                "critical_min": h.critical_min,
                "critical_max": h.critical_max,
                "corrective_action": h.corrective_action,
            }
            for h in ctx.db.scalars(
                select(HACCPPoint).where(HACCPPoint.tenant_id == t, HACCPPoint.status == "validated")
            )
        ]
    else:
        out["quality_plans"], out["haccp_points"] = [], []
    if ctx.has("hr.write") or ctx.has("production.execute"):
        # identity only: no salary data leaves the server for offline use
        out["employees"] = [
            {
                "id": e.id,
                "matricule": e.matricule,
                "first_name": e.first_name,
                "last_name": e.last_name,
                "team_id": e.team_id,
            }
            for e in ctx.db.scalars(
                select(Employee).where(
                    Employee.tenant_id == t, Employee.status == "active", Employee.deleted_at.is_(None)
                )
            )
        ]
    else:
        out["employees"] = []
    out["machines"] = (
        [
            {"id": m.id, "code": m.code, "name": m.name, "status": m.status}
            for m in ctx.db.scalars(select(Machine).where(Machine.tenant_id == t, Machine.deleted_at.is_(None)))
        ]
        if (ctx.has("maintenance.read") or ctx.has("energy.write"))
        else []
    )
    return to_jsonable(out)


def _expired(row: dict[str, Any]) -> bool:
    return row["expiry_date"] is not None and row["expiry_date"] < datetime.now(UTC).date()
