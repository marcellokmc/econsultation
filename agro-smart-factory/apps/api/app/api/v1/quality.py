"""Quality & HACCP, lot release decisions, complaints, audits, traceability."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select

from app.core.context import TenantContext, require
from app.models.quality import (
    CustomerComplaint,
    HACCPMonitoringRecord,
    HACCPPoint,
    LotReleaseDecision,
    NonConformity,
    QualityAudit,
    QualityCheck,
    QualityPlan,
)
from app.models.stock import StockLot
from app.schemas.common import Page
from app.schemas.quality import (
    ActionIn,
    ActionOut,
    ActionUpdateIn,
    AuditIn,
    AuditOut,
    CheckIn,
    CheckOut,
    ComplaintIn,
    ComplaintOut,
    ComplaintUpdateIn,
    HACCPPointIn,
    HACCPPointOut,
    LotDecisionIn,
    LotDecisionOut,
    MonitoringIn,
    MonitoringOut,
    NCCloseIn,
    NCIn,
    NCOut,
    NCUpdateIn,
    PlanIn,
    PlanOut,
)
from app.services import quality as svc
from app.services import traceability as trace
from app.services.common import get_owned, next_number, paginate

router = APIRouter(tags=["quality"])
QRead = Annotated[TenantContext, Depends(require("quality.read"))]
QWrite = Annotated[TenantContext, Depends(require("quality.write"))]
QManage = Annotated[TenantContext, Depends(require("quality.manage"))]
QRelease = Annotated[TenantContext, Depends(require("quality.release"))]
TRead = Annotated[TenantContext, Depends(require("traceability.read"))]


# ------------------------------------------------------------------ HACCP


@router.get("/quality/haccp-points", response_model=list[HACCPPointOut])
def list_points(ctx: QRead) -> list[HACCPPoint]:
    return list(
        ctx.db.scalars(select(HACCPPoint).where(HACCPPoint.tenant_id == ctx.tenant_id).order_by(HACCPPoint.code))
    )


@router.post("/quality/haccp-points", response_model=HACCPPointOut, status_code=201)
def create_point(data: HACCPPointIn, ctx: QManage) -> HACCPPoint:
    return svc.save_haccp_point(ctx, data)


@router.put("/quality/haccp-points/{point_id}", response_model=HACCPPointOut)
def update_point(point_id: uuid.UUID, data: HACCPPointIn, ctx: QManage) -> HACCPPoint:
    return svc.save_haccp_point(ctx, data, point_id)


@router.post("/quality/haccp-points/{point_id}/validate", response_model=HACCPPointOut)
def validate_point(point_id: uuid.UUID, ctx: QManage) -> HACCPPoint:
    return svc.validate_haccp_point(ctx, point_id)


@router.get("/quality/monitoring", response_model=Page[MonitoringOut])
def list_monitoring(
    ctx: QRead,
    haccp_point_id: uuid.UUID | None = None,
    out_of_limits: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(HACCPMonitoringRecord).where(HACCPMonitoringRecord.tenant_id == ctx.tenant_id)
    if haccp_point_id:
        stmt = stmt.where(HACCPMonitoringRecord.haccp_point_id == haccp_point_id)
    if out_of_limits is not None:
        stmt = stmt.where(HACCPMonitoringRecord.is_within_limits.is_(not out_of_limits))
    return paginate(ctx.db, stmt.order_by(HACCPMonitoringRecord.measured_at.desc()), page, page_size)


@router.post("/quality/monitoring", response_model=MonitoringOut, status_code=201)
def monitor(data: MonitoringIn, ctx: QWrite) -> HACCPMonitoringRecord:
    return svc.record_monitoring(ctx, data)


# ------------------------------------------------------------------ plans & checks


@router.get("/quality/plans", response_model=list[PlanOut])
def list_plans(ctx: QRead, stage: str | None = None) -> list[QualityPlan]:
    stmt = select(QualityPlan).where(QualityPlan.tenant_id == ctx.tenant_id)
    if stage:
        stmt = stmt.where(QualityPlan.stage == stage)
    return list(ctx.db.scalars(stmt.order_by(QualityPlan.code)))


@router.post("/quality/plans", response_model=PlanOut, status_code=201)
def create_plan(data: PlanIn, ctx: QManage) -> QualityPlan:
    return svc.save_plan(ctx, data)


@router.put("/quality/plans/{plan_id}", response_model=PlanOut)
def update_plan(plan_id: uuid.UUID, data: PlanIn, ctx: QManage) -> QualityPlan:
    return svc.save_plan(ctx, data, plan_id)


@router.post("/quality/plans/{plan_id}/validate", response_model=PlanOut)
def validate_plan(plan_id: uuid.UUID, ctx: QManage) -> QualityPlan:
    return svc.validate_plan(ctx, plan_id)


@router.get("/quality/checks", response_model=Page[CheckOut])
def list_checks(
    ctx: QRead,
    lot_id: uuid.UUID | None = None,
    result: str | None = None,
    stage: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(QualityCheck).where(QualityCheck.tenant_id == ctx.tenant_id)
    for col, val in ((QualityCheck.lot_id, lot_id), (QualityCheck.result, result), (QualityCheck.stage, stage)):
        if val:
            stmt = stmt.where(col == val)
    return paginate(ctx.db, stmt.order_by(QualityCheck.performed_at.desc()), page, page_size)


@router.post("/quality/checks", response_model=CheckOut, status_code=201)
def create_check(data: CheckIn, ctx: QWrite) -> QualityCheck:
    return svc.record_check(ctx, data)


# ------------------------------------------------------------------ NC / CAPA


@router.get("/quality/non-conformities", response_model=Page[NCOut])
def list_ncs(
    ctx: QRead,
    status: str | None = None,
    severity: str | None = None,
    lot_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(NonConformity).where(NonConformity.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(NonConformity.status.in_(status.split(",")))
    if severity:
        stmt = stmt.where(NonConformity.severity == severity)
    if lot_id:
        stmt = stmt.where(NonConformity.lot_id == lot_id)
    return paginate(ctx.db, stmt.order_by(NonConformity.detected_at.desc()), page, page_size)


@router.post("/quality/non-conformities", response_model=NCOut, status_code=201)
def create_nc(data: NCIn, ctx: QWrite) -> NonConformity:
    return svc.create_manual_nc(ctx, data)


@router.get("/quality/non-conformities/{nc_id}", response_model=NCOut)
def get_nc(nc_id: uuid.UUID, ctx: QRead) -> NonConformity:
    return get_owned(ctx, NonConformity, nc_id, "Non-conformité")


@router.patch("/quality/non-conformities/{nc_id}", response_model=NCOut)
def update_nc(nc_id: uuid.UUID, data: NCUpdateIn, ctx: QWrite) -> NonConformity:
    return svc.update_nc(ctx, nc_id, data)


@router.post("/quality/non-conformities/{nc_id}/close", response_model=NCOut)
def close_nc(nc_id: uuid.UUID, data: NCCloseIn, ctx: QManage) -> NonConformity:
    return svc.close_nc(ctx, nc_id, data.verification_notes)


@router.post("/quality/non-conformities/{nc_id}/actions", response_model=ActionOut, status_code=201)
def add_action(nc_id: uuid.UUID, data: ActionIn, ctx: QWrite) -> Any:
    return svc.add_action(ctx, nc_id, data)


@router.patch("/quality/actions/{action_id}", response_model=ActionOut)
def update_action(action_id: uuid.UUID, data: ActionUpdateIn, ctx: QWrite) -> Any:
    return svc.update_action(ctx, action_id, data.status, data.effectiveness_notes)


# ------------------------------------------------------------------ lot release (human decision)


@router.get("/quality/lots/{lot_id}/release-readiness")
def readiness(lot_id: uuid.UUID, ctx: QRead) -> dict[str, Any]:
    return svc.release_readiness(ctx, get_owned(ctx, StockLot, lot_id, "Lot"))


@router.post("/quality/lots/{lot_id}/decision", response_model=LotDecisionOut, status_code=201)
def decide(lot_id: uuid.UUID, data: LotDecisionIn, ctx: QRelease) -> LotReleaseDecision:
    return svc.decide_lot(ctx, lot_id, data.decision, data.reason)


@router.get("/quality/lots/{lot_id}/decisions", response_model=list[LotDecisionOut])
def decisions(lot_id: uuid.UUID, ctx: QRead) -> list[LotReleaseDecision]:
    get_owned(ctx, StockLot, lot_id, "Lot")
    return list(
        ctx.db.scalars(
            select(LotReleaseDecision)
            .where(LotReleaseDecision.lot_id == lot_id)
            .order_by(LotReleaseDecision.decided_at)
        )
    )


# ------------------------------------------------------------------ complaints & audits


@router.get("/quality/complaints", response_model=list[ComplaintOut])
def list_complaints(ctx: QRead) -> list[CustomerComplaint]:
    return list(
        ctx.db.scalars(
            select(CustomerComplaint)
            .where(CustomerComplaint.tenant_id == ctx.tenant_id)
            .order_by(CustomerComplaint.received_at.desc())
            .limit(500)
        )
    )


@router.post("/quality/complaints", response_model=ComplaintOut, status_code=201)
def create_complaint(data: ComplaintIn, ctx: QWrite) -> CustomerComplaint:
    from app.models.catalog import Customer, Item

    for model, key, label in (
        (Customer, "customer_id", "Client"),
        (Item, "item_id", "Article"),
        (StockLot, "lot_id", "Lot"),
    ):
        if getattr(data, key):
            get_owned(ctx, model, getattr(data, key), label)
    values = data.model_dump(exclude_none=True)
    c = CustomerComplaint(tenant_id=ctx.tenant_id, number=next_number(ctx, "complaint"), **values)
    ctx.db.add(c)
    ctx.db.flush()
    if data.severity in ("major", "critical"):
        nc = svc.create_nc(
            ctx,
            source="complaint",
            severity=data.severity,
            title=f"Réclamation client {c.number}",
            description=data.description,
            lot_id=data.lot_id,
            item_id=data.item_id,
        )
        c.non_conformity_id = nc.id
    return c


@router.patch("/quality/complaints/{complaint_id}", response_model=ComplaintOut)
def update_complaint(complaint_id: uuid.UUID, data: ComplaintUpdateIn, ctx: QWrite) -> CustomerComplaint:
    c = get_owned(ctx, CustomerComplaint, complaint_id, "Réclamation")
    c.status = data.status
    if data.response is not None:
        c.response = data.response
    return c


@router.get("/quality/audits", response_model=list[AuditOut])
def list_audits(ctx: QRead) -> list[QualityAudit]:
    return list(
        ctx.db.scalars(
            select(QualityAudit)
            .where(QualityAudit.tenant_id == ctx.tenant_id)
            .order_by(QualityAudit.planned_date.desc())
        )
    )


@router.post("/quality/audits", response_model=AuditOut, status_code=201)
def create_audit(data: AuditIn, ctx: QManage) -> QualityAudit:
    a = QualityAudit(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(a)
    ctx.db.flush()
    return a


@router.put("/quality/audits/{audit_id}", response_model=AuditOut)
def update_audit(audit_id: uuid.UUID, data: AuditIn, ctx: QManage) -> QualityAudit:
    a = get_owned(ctx, QualityAudit, audit_id, "Audit")
    for k, v in data.model_dump().items():
        setattr(a, k, v)
    return a


# ------------------------------------------------------------------ traceability


@router.get("/traceability/search")
def search(ctx: TRead, q: str = Query(min_length=1, max_length=60)) -> list[dict[str, Any]]:
    return trace.search_lots(ctx, q)


@router.get("/traceability/lots/{lot_id}/backward")
def backward(lot_id: uuid.UUID, ctx: TRead) -> dict[str, Any]:
    return trace.backward(ctx, lot_id)


@router.get("/traceability/lots/{lot_id}/forward")
def forward(lot_id: uuid.UUID, ctx: TRead) -> dict[str, Any]:
    return trace.forward(ctx, lot_id)


@router.get("/traceability/lots/{lot_id}/timeline")
def timeline(lot_id: uuid.UUID, ctx: TRead) -> list[dict[str, Any]]:
    return trace.timeline(ctx, lot_id)


@router.get("/traceability/lots/{lot_id}/recall-simulation")
def recall(lot_id: uuid.UUID, ctx: TRead) -> dict[str, Any]:
    return trace.recall_simulation(ctx, lot_id)


@router.get("/traceability/lots/{lot_id}/qrcode.svg")
def qrcode(lot_id: uuid.UUID, ctx: TRead) -> Response:
    return Response(trace.qr_code_svg(ctx, lot_id), media_type="image/svg+xml")


@router.get("/traceability/lots/{lot_id}/barcode.svg")
def barcode(lot_id: uuid.UUID, ctx: TRead) -> Response:
    return Response(trace.barcode_svg(ctx, lot_id), media_type="image/svg+xml")
