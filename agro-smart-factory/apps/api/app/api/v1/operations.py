"""Maintenance, human resources, energy & environment."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.core.context import TenantContext, require
from app.models.identity import Site
from app.models.operations import (
    Attendance,
    Employee,
    EnergyReading,
    Machine,
    MaintenanceOrder,
    MaintenancePlan,
    Position,
    Qualification,
    Team,
    Training,
    TrainingParticipation,
    WasteRecord,
)
from app.schemas.common import Page
from app.schemas.operations import (
    AttendanceIn,
    AttendanceOut,
    EmployeeIn,
    EmployeeOut,
    EnergyReadingIn,
    EnergyReadingOut,
    MachineIn,
    MachineOut,
    MaintenanceCompleteIn,
    MaintenanceOrderIn,
    MaintenanceOrderOut,
    MaintenancePlanIn,
    MaintenancePlanOut,
    ParticipantIn,
    ParticipantOut,
    PartUsageIn,
    PositionIn,
    PositionOut,
    QualificationIn,
    QualificationOut,
    TeamIn,
    TeamOut,
    TrainingIn,
    TrainingOut,
    WasteIn,
    WasteOut,
)
from app.services import operations as svc
from app.services.common import get_owned, paginate

router = APIRouter(tags=["operations"])
MRead = Annotated[TenantContext, Depends(require("maintenance.read"))]
MWrite = Annotated[TenantContext, Depends(require("maintenance.write"))]
HRead = Annotated[TenantContext, Depends(require("hr.read"))]
HWrite = Annotated[TenantContext, Depends(require("hr.write"))]
ERead = Annotated[TenantContext, Depends(require("energy.read"))]
EWrite = Annotated[TenantContext, Depends(require("energy.write"))]


def _add(ctx: TenantContext, obj: Any) -> Any:
    ctx.db.add(obj)
    ctx.db.flush()
    return obj


# ================================================================== maintenance


@router.get("/maintenance/machines", response_model=list[MachineOut])
def list_machines(ctx: MRead, status: str | None = None) -> list[Machine]:
    stmt = select(Machine).where(Machine.tenant_id == ctx.tenant_id, Machine.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Machine.status == status)
    return list(ctx.db.scalars(stmt.order_by(Machine.code)))


@router.post("/maintenance/machines", response_model=MachineOut, status_code=201)
def create_machine(data: MachineIn, ctx: MWrite) -> Machine:
    svc.check_machine_refs(ctx, data)
    return _add(ctx, Machine(tenant_id=ctx.tenant_id, **data.model_dump()))


@router.get("/maintenance/machines/{machine_id}", response_model=MachineOut)
def get_machine(machine_id: uuid.UUID, ctx: MRead) -> Machine:
    return get_owned(ctx, Machine, machine_id, "Machine")


@router.put("/maintenance/machines/{machine_id}", response_model=MachineOut)
def update_machine(machine_id: uuid.UUID, data: MachineIn, ctx: MWrite) -> Machine:
    m = get_owned(ctx, Machine, machine_id, "Machine")
    svc.check_machine_refs(ctx, data)
    for k, v in data.model_dump().items():
        setattr(m, k, v)
    return m


@router.get("/maintenance/plans", response_model=list[MaintenancePlanOut])
def list_plans(ctx: MRead, machine_id: uuid.UUID | None = None) -> list[MaintenancePlan]:
    stmt = select(MaintenancePlan).where(MaintenancePlan.tenant_id == ctx.tenant_id)
    if machine_id:
        stmt = stmt.where(MaintenancePlan.machine_id == machine_id)
    return list(ctx.db.scalars(stmt.order_by(MaintenancePlan.next_due_at)))


@router.post("/maintenance/plans", response_model=MaintenancePlanOut, status_code=201)
def create_plan(data: MaintenancePlanIn, ctx: MWrite) -> MaintenancePlan:
    get_owned(ctx, Machine, data.machine_id, "Machine")
    return _add(ctx, MaintenancePlan(tenant_id=ctx.tenant_id, **data.model_dump()))


@router.put("/maintenance/plans/{plan_id}", response_model=MaintenancePlanOut)
def update_plan(plan_id: uuid.UUID, data: MaintenancePlanIn, ctx: MWrite) -> MaintenancePlan:
    p = get_owned(ctx, MaintenancePlan, plan_id, "Plan de maintenance")
    get_owned(ctx, Machine, data.machine_id, "Machine")
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    return p


@router.post("/maintenance/plans/generate", response_model=list[MaintenanceOrderOut])
def generate(ctx: MWrite, horizon_days: int = Query(0, ge=0, le=60)) -> list[MaintenanceOrder]:
    return svc.generate_preventive(ctx, horizon_days)


@router.get("/maintenance/orders", response_model=Page[MaintenanceOrderOut])
def list_mo(
    ctx: MRead,
    status: str | None = None,
    machine_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(MaintenanceOrder).where(MaintenanceOrder.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(MaintenanceOrder.status.in_(status.split(",")))
    if machine_id:
        stmt = stmt.where(MaintenanceOrder.machine_id == machine_id)
    return paginate(ctx.db, stmt.order_by(MaintenanceOrder.requested_at.desc()), page, page_size)


@router.post("/maintenance/orders", response_model=MaintenanceOrderOut, status_code=201)
def create_mo(data: MaintenanceOrderIn, ctx: MWrite) -> MaintenanceOrder:
    return svc.create_maintenance_order(ctx, data)


@router.get("/maintenance/orders/{order_id}", response_model=MaintenanceOrderOut)
def get_mo(order_id: uuid.UUID, ctx: MRead) -> MaintenanceOrder:
    return get_owned(ctx, MaintenanceOrder, order_id, "Intervention")


@router.post("/maintenance/orders/{order_id}/start", response_model=MaintenanceOrderOut)
def start_mo(order_id: uuid.UUID, ctx: MWrite) -> MaintenanceOrder:
    return svc.start_maintenance(ctx, order_id)


@router.post("/maintenance/orders/{order_id}/complete", response_model=MaintenanceOrderOut)
def complete_mo(order_id: uuid.UUID, data: MaintenanceCompleteIn, ctx: MWrite) -> MaintenanceOrder:
    return svc.complete_maintenance(ctx, order_id, data)


@router.post("/maintenance/orders/{order_id}/parts", response_model=MaintenanceOrderOut)
def parts(order_id: uuid.UUID, data: PartUsageIn, ctx: MWrite) -> MaintenanceOrder:
    return svc.use_part(ctx, order_id, data)


@router.post("/maintenance/orders/{order_id}/cancel", response_model=MaintenanceOrderOut)
def cancel_mo(order_id: uuid.UUID, ctx: MWrite) -> MaintenanceOrder:
    o = svc._open_mo(ctx, order_id)
    o.status = "cancelled"
    if o.machine.status in ("down", "maintenance"):
        o.machine.status = "operational"
    return o


@router.get("/maintenance/kpis")
def kpis(ctx: MRead, days: int = Query(90, ge=7, le=730)) -> list[dict[str, Any]]:
    return svc.maintenance_kpis(ctx, days)


# ================================================================== HR


@router.get("/hr/positions", response_model=list[PositionOut])
def list_positions(ctx: HRead) -> list[Position]:
    return list(ctx.db.scalars(select(Position).where(Position.tenant_id == ctx.tenant_id).order_by(Position.title)))


@router.post("/hr/positions", response_model=PositionOut, status_code=201)
def create_position(data: PositionIn, ctx: HWrite) -> Position:
    return _add(ctx, Position(tenant_id=ctx.tenant_id, **data.model_dump()))


@router.get("/hr/teams", response_model=list[TeamOut])
def list_teams(ctx: HRead) -> list[Team]:
    return list(ctx.db.scalars(select(Team).where(Team.tenant_id == ctx.tenant_id).order_by(Team.name)))


@router.post("/hr/teams", response_model=TeamOut, status_code=201)
def create_team(data: TeamIn, ctx: HWrite) -> Team:
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")
    return _add(ctx, Team(tenant_id=ctx.tenant_id, **data.model_dump()))


@router.get("/hr/employees", response_model=Page[EmployeeOut])
def list_employees(
    ctx: Annotated[TenantContext, Depends(require())],
    q: str | None = None,
    team_id: uuid.UUID | None = None,
    status: str | None = "active",
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=200),
) -> dict[str, Any]:
    # Employee directory is visible to HR and production (operator assignment).
    if not (ctx.has("hr.read") or ctx.has("production.write")):
        ctx.require("hr.read")
    stmt = select(Employee).where(Employee.tenant_id == ctx.tenant_id, Employee.deleted_at.is_(None))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Employee.last_name).like(like),
                func.lower(Employee.first_name).like(like),
                func.lower(Employee.matricule).like(like),
            )
        )
    if team_id:
        stmt = stmt.where(Employee.team_id == team_id)
    if status:
        stmt = stmt.where(Employee.status == status)
    page_data = paginate(ctx.db, stmt.order_by(Employee.last_name, Employee.first_name), page, page_size)
    if not ctx.has("hr.read"):  # hide salary data
        page_data["items"] = [
            EmployeeOut.model_validate(e).model_copy(update={"hourly_cost": 0}) for e in page_data["items"]
        ]
    return page_data


@router.post("/hr/employees", response_model=EmployeeOut, status_code=201)
def create_employee(data: EmployeeIn, ctx: HWrite) -> Employee:
    svc.check_employee_refs(ctx, data)
    return _add(ctx, Employee(tenant_id=ctx.tenant_id, **data.model_dump()))


@router.get("/hr/employees/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: uuid.UUID, ctx: HRead) -> Employee:
    return get_owned(ctx, Employee, employee_id, "Employé")


@router.put("/hr/employees/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: uuid.UUID, data: EmployeeIn, ctx: HWrite) -> Employee:
    e = get_owned(ctx, Employee, employee_id, "Employé")
    svc.check_employee_refs(ctx, data)
    for k, v in data.model_dump().items():
        setattr(e, k, v)
    return e


@router.get("/hr/attendances", response_model=list[AttendanceOut])
def list_attendances(
    ctx: HRead, work_date: date | None = None, employee_id: uuid.UUID | None = None
) -> list[Attendance]:
    stmt = select(Attendance).where(Attendance.tenant_id == ctx.tenant_id)
    if work_date:
        stmt = stmt.where(Attendance.work_date == work_date)
    if employee_id:
        stmt = stmt.where(Attendance.employee_id == employee_id)
    return list(ctx.db.scalars(stmt.order_by(Attendance.work_date.desc()).limit(1000)))


@router.post("/hr/attendances", response_model=AttendanceOut)
def record_attendance(data: AttendanceIn, ctx: HWrite) -> Attendance:
    return svc.upsert_attendance(ctx, data)


@router.get("/hr/trainings", response_model=list[TrainingOut])
def list_trainings(ctx: HRead) -> list[Training]:
    return list(
        ctx.db.scalars(
            select(Training).where(Training.tenant_id == ctx.tenant_id).order_by(Training.session_date.desc())
        )
    )


@router.post("/hr/trainings", response_model=TrainingOut, status_code=201)
def create_training(data: TrainingIn, ctx: HWrite) -> Training:
    return _add(ctx, Training(tenant_id=ctx.tenant_id, **data.model_dump()))


@router.get("/hr/trainings/{training_id}/participants", response_model=list[ParticipantOut])
def list_participants(training_id: uuid.UUID, ctx: HRead) -> list[TrainingParticipation]:
    get_owned(ctx, Training, training_id, "Formation")
    return list(ctx.db.scalars(select(TrainingParticipation).where(TrainingParticipation.training_id == training_id)))


@router.post("/hr/trainings/{training_id}/participants", response_model=ParticipantOut, status_code=201)
def add_participant(training_id: uuid.UUID, data: ParticipantIn, ctx: HWrite) -> TrainingParticipation:
    t = get_owned(ctx, Training, training_id, "Formation")
    get_owned(ctx, Employee, data.employee_id, "Employé")
    valid_until = data.valid_until
    if valid_until is None and t.validity_months and data.result != "failed":
        valid_until = t.session_date + timedelta(days=30 * t.validity_months)
    return _add(
        ctx,
        TrainingParticipation(
            tenant_id=ctx.tenant_id,
            training_id=t.id,
            employee_id=data.employee_id,
            result=data.result,
            valid_until=valid_until,
        ),
    )


@router.get("/hr/qualifications", response_model=list[QualificationOut])
def list_qualifications(
    ctx: HRead, employee_id: uuid.UUID | None = None, expiring_days: int | None = None
) -> list[Qualification]:
    stmt = select(Qualification).where(Qualification.tenant_id == ctx.tenant_id)
    if employee_id:
        stmt = stmt.where(Qualification.employee_id == employee_id)
    if expiring_days is not None:
        stmt = stmt.where(Qualification.expires_at <= datetime.now(UTC).date() + timedelta(days=expiring_days))
    return list(ctx.db.scalars(stmt.order_by(Qualification.expires_at)))


@router.post("/hr/qualifications", response_model=QualificationOut, status_code=201)
def create_qualification(data: QualificationIn, ctx: HWrite) -> Qualification:
    get_owned(ctx, Employee, data.employee_id, "Employé")
    return _add(ctx, Qualification(tenant_id=ctx.tenant_id, **data.model_dump()))


# ================================================================== energy


@router.get("/energy/readings", response_model=Page[EnergyReadingOut])
def list_readings(
    ctx: ERead,
    resource_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(EnergyReading).where(EnergyReading.tenant_id == ctx.tenant_id)
    if resource_type:
        stmt = stmt.where(EnergyReading.resource_type == resource_type)
    if date_from:
        stmt = stmt.where(EnergyReading.period_start >= date_from)
    if date_to:
        stmt = stmt.where(EnergyReading.period_start <= date_to)
    return paginate(ctx.db, stmt.order_by(EnergyReading.period_start.desc()), page, page_size)


@router.post("/energy/readings", response_model=EnergyReadingOut, status_code=201)
def create_reading(data: EnergyReadingIn, ctx: EWrite) -> EnergyReading:
    svc.check_energy_refs(ctx, data)
    return _add(ctx, EnergyReading(tenant_id=ctx.tenant_id, recorded_by=ctx.user_id, **data.model_dump()))


@router.get("/energy/waste", response_model=list[WasteOut])
def list_waste(ctx: ERead) -> list[WasteRecord]:
    return list(
        ctx.db.scalars(
            select(WasteRecord)
            .where(WasteRecord.tenant_id == ctx.tenant_id)
            .order_by(WasteRecord.recorded_on.desc())
            .limit(500)
        )
    )


@router.post("/energy/waste", response_model=WasteOut, status_code=201)
def create_waste(data: WasteIn, ctx: EWrite) -> WasteRecord:
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")
    return _add(ctx, WasteRecord(tenant_id=ctx.tenant_id, recorded_by=ctx.user_id, **data.model_dump()))


@router.get("/energy/indicators")
def indicators(ctx: ERead, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    today = datetime.now(UTC).date()
    return svc.energy_indicators(ctx, date_from or today - timedelta(days=30), date_to or today)
