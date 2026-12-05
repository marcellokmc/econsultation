"""Company-level administration (scoped to the server-validated active tenant)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.context import TenantContext, require
from app.models.identity import AuditLog, Company, Permission, Site, Subscription
from app.schemas.common import Page
from app.schemas.identity import (
    AuditLogOut,
    CompanyOut,
    CompanySettingsIn,
    CompanyUpdateIn,
    CompanyUserOut,
    PermissionOut,
    RoleIn,
    RoleOut,
    SiteIn,
    SiteOut,
    SubscriptionOut,
    UserCreateIn,
    UserUpdateIn,
)
from app.services import admin as svc
from app.services.common import audit_ctx, get_owned, paginate

router = APIRouter(prefix="/company", tags=["company-admin"])

Manage = Annotated[TenantContext, Depends(require("company.manage"))]
Users = Annotated[TenantContext, Depends(require("users.manage"))]
Sites = Annotated[TenantContext, Depends(require("sites.manage"))]
AnyMember = Annotated[TenantContext, Depends(require())]


@router.get("", response_model=CompanyOut)
def get_company(ctx: AnyMember) -> Company:
    return ctx.company


@router.patch("", response_model=CompanyOut)
def update_company(data: CompanyUpdateIn, ctx: Manage) -> Company:
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(ctx.company, k, v)
    audit_ctx(ctx, "company.updated", "company", ctx.tenant_id)
    return ctx.company


@router.put("/settings", response_model=CompanyOut)
def update_settings(data: CompanySettingsIn, ctx: Manage) -> Company:
    return svc.update_settings(ctx, data.model_dump(exclude_none=True))


@router.get("/subscription", response_model=SubscriptionOut | None)
def subscription(ctx: Manage) -> Subscription | None:
    return ctx.db.scalars(select(Subscription).where(Subscription.company_id == ctx.tenant_id)
                          .order_by(Subscription.starts_at.desc())).first()


@router.get("/users", response_model=list[CompanyUserOut])
def list_users(ctx: Users) -> list[dict[str, object]]:
    return svc.list_company_users(ctx.db, ctx.tenant_id)


@router.post("/users", response_model=CompanyUserOut, status_code=201)
def add_user(data: UserCreateIn, ctx: Users) -> dict[str, object]:
    return svc.add_company_user(ctx.db, ctx.tenant_id, data, ctx.user_id)


@router.patch("/users/{user_id}", response_model=CompanyUserOut)
def update_user(user_id: uuid.UUID, data: UserUpdateIn, ctx: Users) -> dict[str, object]:
    return svc.update_company_user(ctx.db, ctx.tenant_id, user_id, data, ctx.user_id)


@router.get("/roles", response_model=list[RoleOut])
def list_roles(ctx: Users) -> list[dict[str, object]]:
    return svc.list_roles(ctx.db, ctx.tenant_id)


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(ctx: Users) -> list[Permission]:
    return list(ctx.db.scalars(select(Permission).order_by(Permission.module, Permission.code)))


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(data: RoleIn, ctx: Users) -> dict[str, object]:
    return svc.upsert_custom_role(ctx, data)


@router.put("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: uuid.UUID, data: RoleIn, ctx: Users) -> dict[str, object]:
    return svc.upsert_custom_role(ctx, data, role_id)


@router.get("/sites", response_model=list[SiteOut])
def list_sites(ctx: AnyMember) -> list[Site]:
    return list(ctx.db.scalars(select(Site).where(Site.tenant_id == ctx.tenant_id).order_by(Site.code)))


@router.post("/sites", response_model=SiteOut, status_code=201)
def create_site(data: SiteIn, ctx: Sites) -> Site:
    site = Site(tenant_id=ctx.tenant_id, **data.model_dump())
    ctx.db.add(site)
    ctx.db.flush()
    audit_ctx(ctx, "sites.created", "site", site.id, code=site.code)
    return site


@router.put("/sites/{site_id}", response_model=SiteOut)
def update_site(site_id: uuid.UUID, data: SiteIn, ctx: Sites) -> Site:
    site = get_owned(ctx, Site, site_id, "Site")
    for k, v in data.model_dump().items():
        setattr(site, k, v)
    return site


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def audit_logs(
    ctx: Annotated[TenantContext, Depends(require("audit.read"))],
    action: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, object]:
    stmt = select(AuditLog).where(AuditLog.tenant_id == ctx.tenant_id).order_by(AuditLog.created_at.desc())
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    return paginate(ctx.db, stmt, page, page_size)
