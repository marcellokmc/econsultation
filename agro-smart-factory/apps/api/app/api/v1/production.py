"""Recipes and manufacturing orders."""

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.core.context import TenantContext, require
from app.models.identity import Site
from app.models.production import ProductionLine, ProductionOrder, Recipe, RecipeVersion
from app.schemas.common import Page
from app.schemas.production import (
    BackflushIn,
    CancelIn,
    ConsumeIn,
    ConsumptionOut,
    LossIn,
    LossOut,
    OperatorIn,
    OperatorOut,
    OrderIn,
    OrderOut,
    OutputIn,
    OutputOut,
    ProductionLineIn,
    ProductionLineOut,
    RecipeIn,
    RecipeOut,
    RecipeVersionIn,
    RecipeVersionOut,
    TimesIn,
)
from app.services import production as svc
from app.services.common import get_owned, paginate

router = APIRouter(tags=["production"])
RRead = Annotated[TenantContext, Depends(require("recipes.read"))]
RWrite = Annotated[TenantContext, Depends(require("recipes.write"))]
RApprove = Annotated[TenantContext, Depends(require("recipes.approve"))]
PRead = Annotated[TenantContext, Depends(require("production.read"))]
PWrite = Annotated[TenantContext, Depends(require("production.write"))]
PExec = Annotated[TenantContext, Depends(require("production.execute"))]
PClose = Annotated[TenantContext, Depends(require("production.close"))]


# ------------------------------------------------------------------ recipes (confidential)


@router.get("/recipes", response_model=Page[RecipeOut])
def list_recipes(
    ctx: RRead,
    q: str | None = None,
    product_item_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(Recipe).where(Recipe.tenant_id == ctx.tenant_id, Recipe.deleted_at.is_(None)).order_by(Recipe.code)
    if q:
        stmt = stmt.where(
            or_(func.lower(Recipe.name).like(f"%{q.lower()}%"), func.lower(Recipe.code).like(f"%{q.lower()}%"))
        )
    if product_item_id:
        stmt = stmt.where(Recipe.product_item_id == product_item_id)
    return paginate(ctx.db, stmt, page, page_size)


@router.post("/recipes", response_model=RecipeOut, status_code=201)
def create_recipe(data: RecipeIn, ctx: RWrite) -> Recipe:
    return svc.create_recipe(ctx, data)


@router.get("/recipes/{recipe_id}", response_model=RecipeOut)
def get_recipe(recipe_id: uuid.UUID, ctx: RRead) -> Recipe:
    return get_owned(ctx, Recipe, recipe_id, "Recette")


@router.post("/recipes/{recipe_id}/versions", response_model=RecipeVersionOut, status_code=201)
def add_version(recipe_id: uuid.UUID, data: RecipeVersionIn, ctx: RWrite) -> RecipeVersion:
    return svc.add_version(ctx, recipe_id, data)


@router.put("/recipe-versions/{version_id}", response_model=RecipeVersionOut)
def update_version(version_id: uuid.UUID, data: RecipeVersionIn, ctx: RWrite) -> RecipeVersion:
    return svc.update_draft(ctx, version_id, data)


@router.post("/recipe-versions/{version_id}/approve", response_model=RecipeVersionOut)
def approve_version(version_id: uuid.UUID, ctx: RApprove) -> RecipeVersion:
    return svc.approve_version(ctx, version_id)


@router.get("/recipe-versions/{version_id}/cost")
def version_cost(version_id: uuid.UUID, ctx: RRead) -> dict[str, Any]:
    v = get_owned(ctx, RecipeVersion, version_id, "Version de recette")
    return {**svc.version_cost(v), "currency": ctx.company.currency}


@router.get("/recipe-versions/{version_id}/scale")
def scale(version_id: uuid.UUID, ctx: RRead, quantity: float = Query(gt=0)) -> dict[str, Any]:
    """Ingredient quantities needed to produce `quantity` (product base unit)."""
    from decimal import Decimal

    v = get_owned(ctx, RecipeVersion, version_id, "Version de recette")
    factor = Decimal(str(quantity)) / v.batch_quantity
    return {
        "quantity": quantity,
        "lines": [
            {
                "item_id": li.item_id,
                "item_name": li.item.name,
                "unit": li.item.base_unit.code,
                "quantity": svc.q4(li.quantity_base * factor * (1 + li.loss_pct / svc.HUNDRED)),
            }
            for li in v.lines
        ],
    }


# ------------------------------------------------------------------ lines


@router.get("/production/lines", response_model=list[ProductionLineOut])
def list_lines(ctx: PRead) -> list[ProductionLine]:
    return list(
        ctx.db.scalars(
            select(ProductionLine).where(ProductionLine.tenant_id == ctx.tenant_id).order_by(ProductionLine.code)
        )
    )


@router.post("/production/lines", response_model=ProductionLineOut, status_code=201)
def create_line(data: ProductionLineIn, ctx: PWrite) -> ProductionLine:
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")
    line = ProductionLine(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(line)
    ctx.db.flush()
    return line


@router.put("/production/lines/{line_id}", response_model=ProductionLineOut)
def update_line(line_id: uuid.UUID, data: ProductionLineIn, ctx: PWrite) -> ProductionLine:
    line = get_owned(ctx, ProductionLine, line_id, "Ligne")
    for k, v in data.model_dump().items():
        setattr(line, k, v)
    return line


# ------------------------------------------------------------------ orders


def _order_out(ctx: TenantContext, order: ProductionOrder) -> OrderOut:
    """Order costs (materials + labour) are finance data: hidden without finance.read."""
    out = OrderOut.model_validate(order)
    if not ctx.has("finance.read"):
        out = out.model_copy(update={"theoretical_cost": None, "actual_cost": None})
    return out


@router.get("/production/orders", response_model=Page[OrderOut])
def list_orders(
    ctx: PRead,
    status: str | None = None,
    product_item_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(ProductionOrder).where(ProductionOrder.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(ProductionOrder.status.in_(status.split(",")))
    if product_item_id:
        stmt = stmt.where(ProductionOrder.product_item_id == product_item_id)
    if date_from:
        stmt = stmt.where(ProductionOrder.created_at >= date_from)
    if date_to:
        stmt = stmt.where(ProductionOrder.created_at < date_to)
    if q:
        stmt = stmt.where(ProductionOrder.number.ilike(f"%{q}%"))
    result = paginate(ctx.db, stmt.order_by(ProductionOrder.created_at.desc()), page, page_size)
    result["items"] = [_order_out(ctx, o) for o in result["items"]]
    return result


@router.post("/production/orders", response_model=OrderOut, status_code=201)
def create_order(data: OrderIn, ctx: PWrite) -> OrderOut:
    return _order_out(ctx, svc.create_order(ctx, data))


@router.get("/production/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: uuid.UUID, ctx: PRead) -> OrderOut:
    return _order_out(ctx, get_owned(ctx, ProductionOrder, order_id, "Ordre de fabrication"))


@router.get("/production/orders/{order_id}/report")
def order_report(order_id: uuid.UUID, ctx: PRead) -> dict[str, Any]:
    order = get_owned(ctx, ProductionOrder, order_id, "Ordre de fabrication")
    return svc.redact_order_report(ctx, svc.order_report(ctx, order))


@router.post("/production/orders/{order_id}/start", response_model=OrderOut)
def start(order_id: uuid.UUID, ctx: PExec) -> OrderOut:
    return _order_out(ctx, svc.start_order(ctx, order_id))


@router.post("/production/orders/{order_id}/consumptions", response_model=list[ConsumptionOut], status_code=201)
def consume(order_id: uuid.UUID, data: ConsumeIn, ctx: PExec) -> list[Any]:
    return svc.consume(ctx, order_id, item_id=data.item_id, quantity=data.quantity, lot_id=data.lot_id)


@router.post("/production/orders/{order_id}/backflush", response_model=list[ConsumptionOut], status_code=201)
def backflush(order_id: uuid.UUID, data: BackflushIn, ctx: PExec) -> list[Any]:
    return svc.consume_theoretical(ctx, order_id, data.output_quantity)


@router.post("/production/orders/{order_id}/outputs", response_model=OutputOut, status_code=201)
def output(order_id: uuid.UUID, data: OutputIn, ctx: PExec) -> Any:
    return svc.record_output(
        ctx,
        order_id,
        quantity=data.quantity,
        lot_number=data.lot_number,
        expiry_date=data.expiry_date,
        manufactured_at=data.manufactured_at,
    )


@router.post("/production/orders/{order_id}/losses", response_model=LossOut, status_code=201)
def loss(order_id: uuid.UUID, data: LossIn, ctx: PExec) -> Any:
    return svc.record_loss(ctx, order_id, data)


@router.put("/production/orders/{order_id}/operators", response_model=OperatorOut)
def operator(order_id: uuid.UUID, data: OperatorIn, ctx: PWrite) -> Any:
    return svc.assign_operator(ctx, order_id, data)


@router.put("/production/orders/{order_id}/times", response_model=OrderOut)
def times(order_id: uuid.UUID, data: TimesIn, ctx: PExec) -> OrderOut:
    return _order_out(ctx, svc.update_times(ctx, order_id, data))


@router.post("/production/orders/{order_id}/complete", response_model=OrderOut)
def complete(order_id: uuid.UUID, ctx: PExec) -> OrderOut:
    return _order_out(ctx, svc.complete_order(ctx, order_id))


@router.post("/production/orders/{order_id}/close", response_model=OrderOut)
def close(order_id: uuid.UUID, ctx: PClose) -> OrderOut:
    return _order_out(ctx, svc.close_order(ctx, order_id))


@router.post("/production/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: uuid.UUID, data: CancelIn, ctx: PWrite) -> OrderOut:
    return _order_out(ctx, svc.cancel_order(ctx, order_id, data.reason))
