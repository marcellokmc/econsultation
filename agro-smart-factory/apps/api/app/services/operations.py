"""Maintenance (CMMS), HR, energy & environment business logic."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from app.core.context import TenantContext
from app.core.errors import Conflict, ValidationFailed
from app.models.catalog import Item, Warehouse
from app.models.identity import Site
from app.models.operations import (
    Attendance,
    Employee,
    EnergyReading,
    Machine,
    MaintenanceOrder,
    MaintenancePartUsage,
    MaintenancePlan,
    Position,
    Team,
    WasteRecord,
)
from app.models.production import ProductionLine, ProductionRecord
from app.models.stock import StockLot
from app.services import stock as stock_svc
from app.services.common import audit_ctx, check_member, get_owned, next_number
from app.services.units import q4

ZERO = Decimal("0")


# ================================================================== maintenance


def check_machine_refs(ctx: TenantContext, data: Any) -> None:
    if data.line_id:
        get_owned(ctx, ProductionLine, data.line_id, "Ligne")
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")


def create_maintenance_order(ctx: TenantContext, data: Any, plan: MaintenancePlan | None = None) -> MaintenanceOrder:
    machine = get_owned(ctx, Machine, data.machine_id, "Machine")
    check_member(ctx, data.assigned_to)
    values = data.model_dump(exclude={"machine_down"})
    order = MaintenanceOrder(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "maintenance_order"),
        requested_by=ctx.user_id,
        plan_id=plan.id if plan else None,
        **values,
    )
    if data.machine_down:
        machine.status = "down"
    ctx.db.add(order)
    ctx.db.flush()
    return order


def _open_mo(ctx: TenantContext, order_id: uuid.UUID) -> MaintenanceOrder:
    order = get_owned(ctx, MaintenanceOrder, order_id, "Intervention")
    if order.status in ("done", "cancelled"):
        raise Conflict("Intervention clôturée")
    return order


def start_maintenance(ctx: TenantContext, order_id: uuid.UUID) -> MaintenanceOrder:
    order = _open_mo(ctx, order_id)
    order.status = "in_progress"
    order.started_at = order.started_at or datetime.now(UTC)
    order.assigned_to = order.assigned_to or ctx.user_id
    order.machine.status = "maintenance"
    return order


def complete_maintenance(ctx: TenantContext, order_id: uuid.UUID, data: Any) -> MaintenanceOrder:
    order = _open_mo(ctx, order_id)
    order.status = "done"
    order.started_at = order.started_at or datetime.now(UTC)
    order.completed_at = datetime.now(UTC)
    for k, v in data.model_dump().items():
        setattr(order, k, v)
    order.machine.status = "operational"
    if order.plan_id:
        plan = ctx.db.get(MaintenancePlan, order.plan_id)
        if plan is not None:
            today = datetime.now(UTC).date()
            plan.last_done_at = today
            plan.next_due_at = today + timedelta(days=plan.frequency_days)
    audit_ctx(ctx, "maintenance.completed", "maintenance_order", order.id, number=order.number)
    return order


def use_part(ctx: TenantContext, order_id: uuid.UUID, data: Any) -> MaintenanceOrder:
    order = _open_mo(ctx, order_id)
    item = get_owned(ctx, Item, data.item_id, "Pièce")
    get_owned(ctx, Warehouse, data.warehouse_id, "Entrepôt")
    movements = stock_svc.issue(
        ctx,
        item_id=item.id,
        warehouse_id=data.warehouse_id,
        quantity=data.quantity,
        lot_id=data.lot_id,
        reason=f"Intervention {order.number}",
        movement_type="maintenance_consumption",
        reference_type="maintenance_order",
        reference_id=order.id,
    )
    for mv in movements:
        lot = ctx.db.get(StockLot, mv.lot_id)
        assert lot is not None
        ctx.db.add(
            MaintenancePartUsage(
                tenant_id=ctx.tenant_id,
                maintenance_order_id=order.id,
                item_id=item.id,
                lot_id=lot.id,
                quantity=-mv.quantity,
                unit_cost=lot.unit_cost,
                movement_id=mv.id,
            )
        )
        order.parts_cost = (order.parts_cost + (-mv.quantity) * lot.unit_cost).quantize(Decimal("0.01"))
    ctx.db.flush()
    return order


def generate_preventive(ctx: TenantContext, horizon_days: int = 0) -> list[MaintenanceOrder]:
    """Create a preventive order for each active plan due within `horizon_days` without an open order."""
    limit = datetime.now(UTC).date() + timedelta(days=horizon_days)
    created = []
    for plan in ctx.db.scalars(
        select(MaintenancePlan).where(
            MaintenancePlan.tenant_id == ctx.tenant_id,
            MaintenancePlan.is_active.is_(True),
            MaintenancePlan.next_due_at <= limit,
        )
    ):
        open_count = ctx.db.scalar(
            select(func.count())
            .select_from(MaintenanceOrder)
            .where(
                MaintenanceOrder.plan_id == plan.id,
                MaintenanceOrder.status.in_(("requested", "planned", "in_progress")),
            )
        )
        if open_count:
            continue
        order = MaintenanceOrder(
            tenant_id=ctx.tenant_id,
            number=next_number(ctx, "maintenance_order"),
            machine_id=plan.machine_id,
            plan_id=plan.id,
            order_type="preventive",
            priority="normal",
            status="planned",
            title=plan.title,
            description=plan.instructions,
            planned_for=plan.next_due_at,
            requested_by=ctx.user_id,
        )
        ctx.db.add(order)
        created.append(order)
    ctx.db.flush()
    return created


def maintenance_kpis(ctx: TenantContext, days: int) -> list[dict[str, Any]]:
    """MTBF / MTTR / availability per machine over the period (corrective orders = failures)."""
    since = datetime.now(UTC) - timedelta(days=days)
    period_h = days * 24
    orders = list(
        ctx.db.scalars(
            select(MaintenanceOrder).where(
                MaintenanceOrder.tenant_id == ctx.tenant_id,
                MaintenanceOrder.requested_at >= since,
                MaintenanceOrder.status != "cancelled",
            )
        )
    )
    by_machine: dict[uuid.UUID, list[MaintenanceOrder]] = defaultdict(list)
    for o in orders:
        by_machine[o.machine_id].append(o)
    out = []
    for m in ctx.db.scalars(
        select(Machine).where(Machine.tenant_id == ctx.tenant_id, Machine.deleted_at.is_(None)).order_by(Machine.code)
    ):
        mos = by_machine.get(m.id, [])
        failures = [o for o in mos if o.order_type == "corrective"]
        downtime = sum(o.downtime_minutes for o in mos)
        repair_h = sum(o.downtime_minutes for o in failures) / 60
        uptime_h = max(period_h - downtime / 60, 0)
        cost = sum((o.labor_cost + o.parts_cost + o.external_cost for o in mos), ZERO)
        out.append(
            {
                "machine_id": m.id,
                "code": m.code,
                "name": m.name,
                "status": m.status,
                "failures": len(failures),
                "interventions": len(mos),
                "downtime_minutes": downtime,
                "mtbf_hours": round(uptime_h / len(failures), 1) if failures else None,
                "mttr_hours": round(repair_h / len(failures), 2) if failures else None,
                "availability_pct": round(uptime_h / period_h * 100, 2) if period_h else None,
                "total_cost": cost.quantize(Decimal("0.01")),
            }
        )
    return sorted(out, key=lambda r: (-r["downtime_minutes"], r["code"]))


# ================================================================== HR


def check_employee_refs(ctx: TenantContext, data: Any) -> None:
    if data.position_id:
        get_owned(ctx, Position, data.position_id, "Poste")
    if data.team_id:
        get_owned(ctx, Team, data.team_id, "Équipe")


def upsert_attendance(ctx: TenantContext, data: Any) -> Attendance:
    emp = get_owned(ctx, Employee, data.employee_id, "Employé")
    hours = data.hours_worked
    if data.check_in and data.check_out and not hours:
        h_in, m_in = map(int, data.check_in.split(":"))
        h_out, m_out = map(int, data.check_out.split(":"))
        minutes = (h_out * 60 + m_out) - (h_in * 60 + m_in)
        if minutes < 0:
            minutes += 24 * 60  # night shift
        hours = q4(Decimal(minutes) / 60)
    att = ctx.db.scalars(
        select(Attendance).where(Attendance.employee_id == emp.id, Attendance.work_date == data.work_date)
    ).first()
    if att is None:
        att = Attendance(tenant_id=ctx.tenant_id, employee_id=emp.id, work_date=data.work_date, status=data.status)
        ctx.db.add(att)
    att.status, att.check_in, att.check_out, att.notes = data.status, data.check_in, data.check_out, data.notes
    att.hours_worked = q4(hours) if data.status in ("present", "late") else q4(ZERO)
    att.recorded_by = ctx.user_id
    ctx.db.flush()
    return att


# ================================================================== energy


def check_energy_refs(ctx: TenantContext, data: Any) -> None:
    if data.period_end < data.period_start:
        raise ValidationFailed("La fin de période précède le début")
    if getattr(data, "machine_id", None):
        get_owned(ctx, Machine, data.machine_id, "Machine")
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")


def energy_indicators(ctx: TenantContext, date_from: date, date_to: date) -> dict[str, Any]:
    readings = list(
        ctx.db.scalars(
            select(EnergyReading).where(
                EnergyReading.tenant_id == ctx.tenant_id,
                EnergyReading.period_start >= date_from,
                EnergyReading.period_start <= date_to,
            )
        )
    )
    by_res: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(lambda: {"quantity": ZERO, "cost": ZERO})
    by_machine: dict[tuple[uuid.UUID, str, str], Decimal] = defaultdict(lambda: ZERO)
    for r in readings:
        by_res[(r.resource_type, r.unit)]["quantity"] += r.quantity
        by_res[(r.resource_type, r.unit)]["cost"] += r.cost
        if r.machine_id:
            by_machine[(r.machine_id, r.resource_type, r.unit)] += r.quantity
    produced_rows = ctx.db.execute(
        select(Item.base_unit_id, func.sum(ProductionRecord.quantity))
        .join(StockLot, StockLot.id == ProductionRecord.lot_id)
        .join(Item, Item.id == StockLot.item_id)
        .where(
            ProductionRecord.tenant_id == ctx.tenant_id,
            ProductionRecord.recorded_at >= datetime.combine(date_from, datetime.min.time(), UTC),
            ProductionRecord.recorded_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), UTC),
        )
        .group_by(Item.base_unit_id)
    ).all()
    from app.models.catalog import Unit

    units = {u.id: u.code for u in ctx.db.scalars(select(Unit).where(Unit.tenant_id == ctx.tenant_id))}
    produced: list[tuple[str, Decimal]] = [(units.get(uid, "?"), q4(Decimal(qty))) for uid, qty in produced_rows]
    intensity = []
    for (res, unit), v in by_res.items():
        for p_unit, p_qty in produced:
            if p_qty > 0:
                intensity.append(
                    {
                        "resource_type": res,
                        "unit": unit,
                        "product_unit": p_unit,
                        "per_unit_produced": q4(v["quantity"] / p_qty),
                    }
                )
    machines = {m.id: m.name for m in ctx.db.scalars(select(Machine).where(Machine.tenant_id == ctx.tenant_id))}
    waste = list(
        ctx.db.scalars(
            select(WasteRecord).where(
                WasteRecord.tenant_id == ctx.tenant_id,
                WasteRecord.recorded_on >= date_from,
                WasteRecord.recorded_on <= date_to,
            )
        )
    )
    w_total = sum((w.quantity_kg for w in waste), ZERO)
    w_by_type: dict[str, Decimal] = defaultdict(lambda: ZERO)
    recovered = ZERO
    for w in waste:
        w_by_type[w.waste_type] += w.quantity_kg
        if w.destination in ("recycling", "composting", "animal_feed"):
            recovered += w.quantity_kg
    return {
        "period": {"from": date_from, "to": date_to},
        "by_resource": [
            {
                "resource_type": k[0],
                "unit": k[1],
                "quantity": q4(v["quantity"]),
                "cost": v["cost"].quantize(Decimal("0.01")),
            }
            for k, v in sorted(by_res.items())
        ],
        "produced": [{"unit": u, "quantity": q} for u, q in produced],
        "intensity": intensity,
        "by_machine": [
            {
                "machine_id": k[0],
                "name": machines.get(k[0], "?"),
                "resource_type": k[1],
                "unit": k[2],
                "quantity": q4(v),
            }
            for k, v in sorted(by_machine.items(), key=lambda x: -x[1])
        ],
        "waste": {
            "total_kg": q4(w_total),
            "by_type": [{"waste_type": k, "quantity_kg": q4(v)} for k, v in w_by_type.items()],
            "recovery_rate_pct": float(q4(recovered / w_total * 100)) if w_total else None,
        },
        "currency": ctx.company.currency,
    }
