"""Master data: units, categories, items, suppliers, customers, warehouses."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.core.context import TenantContext, require
from app.core.errors import Conflict, ValidationFailed
from app.models.catalog import Customer, Item, ItemCategory, ItemUnitConversion, Supplier, Unit, Warehouse
from app.models.identity import Site
from app.schemas.catalog import (
    CategoryIn,
    CategoryOut,
    CustomerIn,
    CustomerOut,
    DensityIn,
    ItemConversionIn,
    ItemConversionOut,
    ItemIn,
    ItemOut,
    ItemUpdateIn,
    SupplierIn,
    SupplierOut,
    UnitIn,
    UnitOut,
    WarehouseIn,
    WarehouseOut,
)
from app.schemas.common import Message, Page
from app.services.common import audit_ctx, check_member, get_owned, paginate

router = APIRouter(prefix="/catalog", tags=["catalog"])
Read = Annotated[TenantContext, Depends(require("catalog.read"))]
Write = Annotated[TenantContext, Depends(require("catalog.write"))]
SitesManage = Annotated[TenantContext, Depends(require("sites.manage"))]


def _search(stmt: Any, model: Any, q: str | None) -> Any:
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(model.name).like(like), func.lower(model.code).like(like)))
    return stmt


# ------------------------------------------------------------------ units


@router.get("/units", response_model=list[UnitOut])
def list_units(ctx: Read) -> list[Unit]:
    return list(
        ctx.db.scalars(
            select(Unit).where(Unit.tenant_id == ctx.tenant_id).order_by(Unit.dimension, Unit.factor_to_base)
        )
    )


@router.post("/units", response_model=UnitOut, status_code=201)
def create_unit(data: UnitIn, ctx: Write) -> Unit:
    unit = Unit(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(unit)
    ctx.db.flush()
    return unit


# ------------------------------------------------------------------ categories


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(ctx: Read) -> list[ItemCategory]:
    return list(
        ctx.db.scalars(select(ItemCategory).where(ItemCategory.tenant_id == ctx.tenant_id).order_by(ItemCategory.name))
    )


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(data: CategoryIn, ctx: Write) -> ItemCategory:
    cat = ItemCategory(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(cat)
    ctx.db.flush()
    return cat


# ------------------------------------------------------------------ items


@router.get("/items", response_model=Page[ItemOut])
def list_items(
    ctx: Read,
    q: str | None = None,
    kind: str | None = None,
    category_id: uuid.UUID | None = None,
    active: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(Item).where(Item.tenant_id == ctx.tenant_id, Item.deleted_at.is_(None)).order_by(Item.code)
    stmt = _search(stmt, Item, q)
    if kind:
        stmt = stmt.where(Item.kind.in_(kind.split(",")))
    if category_id:
        stmt = stmt.where(Item.category_id == category_id)
    if active is not None:
        stmt = stmt.where(Item.is_active.is_(active))
    return paginate(ctx.db, stmt, page, page_size)


@router.post("/items", response_model=ItemOut, status_code=201)
def create_item(data: ItemIn, ctx: Write) -> Item:
    get_owned(ctx, Unit, data.base_unit_id, "Unité")
    if data.category_id:
        get_owned(ctx, ItemCategory, data.category_id, "Catégorie")
    values = data.model_dump()
    settings = ctx.company.settings or {}
    if values["stock_strategy"] is None:
        values["stock_strategy"] = settings.get("default_stock_strategy", "FEFO")
    if values["requires_quality_release"] is None:
        values["requires_quality_release"] = data.kind in ("finished_product", "semi_finished") and bool(
            settings.get("requires_quality_release_default", False)
        )
    item = Item(tenant_id=ctx.tenant_id, **values)
    ctx.db.add(item)
    ctx.db.flush()
    ctx.db.refresh(item)
    return item


@router.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: uuid.UUID, ctx: Read) -> Item:
    return get_owned(ctx, Item, item_id, "Article")


@router.patch("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: uuid.UUID, data: ItemUpdateIn, ctx: Write) -> Item:
    item = get_owned(ctx, Item, item_id, "Article")
    changes = data.model_dump(exclude_unset=True)
    if changes.get("category_id"):
        get_owned(ctx, ItemCategory, changes["category_id"], "Catégorie")
    release_change = "requires_quality_release" in changes and changes["requires_quality_release"] != (
        item.requires_quality_release
    )
    if release_change and not changes["requires_quality_release"]:
        # Disabling human release would let every new lot be created "released": quality managers only.
        ctx.require("quality.manage")
    for k, v in changes.items():
        setattr(item, k, v)
    if release_change:
        audit_ctx(ctx, "catalog.quality_release_changed", "item", item.id, requires=changes["requires_quality_release"])
    if "standard_cost" in changes:
        audit_ctx(ctx, "catalog.standard_cost_changed", "item", item.id, standard_cost=changes["standard_cost"])
    ctx.db.flush()
    return item


@router.delete("/items/{item_id}", response_model=Message)
def delete_item(item_id: uuid.UUID, ctx: Write) -> Message:
    """Soft delete only; history (lots, movements, recipes) is preserved."""
    item = get_owned(ctx, Item, item_id, "Article")
    item.deleted_at = datetime.now(UTC)
    item.is_active = False
    audit_ctx(ctx, "catalog.item_deleted", "item", item.id, code=item.code)
    return Message(message="Article archivé")


@router.put("/items/{item_id}/density", response_model=ItemOut)
def validate_density(
    item_id: uuid.UUID, data: DensityIn, ctx: Annotated[TenantContext, Depends(require("quality.manage"))]
) -> Item:
    """Validated density enables mass↔volume conversions for this item (quality manager only)."""
    item = get_owned(ctx, Item, item_id, "Article")
    item.density_kg_per_l = data.density_kg_per_l
    item.density_validated_by = ctx.user_id
    item.density_validated_at = datetime.now(UTC)
    audit_ctx(ctx, "catalog.density_validated", "item", item.id, density=data.density_kg_per_l)
    return item


@router.get("/items/{item_id}/conversions", response_model=list[ItemConversionOut])
def list_conversions(item_id: uuid.UUID, ctx: Read) -> list[ItemUnitConversion]:
    get_owned(ctx, Item, item_id, "Article")
    return list(ctx.db.scalars(select(ItemUnitConversion).where(ItemUnitConversion.item_id == item_id)))


@router.post("/items/{item_id}/conversions", response_model=ItemConversionOut, status_code=201)
def add_conversion(item_id: uuid.UUID, data: ItemConversionIn, ctx: Write) -> ItemUnitConversion:
    item = get_owned(ctx, Item, item_id, "Article")
    unit = get_owned(ctx, Unit, data.unit_id, "Unité")
    if unit.id == item.base_unit_id:
        raise ValidationFailed("L'unité de base n'a pas besoin de conversion")
    conv = ItemUnitConversion(tenant_id=ctx.tenant_id, item_id=item.id, unit_id=unit.id, factor=data.factor)
    ctx.db.add(conv)
    ctx.db.flush()
    return conv


# ------------------------------------------------------------------ suppliers / customers


def _crud_list(ctx: TenantContext, model: Any, q: str | None, page: int, page_size: int) -> dict[str, Any]:
    stmt = select(model).where(model.tenant_id == ctx.tenant_id, model.deleted_at.is_(None)).order_by(model.name)
    return paginate(ctx.db, _search(stmt, model, q), page, page_size)


@router.get("/suppliers", response_model=Page[SupplierOut])
def list_suppliers(
    ctx: Read, q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)
) -> dict[str, Any]:
    return _crud_list(ctx, Supplier, q, page, page_size)


@router.post("/suppliers", response_model=SupplierOut, status_code=201)
def create_supplier(data: SupplierIn, ctx: Write) -> Supplier:
    s = Supplier(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(s)
    ctx.db.flush()
    return s


@router.get("/suppliers/{supplier_id}", response_model=SupplierOut)
def get_supplier(supplier_id: uuid.UUID, ctx: Read) -> Supplier:
    return get_owned(ctx, Supplier, supplier_id, "Fournisseur")


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(supplier_id: uuid.UUID, data: SupplierIn, ctx: Write) -> Supplier:
    s = get_owned(ctx, Supplier, supplier_id, "Fournisseur")
    for k, v in data.model_dump().items():
        setattr(s, k, v)
    return s


@router.delete("/suppliers/{supplier_id}", response_model=Message)
def delete_supplier(supplier_id: uuid.UUID, ctx: Write) -> Message:
    s = get_owned(ctx, Supplier, supplier_id, "Fournisseur")
    s.deleted_at = datetime.now(UTC)
    return Message(message="Fournisseur archivé")


@router.get("/customers", response_model=Page[CustomerOut])
def list_customers(
    ctx: Annotated[TenantContext, Depends(require("catalog.read"))],
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    return _crud_list(ctx, Customer, q, page, page_size)


CustomerWrite = Annotated[TenantContext, Depends(require("sales.write"))]


@router.post("/customers", response_model=CustomerOut, status_code=201)
def create_customer(data: CustomerIn, ctx: CustomerWrite) -> Customer:
    check_member(ctx, data.sales_rep_user_id)
    c = Customer(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(c)
    ctx.db.flush()
    return c


@router.get("/customers/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: uuid.UUID, ctx: Read) -> Customer:
    return get_owned(ctx, Customer, customer_id, "Client")


@router.put("/customers/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: uuid.UUID, data: CustomerIn, ctx: CustomerWrite) -> Customer:
    c = get_owned(ctx, Customer, customer_id, "Client")
    check_member(ctx, data.sales_rep_user_id)
    for k, v in data.model_dump().items():
        setattr(c, k, v)
    return c


@router.delete("/customers/{customer_id}", response_model=Message)
def delete_customer(customer_id: uuid.UUID, ctx: CustomerWrite) -> Message:
    c = get_owned(ctx, Customer, customer_id, "Client")
    c.deleted_at = datetime.now(UTC)
    return Message(message="Client archivé")


# ------------------------------------------------------------------ warehouses


@router.get("/warehouses", response_model=list[WarehouseOut])
def list_warehouses(ctx: Annotated[TenantContext, Depends(require())]) -> list[Warehouse]:
    return list(ctx.db.scalars(select(Warehouse).where(Warehouse.tenant_id == ctx.tenant_id).order_by(Warehouse.code)))


@router.post("/warehouses", response_model=WarehouseOut, status_code=201)
def create_warehouse(data: WarehouseIn, ctx: SitesManage) -> Warehouse:
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")
    exists = ctx.db.scalar(
        select(func.count())
        .select_from(Warehouse)
        .where(Warehouse.tenant_id == ctx.tenant_id, Warehouse.code == data.code)
    )
    if exists:
        raise Conflict("Code d'entrepôt déjà utilisé")
    w = Warehouse(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(w)
    ctx.db.flush()
    return w


@router.put("/warehouses/{warehouse_id}", response_model=WarehouseOut)
def update_warehouse(warehouse_id: uuid.UUID, data: WarehouseIn, ctx: SitesManage) -> Warehouse:
    w = get_owned(ctx, Warehouse, warehouse_id, "Entrepôt")
    if data.site_id:
        get_owned(ctx, Site, data.site_id, "Site")
    for k, v in data.model_dump().items():
        setattr(w, k, v)
    return w
