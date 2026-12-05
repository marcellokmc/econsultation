"""Recipes (versioned, approval-frozen) and manufacturing orders (consumption, output, losses, costing)."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from app.core.context import TenantContext
from app.core.errors import Conflict, ValidationFailed
from app.models.catalog import Item, Unit, Warehouse
from app.models.operations import Employee
from app.models.production import (
    ProductionConsumption,
    ProductionLine,
    ProductionLoss,
    ProductionOperator,
    ProductionOrder,
    ProductionRecord,
    Recipe,
    RecipeLine,
    RecipeVersion,
)
from app.models.stock import StockLot
from app.services import stock as stock_svc
from app.services.common import audit_ctx, get_owned, next_number
from app.services.integrations import emit
from app.services.units import q4, to_item_base

ZERO = Decimal("0")
HUNDRED = Decimal("100")
PRODUCIBLE_KINDS = ("finished_product", "semi_finished")
OPEN_STATUSES = ("planned", "released", "in_progress")


def m2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


# ================================================================== recipes


def _build_lines(ctx: TenantContext, version: RecipeVersion, lines: list[Any], product_id: uuid.UUID) -> None:
    if not lines:
        raise ValidationFailed("Une recette doit contenir au moins un ingrédient")
    seen: set[uuid.UUID] = set()
    for i, line in enumerate(lines):
        item = get_owned(ctx, Item, line.item_id, "Ingrédient")
        if item.id == product_id:
            raise ValidationFailed("Un produit ne peut pas être son propre ingrédient")
        if item.id in seen:
            raise ValidationFailed(f"Ingrédient en double : {item.name}")
        seen.add(item.id)
        unit = get_owned(ctx, Unit, line.unit_id, "Unité") if line.unit_id else item.base_unit
        version.lines.append(
            RecipeLine(
                tenant_id=ctx.tenant_id,
                item_id=item.id,
                quantity=line.quantity,
                unit_id=unit.id,
                quantity_base=to_item_base(ctx.db, item, line.quantity, unit),
                loss_pct=line.loss_pct,
                sort_order=i,
                notes=line.notes,
            )
        )


def create_recipe(ctx: TenantContext, data: Any) -> Recipe:
    product = get_owned(ctx, Item, data.product_item_id, "Produit")
    if product.kind not in PRODUCIBLE_KINDS:
        raise ValidationFailed("Le produit d'une recette doit être un produit fini ou semi-fini")
    recipe = Recipe(
        tenant_id=ctx.tenant_id,
        code=data.code,
        name=data.name,
        product_item_id=product.id,
        description=data.description,
    )
    ctx.db.add(recipe)
    ctx.db.flush()
    _new_version(ctx, recipe, data.version)
    ctx.db.refresh(recipe)
    return recipe


def _new_version(ctx: TenantContext, recipe: Recipe, data: Any) -> RecipeVersion:
    last = ctx.db.scalar(select(func.max(RecipeVersion.version)).where(RecipeVersion.recipe_id == recipe.id)) or 0
    version = RecipeVersion(
        tenant_id=ctx.tenant_id,
        recipe_id=recipe.id,
        version=last + 1,
        status="draft",
        batch_quantity=data.batch_quantity,
        expected_yield_pct=data.expected_yield_pct,
        instructions=data.instructions,
        change_notes=data.change_notes,
        created_by=ctx.user_id,
    )
    ctx.db.add(version)
    _build_lines(ctx, version, data.lines, recipe.product_item_id)
    ctx.db.flush()
    return version


def add_version(ctx: TenantContext, recipe_id: uuid.UUID, data: Any) -> RecipeVersion:
    recipe = get_owned(ctx, Recipe, recipe_id, "Recette")
    return _new_version(ctx, recipe, data)


def update_draft(ctx: TenantContext, version_id: uuid.UUID, data: Any) -> RecipeVersion:
    version = get_owned(ctx, RecipeVersion, version_id, "Version de recette")
    if version.status != "draft":
        raise Conflict("Une version approuvée ou archivée est figée : créez une nouvelle version")
    version.batch_quantity = data.batch_quantity
    version.expected_yield_pct = data.expected_yield_pct
    version.instructions = data.instructions
    version.change_notes = data.change_notes
    version.lines.clear()
    ctx.db.flush()
    _build_lines(ctx, version, data.lines, version.recipe.product_item_id)
    ctx.db.flush()
    return version


def approve_version(ctx: TenantContext, version_id: uuid.UUID) -> RecipeVersion:
    version = get_owned(ctx, RecipeVersion, version_id, "Version de recette")
    if version.status != "draft":
        raise Conflict("Seule une version brouillon peut être approuvée")
    for other in ctx.db.scalars(
        select(RecipeVersion).where(RecipeVersion.recipe_id == version.recipe_id, RecipeVersion.status == "approved")
    ):
        other.status = "archived"
    version.status = "approved"
    version.approved_by = ctx.user_id
    version.approved_at = datetime.now(UTC)
    audit_ctx(ctx, "recipes.approved", "recipe_version", version.id, version=version.version)
    ctx.db.flush()
    return version


def version_cost(version: RecipeVersion) -> dict[str, Any]:
    """Theoretical cost from standard costs, including planned losses per ingredient."""
    lines = []
    total = ZERO
    for line in version.lines:
        qty = line.quantity_base * (1 + line.loss_pct / HUNDRED)
        cost = qty * line.item.standard_cost
        total += cost
        lines.append(
            {
                "item_id": line.item_id,
                "item_code": line.item.code,
                "item_name": line.item.name,
                "kind": line.item.kind,
                "quantity_base": q4(qty),
                "unit": line.item.base_unit.code,
                "standard_cost": line.item.standard_cost,
                "cost": m2(cost),
            }
        )
    per_unit = total / version.batch_quantity if version.batch_quantity else ZERO
    return {
        "batch_quantity": version.batch_quantity,
        "batch_cost": m2(total),
        "unit_cost": q4(per_unit),
        "lines": lines,
    }


# ================================================================== production orders


def _approved_version(ctx: TenantContext, version_id: uuid.UUID, product_id: uuid.UUID) -> RecipeVersion:
    version = get_owned(ctx, RecipeVersion, version_id, "Version de recette")
    if version.status != "approved":
        raise ValidationFailed("Un ordre de fabrication exige une version de recette approuvée")
    if version.recipe.product_item_id != product_id:
        raise ValidationFailed("La recette ne correspond pas au produit")
    return version


def create_order(ctx: TenantContext, data: Any) -> ProductionOrder:
    product = get_owned(ctx, Item, data.product_item_id, "Produit")
    if data.recipe_version_id:
        version = _approved_version(ctx, data.recipe_version_id, product.id)
    else:
        latest = ctx.db.scalars(
            select(RecipeVersion)
            .join(Recipe)
            .where(
                Recipe.tenant_id == ctx.tenant_id,
                Recipe.product_item_id == product.id,
                Recipe.deleted_at.is_(None),
                RecipeVersion.status == "approved",
            )
            .order_by(RecipeVersion.approved_at.desc())
        ).first()
        if latest is None:
            raise ValidationFailed("Aucune recette approuvée pour ce produit")
        version = latest
    get_owned(ctx, Warehouse, data.source_warehouse_id, "Entrepôt source")
    get_owned(ctx, Warehouse, data.output_warehouse_id, "Entrepôt de sortie")
    if data.line_id:
        get_owned(ctx, ProductionLine, data.line_id, "Ligne de production")
    if data.planned_start and data.planned_end and data.planned_end < data.planned_start:
        raise ValidationFailed("La fin planifiée précède le début")
    order = ProductionOrder(
        tenant_id=ctx.tenant_id,
        number=next_number(ctx, "production_order"),
        product_item_id=product.id,
        recipe_version_id=version.id,
        line_id=data.line_id,
        source_warehouse_id=data.source_warehouse_id,
        output_warehouse_id=data.output_warehouse_id,
        planned_quantity=data.planned_quantity,
        planned_start=data.planned_start,
        planned_end=data.planned_end,
        status="planned",
        notes=data.notes,
        created_by=ctx.user_id,
    )
    ctx.db.add(order)
    ctx.db.flush()
    ctx.db.refresh(order)
    return order


def _open_order(ctx: TenantContext, order_id: uuid.UUID) -> ProductionOrder:
    order = get_owned(ctx, ProductionOrder, order_id, "Ordre de fabrication")
    if order.status not in OPEN_STATUSES:
        raise Conflict(f"Ordre {order.number} non modifiable (statut : {order.status})")
    return order


def _ensure_started(order: ProductionOrder) -> None:
    if order.status != "in_progress":
        order.status = "in_progress"
        order.actual_start = order.actual_start or datetime.now(UTC)


def start_order(ctx: TenantContext, order_id: uuid.UUID) -> ProductionOrder:
    order = _open_order(ctx, order_id)
    _ensure_started(order)
    return order


def theoretical_requirements(order: ProductionOrder, quantity: Decimal | None = None) -> dict[uuid.UUID, Decimal]:
    version = order.recipe_version
    factor = (quantity if quantity is not None else order.planned_quantity) / version.batch_quantity
    return {line.item_id: q4(line.quantity_base * factor * (1 + line.loss_pct / HUNDRED)) for line in version.lines}


def consume(
    ctx: TenantContext, order_id: uuid.UUID, *, item_id: uuid.UUID, quantity: Decimal, lot_id: uuid.UUID | None = None
) -> list[ProductionConsumption]:
    order = _open_order(ctx, order_id)
    if quantity <= 0:
        raise ValidationFailed("La quantité consommée doit être positive")
    item = get_owned(ctx, Item, item_id, "Article")
    warehouse = get_owned(ctx, Warehouse, order.source_warehouse_id, "Entrepôt")
    if lot_id:
        lot = get_owned(ctx, StockLot, lot_id, "Lot")
        if lot.item_id != item.id:
            raise ValidationFailed("Le lot ne correspond pas à l'article")
        if lot.quality_status != "released":
            raise Conflict(f"Lot {lot.lot_number} non libéré ({lot.quality_status}) : consommation interdite")
        if lot.expiry_date and lot.expiry_date < datetime.now(UTC).date():
            raise Conflict(f"Lot {lot.lot_number} périmé")
        allocations = [stock_svc.Allocation(lot, q4(quantity))]
    else:
        allocations = stock_svc.allocate(ctx, item, warehouse, quantity)
    _ensure_started(order)
    out = []
    for a in allocations:
        mv = stock_svc.post_movement(
            ctx,
            lot=a.lot,
            warehouse=warehouse,
            quantity=-a.quantity,
            movement_type="production_consumption",
            reference_type="production_order",
            reference_id=order.id,
        )
        rec = ProductionConsumption(
            tenant_id=ctx.tenant_id,
            production_order_id=order.id,
            item_id=item.id,
            lot_id=a.lot.id,
            warehouse_id=warehouse.id,
            quantity=a.quantity,
            unit_cost=a.lot.unit_cost,
            movement_id=mv.id,
            recorded_by=ctx.user_id,
        )
        ctx.db.add(rec)
        out.append(rec)
    ctx.db.flush()
    return out


def consume_theoretical(ctx: TenantContext, order_id: uuid.UUID, output_quantity: Decimal) -> list[Any]:
    """Backflush: consume every ingredient at its theoretical quantity for `output_quantity` (FEFO)."""
    order = _open_order(ctx, order_id)
    if output_quantity <= 0:
        raise ValidationFailed("Quantité invalide")
    out: list[Any] = []
    for item_id, qty in theoretical_requirements(order, output_quantity).items():
        out.extend(consume(ctx, order.id, item_id=item_id, quantity=qty))
    return out


def record_output(
    ctx: TenantContext,
    order_id: uuid.UUID,
    *,
    quantity: Decimal,
    lot_number: str | None,
    expiry_date: date | None,
    manufactured_at: date | None,
) -> ProductionRecord:
    order = _open_order(ctx, order_id)
    if quantity <= 0:
        raise ValidationFailed("La quantité produite doit être positive")
    product = order.product
    warehouse = get_owned(ctx, Warehouse, order.output_warehouse_id, "Entrepôt")
    provisional_cost = version_cost(order.recipe_version)["unit_cost"]
    lot = stock_svc.create_lot(
        ctx,
        product,
        origin="production",
        lot_number=lot_number,
        expiry_date=expiry_date,
        manufactured_at=manufactured_at or datetime.now(UTC).date(),
        unit_cost=provisional_cost,
        production_order_id=order.id,
    )
    _ensure_started(order)
    mv = stock_svc.post_movement(
        ctx,
        lot=lot,
        warehouse=warehouse,
        quantity=quantity,
        movement_type="production_output",
        reference_type="production_order",
        reference_id=order.id,
    )
    rec = ProductionRecord(
        tenant_id=ctx.tenant_id,
        production_order_id=order.id,
        lot_id=lot.id,
        warehouse_id=warehouse.id,
        quantity=q4(quantity),
        movement_id=mv.id,
        recorded_by=ctx.user_id,
    )
    ctx.db.add(rec)
    ctx.db.flush()
    ctx.db.refresh(rec)
    return rec


def record_loss(ctx: TenantContext, order_id: uuid.UUID, data: Any) -> ProductionLoss:
    order = _open_order(ctx, order_id)
    if data.item_id:
        get_owned(ctx, Item, data.item_id, "Article")
    loss = ProductionLoss(
        tenant_id=ctx.tenant_id,
        production_order_id=order.id,
        item_id=data.item_id,
        quantity=data.quantity,
        loss_type=data.loss_type,
        reason=data.reason,
        recorded_by=ctx.user_id,
    )
    ctx.db.add(loss)
    ctx.db.flush()
    return loss


def assign_operator(ctx: TenantContext, order_id: uuid.UUID, data: Any) -> ProductionOperator:
    order = _open_order(ctx, order_id)
    emp = get_owned(ctx, Employee, data.employee_id, "Employé")
    op = ctx.db.scalars(
        select(ProductionOperator).where(
            ProductionOperator.production_order_id == order.id, ProductionOperator.employee_id == emp.id
        )
    ).first()
    if op is None:
        op = ProductionOperator(tenant_id=ctx.tenant_id, production_order_id=order.id, employee_id=emp.id)
        ctx.db.add(op)
    op.role = data.role
    op.hours = data.hours
    ctx.db.flush()
    return op


def update_times(ctx: TenantContext, order_id: uuid.UUID, data: Any) -> ProductionOrder:
    order = _open_order(ctx, order_id)
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(order, k, v)
    return order


def complete_order(ctx: TenantContext, order_id: uuid.UUID) -> ProductionOrder:
    order = _open_order(ctx, order_id)
    produced = ctx.db.scalar(
        select(func.count()).select_from(ProductionRecord).where(ProductionRecord.production_order_id == order.id)
    )
    if not produced:
        raise Conflict("Aucune production déclarée : impossible de terminer l'ordre")
    order.status = "completed"
    order.actual_end = datetime.now(UTC)
    return order


def close_order(ctx: TenantContext, order_id: uuid.UUID) -> ProductionOrder:
    """Freeze costs and revalue produced lots at actual unit cost."""
    order = get_owned(ctx, ProductionOrder, order_id, "Ordre de fabrication")
    if order.status != "completed":
        raise Conflict("Seul un ordre terminé peut être clôturé")
    report = order_report(ctx, order)
    order.theoretical_cost = report["costs"]["theoretical_total_for_actual_output"]
    order.actual_cost = report["costs"]["actual_total"]
    unit_cost = report["costs"]["actual_unit_cost"]
    if unit_cost is not None:
        for rec in ctx.db.scalars(select(ProductionRecord).where(ProductionRecord.production_order_id == order.id)):
            rec.lot.unit_cost = unit_cost
    order.status = "closed"
    order.closed_by = ctx.user_id
    order.closed_at = datetime.now(UTC)
    audit_ctx(
        ctx, "production.closed", "production_order", order.id, number=order.number, actual_cost=order.actual_cost
    )
    emit(
        ctx,
        "production.order_closed",
        {
            "order_id": order.id,
            "number": order.number,
            "product_item_id": order.product_item_id,
            "actual_cost": order.actual_cost,
            "theoretical_cost": order.theoretical_cost,
        },
    )
    ctx.db.flush()
    return order


def cancel_order(ctx: TenantContext, order_id: uuid.UUID, reason: str) -> ProductionOrder:
    order = _open_order(ctx, order_id)
    has_moves = ctx.db.scalar(
        select(func.count())
        .select_from(ProductionConsumption)
        .where(ProductionConsumption.production_order_id == order.id)
    ) or ctx.db.scalar(
        select(func.count()).select_from(ProductionRecord).where(ProductionRecord.production_order_id == order.id)
    )
    if has_moves:
        raise Conflict("Des consommations ou productions existent : terminez puis clôturez l'ordre")
    order.status = "cancelled"
    order.notes = f"{order.notes or ''}\nAnnulé : {reason}".strip()
    audit_ctx(ctx, "production.cancelled", "production_order", order.id, reason=reason)
    return order


# ================================================================== reporting


def _rate(ctx: TenantContext, key: str) -> Decimal:
    return Decimal(str((ctx.company.settings or {}).get(key, 0) or 0))


def redact_order_report(ctx: TenantContext, report: dict[str, Any]) -> dict[str, Any]:
    """Costs (incl. labour, which can reveal an operator's hourly cost) are finance data."""
    if not ctx.has("finance.read"):
        report.pop("costs", None)
        for m in report.get("materials", []):
            m.pop("theoretical_cost", None)
            m.pop("actual_cost", None)
    return report


def order_report(ctx: TenantContext, order: ProductionOrder) -> dict[str, Any]:
    """Planned vs actual: quantities, materials, losses, yield, theoretical vs actual cost."""
    db = ctx.db
    consumptions = list(
        db.scalars(select(ProductionConsumption).where(ProductionConsumption.production_order_id == order.id))
    )
    records = list(db.scalars(select(ProductionRecord).where(ProductionRecord.production_order_id == order.id)))
    losses = list(db.scalars(select(ProductionLoss).where(ProductionLoss.production_order_id == order.id)))
    operators = list(db.scalars(select(ProductionOperator).where(ProductionOperator.production_order_id == order.id)))
    produced = sum((r.quantity for r in records), ZERO)
    version = order.recipe_version

    theo_plan = theoretical_requirements(order)
    theo_actual = theoretical_requirements(order, produced) if produced else {k: ZERO for k in theo_plan}
    actual_qty: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    actual_cost: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for c in consumptions:
        actual_qty[c.item_id] += c.quantity
        actual_cost[c.item_id] += c.quantity * c.unit_cost

    items = {line.item_id: line.item for line in version.lines}
    for c in consumptions:
        items.setdefault(c.item_id, c.item)
    materials = []
    mat_theo_plan_cost = mat_theo_actual_cost = mat_actual_cost = ZERO
    for item_id, item in items.items():
        tp = theo_plan.get(item_id, ZERO)
        ta = theo_actual.get(item_id, ZERO)
        aq = actual_qty.get(item_id, ZERO)
        ac = actual_cost.get(item_id, ZERO)
        mat_theo_plan_cost += tp * item.standard_cost
        mat_theo_actual_cost += ta * item.standard_cost
        mat_actual_cost += ac
        materials.append(
            {
                "item_id": item_id,
                "item_code": item.code,
                "item_name": item.name,
                "unit": item.base_unit.code,
                "theoretical_for_plan": tp,
                "theoretical_for_actual_output": ta,
                "actual": q4(aq),
                "variance": q4(aq - ta),
                "variance_pct": float(q4((aq - ta) / ta * HUNDRED)) if ta else None,
                "theoretical_cost": m2(ta * item.standard_cost),
                "actual_cost": m2(ac),
                "in_recipe": item_id in theo_plan,
            }
        )

    labor_hours = sum((o.hours for o in operators), ZERO) or order.labor_hours
    if operators:
        emp_cost = {
            e.id: e.hourly_cost
            for e in db.scalars(select(Employee).where(Employee.id.in_([o.employee_id for o in operators])))
        }
        labor_cost = sum((o.hours * emp_cost.get(o.employee_id, ZERO) for o in operators), ZERO)
        if labor_cost == 0:
            labor_cost = labor_hours * _rate(ctx, "labor_rate_per_hour")
    else:
        labor_cost = labor_hours * _rate(ctx, "labor_rate_per_hour")
    energy_cost = order.energy_kwh * _rate(ctx, "energy_cost_per_kwh")
    machine_cost = order.machine_hours * _rate(ctx, "machine_rate_per_hour")
    overhead_pct = _rate(ctx, "overhead_rate_pct")
    direct = mat_actual_cost + labor_cost + energy_cost + machine_cost
    overhead = direct * overhead_pct / HUNDRED
    actual_total = direct + overhead
    theo_total_plan = mat_theo_plan_cost * (1 + overhead_pct / HUNDRED)
    theo_total_actual = mat_theo_actual_cost * (1 + overhead_pct / HUNDRED)

    # Material (mass) yield, only when every quantity is a mass (explicit, no implicit conversion).
    material_yield = None
    if (
        order.product.base_unit.dimension == "mass"
        and consumptions
        and all(c.item.base_unit.dimension == "mass" for c in consumptions)
    ):
        consumed_kg = sum((c.quantity * c.item.base_unit.factor_to_base for c in consumptions), ZERO)
        produced_kg = produced * order.product.base_unit.factor_to_base
        material_yield = float(q4(produced_kg / consumed_kg * HUNDRED)) if consumed_kg else None

    loss_total = sum((loss.quantity for loss in losses), ZERO)
    duration_h = None
    if order.actual_start and order.actual_end:
        duration_h = round((order.actual_end - order.actual_start).total_seconds() / 3600, 2)
    return {
        "order_id": order.id,
        "number": order.number,
        "status": order.status,
        "product": {
            "id": order.product.id,
            "code": order.product.code,
            "name": order.product.name,
            "unit": order.product.base_unit.code,
        },
        "recipe_version": version.version,
        "quantities": {
            "planned": order.planned_quantity,
            "produced": q4(produced),
            "losses": q4(loss_total),
            "yield_vs_plan_pct": float(q4(produced / order.planned_quantity * HUNDRED))
            if order.planned_quantity
            else None,
            "expected_yield_pct": version.expected_yield_pct,
            "material_yield_pct": material_yield,
        },
        "materials": sorted(materials, key=lambda m: m["item_code"]),
        "losses": [
            {
                "id": loss.id,
                "item_id": loss.item_id,
                "quantity": loss.quantity,
                "loss_type": loss.loss_type,
                "reason": loss.reason,
                "recorded_at": loss.recorded_at,
            }
            for loss in losses
        ],
        "outputs": [
            {
                "lot_id": r.lot_id,
                "lot_number": r.lot.lot_number,
                "quantity": r.quantity,
                "quality_status": r.lot.quality_status,
                "recorded_at": r.recorded_at,
            }
            for r in records
        ],
        "time": {
            "labor_hours": labor_hours,
            "machine_hours": order.machine_hours,
            "energy_kwh": order.energy_kwh,
            "downtime_minutes": order.downtime_minutes,
            "duration_hours": duration_h,
            "operators": [{"employee_id": o.employee_id, "role": o.role, "hours": o.hours} for o in operators],
        },
        "costs": {
            "materials_theoretical_for_plan": m2(mat_theo_plan_cost),
            "materials_theoretical_for_actual_output": m2(mat_theo_actual_cost),
            "materials_actual": m2(mat_actual_cost),
            "labor": m2(labor_cost),
            "energy": m2(energy_cost),
            "machine": m2(machine_cost),
            "overhead_pct": overhead_pct,
            "overhead": m2(overhead),
            "theoretical_total_for_plan": m2(theo_total_plan),
            "theoretical_total_for_actual_output": m2(theo_total_actual),
            "actual_total": m2(actual_total),
            "variance": m2(actual_total - theo_total_actual),
            "theoretical_unit_cost": q4(theo_total_plan / order.planned_quantity) if order.planned_quantity else None,
            "actual_unit_cost": q4(actual_total / produced) if produced else None,
            "currency": ctx.company.currency,
        },
    }
