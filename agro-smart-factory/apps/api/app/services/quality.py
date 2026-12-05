"""Quality & HACCP. Limits are configured and validated by humans; lot release is ALWAYS a human decision."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from app.core.context import TenantContext
from app.core.errors import Conflict, ValidationFailed
from app.models.catalog import Item, Supplier
from app.models.production import ProductionLine, ProductionOrder
from app.models.quality import (
    CorrectiveAction,
    HACCPMonitoringRecord,
    HACCPPoint,
    LotReleaseDecision,
    NonConformity,
    QualityCheck,
    QualityCheckpoint,
    QualityCheckResult,
    QualityPlan,
)
from app.models.stock import StockLot
from app.services.common import audit_ctx, check_member, get_owned, next_number
from app.services.integrations import emit
from app.services.stock import trace_event

OPEN_NC = ("open", "investigating", "action_pending")


def within(value: Decimal, lo: Decimal | None, hi: Decimal | None) -> bool:
    return (lo is None or value >= lo) and (hi is None or value <= hi)


# ------------------------------------------------------------------ HACCP points


def save_haccp_point(ctx: TenantContext, data: Any, point_id: uuid.UUID | None = None) -> HACCPPoint:
    values = data.model_dump()
    if values.get("item_id"):
        get_owned(ctx, Item, values["item_id"], "Article")
    if values.get("line_id"):
        get_owned(ctx, ProductionLine, values["line_id"], "Ligne")
    if (
        values.get("critical_min") is not None
        and values.get("critical_max") is not None
        and values["critical_min"] > values["critical_max"]
    ):
        raise ValidationFailed("La limite critique minimale dépasse la maximale")
    if point_id is None:
        point = HACCPPoint(tenant_id=ctx.tenant_id, status="draft", **values)
        ctx.db.add(point)
    else:
        point = get_owned(ctx, HACCPPoint, point_id, "Point HACCP")
        for k, v in values.items():
            setattr(point, k, v)
        if point.status == "validated":  # any change requires a new validation
            point.status, point.validated_by, point.validated_at = "draft", None, None
            audit_ctx(ctx, "haccp.invalidated_by_edit", "haccp_point", point.id)
    ctx.db.flush()
    return point


def validate_haccp_point(ctx: TenantContext, point_id: uuid.UUID) -> HACCPPoint:
    point = get_owned(ctx, HACCPPoint, point_id, "Point HACCP")
    if point.critical_min is None and point.critical_max is None:
        raise ValidationFailed("Définissez au moins une limite critique avant validation")
    point.status, point.validated_by, point.validated_at = "validated", ctx.user_id, datetime.now(UTC)
    audit_ctx(
        ctx,
        "haccp.validated",
        "haccp_point",
        point.id,
        code=point.code,
        critical_min=point.critical_min,
        critical_max=point.critical_max,
    )
    return point


def record_monitoring(ctx: TenantContext, data: Any) -> HACCPMonitoringRecord:
    point = get_owned(ctx, HACCPPoint, data.haccp_point_id, "Point HACCP")
    if point.status != "validated":
        raise Conflict("Point HACCP non validé : limites critiques à faire valider par le responsable qualité")
    lot = get_owned(ctx, StockLot, data.lot_id, "Lot") if data.lot_id else None
    order = get_owned(ctx, ProductionOrder, data.production_order_id, "OF") if data.production_order_id else None
    ok = within(data.value, point.critical_min, point.critical_max)
    rec = HACCPMonitoringRecord(
        tenant_id=ctx.tenant_id,
        haccp_point_id=point.id,
        value=data.value,
        is_within_limits=ok,
        measured_by=ctx.user_id,
        notes=data.notes,
        lot_id=lot.id if lot else None,
        production_order_id=order.id if order else None,
        measured_at=data.measured_at or datetime.now(UTC),
    )
    ctx.db.add(rec)
    ctx.db.flush()
    if not ok:
        nc = create_nc(
            ctx,
            source="haccp",
            severity="critical" if point.point_type == "CCP" else "major",
            title=f"Dépassement {point.point_type} {point.code} : {point.parameter} = {data.value}"
            f" {point.unit or ''}".strip(),
            description=f"Limites : [{point.critical_min} ; {point.critical_max}]. "
            f"Action corrective prévue : {point.corrective_action or 'non définie'}",
            lot_id=lot.id if lot else None,
            production_order_id=order.id if order else None,
            item_id=lot.item_id if lot else point.item_id,
        )
        rec.non_conformity_id = nc.id
        # Conservative safety measure: a CCP deviation blocks the lot (release remains human).
        if lot is not None and point.point_type == "CCP" and lot.quality_status in ("quarantine", "released"):
            _set_lot_status(ctx, lot, "blocked", f"Blocage automatique : dépassement CCP {point.code}", automatic=True)
    return rec


# ------------------------------------------------------------------ control plans


def save_plan(ctx: TenantContext, data: Any, plan_id: uuid.UUID | None = None) -> QualityPlan:
    if data.item_id:
        get_owned(ctx, Item, data.item_id, "Article")
    if plan_id is None:
        plan = QualityPlan(
            tenant_id=ctx.tenant_id,
            code=data.code,
            name=data.name,
            stage=data.stage,
            item_id=data.item_id,
            is_active=data.is_active,
            status="draft",
        )
        ctx.db.add(plan)
    else:
        plan = get_owned(ctx, QualityPlan, plan_id, "Plan de contrôle")
        plan.code, plan.name, plan.stage, plan.item_id, plan.is_active = (
            data.code,
            data.name,
            data.stage,
            data.item_id,
            data.is_active,
        )
        plan.status, plan.validated_by, plan.validated_at = "draft", None, None
        plan.checkpoints.clear()
        ctx.db.flush()
    for i, cp in enumerate(data.checkpoints):
        if cp.haccp_point_id:
            get_owned(ctx, HACCPPoint, cp.haccp_point_id, "Point HACCP")
        if cp.value_type == "numeric" and cp.min_value is None and cp.max_value is None:
            raise ValidationFailed(f"Point « {cp.name} » : définissez une limite min ou max")
        if cp.value_type == "boolean" and cp.expected_bool is None:
            raise ValidationFailed(f"Point « {cp.name} » : valeur attendue requise")
        plan.checkpoints.append(QualityCheckpoint(tenant_id=ctx.tenant_id, sort_order=i, **cp.model_dump()))
    ctx.db.flush()
    return plan


def validate_plan(ctx: TenantContext, plan_id: uuid.UUID) -> QualityPlan:
    plan = get_owned(ctx, QualityPlan, plan_id, "Plan de contrôle")
    if not plan.checkpoints:
        raise ValidationFailed("Un plan sans point de contrôle ne peut pas être validé")
    plan.status, plan.validated_by, plan.validated_at = "validated", ctx.user_id, datetime.now(UTC)
    audit_ctx(ctx, "quality.plan_validated", "quality_plan", plan.id, code=plan.code)
    return plan


def applicable_plans(ctx: TenantContext, item_id: uuid.UUID, stage: str) -> list[QualityPlan]:
    return list(
        ctx.db.scalars(
            select(QualityPlan).where(
                QualityPlan.tenant_id == ctx.tenant_id,
                QualityPlan.stage == stage,
                QualityPlan.status == "validated",
                QualityPlan.is_active.is_(True),
                (QualityPlan.item_id == item_id) | (QualityPlan.item_id.is_(None)),
            )
        )
    )


# ------------------------------------------------------------------ checks


def record_check(ctx: TenantContext, data: Any) -> QualityCheck:
    plan = get_owned(ctx, QualityPlan, data.plan_id, "Plan de contrôle")
    if plan.status != "validated":
        raise Conflict("Plan de contrôle non validé")
    lot = get_owned(ctx, StockLot, data.lot_id, "Lot") if data.lot_id else None
    order = get_owned(ctx, ProductionOrder, data.production_order_id, "OF") if data.production_order_id else None
    if lot is None and order is None:
        raise ValidationFailed("Un contrôle doit porter sur un lot ou un ordre de fabrication")
    if plan.item_id and lot and lot.item_id != plan.item_id:
        raise ValidationFailed("Ce plan ne s'applique pas à l'article du lot")
    checkpoints = {cp.id: cp for cp in plan.checkpoints}
    given = {r.checkpoint_id: r for r in data.results}
    if set(given) - set(checkpoints):
        raise ValidationFailed("Point de contrôle étranger au plan")
    missing = [cp.name for cp in plan.checkpoints if cp.id not in given]
    if missing:
        raise ValidationFailed("Résultats manquants", {"missing": missing})
    now = datetime.now(UTC)
    if data.performed_at is not None and data.performed_at > now + timedelta(minutes=10):
        # A future-dated "pass" would stay the latest check and mask later failures.
        raise ValidationFailed("La date du contrôle ne peut pas être dans le futur")
    check = QualityCheck(
        tenant_id=ctx.tenant_id,
        plan_id=plan.id,
        stage=plan.stage,
        lot_id=lot.id if lot else None,
        production_order_id=order.id if order else None,
        performed_by=ctx.user_id,
        notes=data.notes,
        result="pass",
        performed_at=data.performed_at or now,
    )
    failures: list[QualityCheckpoint] = []
    for cp_id, r in given.items():
        cp = checkpoints[cp_id]
        if cp.value_type == "numeric":
            if r.numeric_value is None:
                raise ValidationFailed(f"Valeur numérique requise : {cp.name}")
            ok = within(r.numeric_value, cp.min_value, cp.max_value)
        elif cp.value_type == "boolean":
            if r.bool_value is None:
                raise ValidationFailed(f"Valeur oui/non requise : {cp.name}")
            ok = r.bool_value == cp.expected_bool
        else:
            ok = r.is_conform if r.is_conform is not None else True
        if not ok:
            failures.append(cp)
        check.results.append(
            QualityCheckResult(
                tenant_id=ctx.tenant_id,
                checkpoint_id=cp.id,
                numeric_value=r.numeric_value,
                bool_value=r.bool_value,
                text_value=r.text_value,
                is_conform=ok,
            )
        )
    if failures:
        check.result = "fail"
    ctx.db.add(check)
    ctx.db.flush()
    if lot is not None:
        trace_event(
            ctx,
            lot_id=lot.id,
            event_type="quality_check",
            reference_type="quality_check",
            reference_id=check.id,
            details={"plan": plan.code, "result": check.result},
        )
    if failures:
        critical = any(cp.is_critical for cp in failures)
        create_nc(
            ctx,
            source="quality_check",
            severity="critical" if critical else "major",
            title=f"Contrôle {plan.name} non conforme",
            description="Points non conformes : " + ", ".join(cp.name for cp in failures),
            lot_id=lot.id if lot else None,
            production_order_id=order.id if order else None,
            item_id=lot.item_id if lot else (order.product_item_id if order else None),
            quality_check_id=check.id,
            supplier_id=lot.supplier_id if lot else None,
        )
    return check


# ------------------------------------------------------------------ non-conformities / CAPA


def create_nc(
    ctx: TenantContext,
    *,
    source: str,
    severity: str,
    title: str,
    description: str | None = None,
    lot_id: uuid.UUID | None = None,
    production_order_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
    quality_check_id: uuid.UUID | None = None,
    supplier_id: uuid.UUID | None = None,
) -> NonConformity:
    nc = NonConformity(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "non_conformity"),
        source=source,
        severity=severity,
        title=title[:255],
        description=description,
        lot_id=lot_id,
        production_order_id=production_order_id,
        item_id=item_id,
        quality_check_id=quality_check_id,
        supplier_id=supplier_id,
        detected_by=ctx.user_id,
    )
    ctx.db.add(nc)
    ctx.db.flush()
    audit_ctx(ctx, "quality.nc_created", "non_conformity", nc.id, severity=severity, source=source)
    emit(
        ctx,
        "quality.nc_created",
        {
            "nc_id": nc.id,
            "number": nc.number,
            "severity": severity,
            "source": source,
            "title": nc.title,
            "lot_id": lot_id,
            "production_order_id": production_order_id,
        },
    )
    return nc


def create_manual_nc(ctx: TenantContext, data: Any) -> NonConformity:
    for model, key, label in (
        (StockLot, "lot_id", "Lot"),
        (Item, "item_id", "Article"),
        (ProductionOrder, "production_order_id", "OF"),
        (Supplier, "supplier_id", "Fournisseur"),
    ):
        if getattr(data, key):
            get_owned(ctx, model, getattr(data, key), label)
    return create_nc(
        ctx,
        source=data.source,
        severity=data.severity,
        title=data.title,
        description=data.description,
        lot_id=data.lot_id,
        production_order_id=data.production_order_id,
        item_id=data.item_id,
        supplier_id=data.supplier_id,
    )


def update_nc(ctx: TenantContext, nc_id: uuid.UUID, data: Any) -> NonConformity:
    nc = get_owned(ctx, NonConformity, nc_id, "Non-conformité")
    if nc.status == "closed":
        raise Conflict("Non-conformité clôturée")
    changes = data.model_dump(exclude_unset=True)
    if "severity" in changes and changes["severity"] != nc.severity:
        # Severity drives lot-release blockers: only quality managers may change it, and it is audited.
        ctx.require("quality.manage")
        audit_ctx(
            ctx, "quality.nc_severity_changed", "non_conformity", nc.id, previous=nc.severity, new=changes["severity"]
        )
    for k, v in changes.items():
        setattr(nc, k, v)
    return nc


def close_nc(ctx: TenantContext, nc_id: uuid.UUID, verification_notes: str) -> NonConformity:
    nc = get_owned(ctx, NonConformity, nc_id, "Non-conformité")
    if nc.status == "closed":
        raise Conflict("Déjà clôturée")
    if not nc.root_cause:
        raise ValidationFailed("Analyse de cause racine requise avant clôture")
    pending = [a for a in nc.actions if a.status not in ("done", "verified")]
    if pending:
        raise Conflict(f"{len(pending)} action(s) corrective(s) non réalisée(s)")
    if nc.severity == "critical" and not nc.actions:
        raise ValidationFailed("Une non-conformité critique exige au moins une action corrective")
    nc.status, nc.closed_by, nc.closed_at = "closed", ctx.user_id, datetime.now(UTC)
    nc.verification_notes = verification_notes
    audit_ctx(ctx, "quality.nc_closed", "non_conformity", nc.id)
    return nc


def add_action(ctx: TenantContext, nc_id: uuid.UUID, data: Any) -> CorrectiveAction:
    nc = get_owned(ctx, NonConformity, nc_id, "Non-conformité")
    if nc.status == "closed":
        raise Conflict("Non-conformité clôturée")
    check_member(ctx, data.responsible_user_id)
    action = CorrectiveAction(tenant_id=ctx.tenant_id, non_conformity_id=nc.id, **data.model_dump())
    ctx.db.add(action)
    if nc.status == "open":
        nc.status = "action_pending"
    ctx.db.flush()
    return action


def update_action(ctx: TenantContext, action_id: uuid.UUID, status: str, notes: str | None) -> CorrectiveAction:
    action = get_owned(ctx, CorrectiveAction, action_id, "Action corrective")
    order = ["planned", "in_progress", "done", "verified"]
    if order.index(status) < order.index(action.status):
        raise Conflict("Retour arrière de statut interdit")
    if status == "verified":
        if not ctx.has("quality.manage"):
            ctx.require("quality.manage")
        action.verified_by, action.verified_at = ctx.user_id, datetime.now(UTC)
    if status in ("done", "verified") and action.completed_at is None:
        action.completed_at = datetime.now(UTC)
    action.status = status
    if notes:
        action.effectiveness_notes = notes
    return action


# ------------------------------------------------------------------ lot release (human only)


def _set_lot_status(
    ctx: TenantContext, lot: StockLot, decision: str, reason: str | None, automatic: bool = False
) -> LotReleaseDecision:
    rec = LotReleaseDecision(
        tenant_id=ctx.tenant_id,
        lot_id=lot.id,
        previous_status=lot.quality_status,
        decision=decision,
        reason=reason,
        decided_by=ctx.user_id,
    )
    lot.quality_status = decision
    ctx.db.add(rec)
    trace_event(
        ctx,
        lot_id=lot.id,
        event_type=decision,
        reference_type="lot_decision",
        details={"reason": reason, "automatic": automatic, "previous": rec.previous_status},
    )
    audit_ctx(
        ctx, f"quality.lot_{decision}", "stock_lot", lot.id, lot=lot.lot_number, reason=reason, automatic=automatic
    )
    emit(
        ctx,
        "quality.lot_decision",
        {
            "lot_id": lot.id,
            "lot_number": lot.lot_number,
            "item_id": lot.item_id,
            "decision": decision,
            "previous": rec.previous_status,
            "reason": reason,
            "automatic": automatic,
        },
    )
    ctx.db.flush()
    return rec


def release_readiness(ctx: TenantContext, lot: StockLot) -> dict[str, Any]:
    """Blocking reasons that prevent a release (shown to the quality manager before deciding)."""
    blockers: list[str] = []
    if lot.expiry_date and lot.expiry_date < datetime.now(UTC).date():
        blockers.append("Lot périmé")
    open_ncs = (
        ctx.db.scalar(
            select(func.count())
            .select_from(NonConformity)
            .where(
                NonConformity.lot_id == lot.id,
                NonConformity.status.in_(OPEN_NC),
                NonConformity.severity.in_(("major", "critical")),
            )
        )
        or 0
    )
    if open_ncs:
        blockers.append(f"{open_ncs} non-conformité(s) majeure(s)/critique(s) ouverte(s)")
    stage = "reception" if lot.origin == "receipt" else "finished_product"
    plans = applicable_plans(ctx, lot.item_id, stage)
    last = ctx.db.scalars(
        select(QualityCheck)
        .where(QualityCheck.lot_id == lot.id, QualityCheck.stage == stage)
        .order_by(QualityCheck.performed_at.desc())
    ).first()
    if plans and (last is None or last.result != "pass"):
        blockers.append("Contrôle qualité conforme requis (plan " + ", ".join(p.code for p in plans) + ")")
    return {
        "lot_id": lot.id,
        "lot_number": lot.lot_number,
        "quality_status": lot.quality_status,
        "can_release": not blockers,
        "blockers": blockers,
        "last_check": {"id": last.id, "result": last.result, "performed_at": last.performed_at} if last else None,
    }


def decide_lot(ctx: TenantContext, lot_id: uuid.UUID, decision: str, reason: str | None) -> LotReleaseDecision:
    lot = get_owned(ctx, StockLot, lot_id, "Lot")
    if lot.quality_status == decision:
        raise Conflict(f"Lot déjà au statut {decision}")
    if lot.quality_status == "rejected":
        raise Conflict("Un lot rejeté ne peut plus changer de statut")
    if decision == "released":
        readiness = release_readiness(ctx, lot)
        if not readiness["can_release"]:
            raise Conflict("Libération impossible", {"blockers": readiness["blockers"]})
    elif not reason:
        raise ValidationFailed("Motif obligatoire pour rejeter, bloquer ou remettre en quarantaine")
    return _set_lot_status(ctx, lot, decision, reason)
