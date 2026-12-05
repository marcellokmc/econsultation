"""Platform & company administration: bootstrap RBAC, companies (with sector templates), users, roles."""

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.context import TenantContext
from app.core.db import set_tenant
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.permissions import PERMISSIONS, SYSTEM_ROLES
from app.core.security import hash_password
from app.models.catalog import ItemCategory, Unit, Warehouse
from app.models.identity import (
    Company,
    Permission,
    Role,
    RolePermission,
    Site,
    Subscription,
    User,
    UserMembership,
)
from app.models.quality import HACCPPoint, QualityCheckpoint, QualityPlan
from app.sectors.templates import get_sector
from app.services.common import audit

DEFAULT_SETTINGS: dict[str, Any] = {
    "labor_rate_per_hour": 1500,  # XOF / hour (to be configured by the company)
    "energy_cost_per_kwh": 110,  # XOF / kWh
    "machine_rate_per_hour": 0,
    "overhead_rate_pct": 10,  # % applied on direct costs
    "default_tax_rate_pct": 18,  # TVA Burkina Faso
    "expiry_alert_days": 30,
}

PLAN_LIMITS = {"starter": (5, 1, 25000), "pro": (25, 3, 75000), "enterprise": (500, 50, 200000)}


def sync_permissions_and_roles(db: Session) -> None:
    """Idempotently upsert the permission catalog and system roles (tenant_id NULL)."""
    existing = {p.code: p for p in db.scalars(select(Permission))}
    for code, (module, desc) in PERMISSIONS.items():
        if code in existing:
            existing[code].module, existing[code].description = module, desc
        else:
            db.add(Permission(code=code, module=module, description=desc))
    db.flush()
    for code, (name, perms) in SYSTEM_ROLES.items():
        role = db.scalars(select(Role).where(Role.tenant_id.is_(None), Role.code == code)).first()
        if role is None:
            role = Role(code=code, name=name, is_system=True, tenant_id=None)
            db.add(role)
            db.flush()
        role.name = name
        wanted = set(perms)
        current = {rp.permission_code for rp in role.permissions}
        for rp in list(role.permissions):
            if rp.permission_code not in wanted:
                role.permissions.remove(rp)
        for p in sorted(wanted - current):
            role.permissions.append(RolePermission(role_id=role.id, permission_code=p))
    db.flush()


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "entreprise"
    return f"{slug}-{uuid.uuid4().hex[:6]}"


def get_role(db: Session, code: str, tenant_id: uuid.UUID | None) -> Role:
    role = db.scalars(
        select(Role)
        .where(Role.code == code, (Role.tenant_id.is_(None)) | (Role.tenant_id == tenant_id))
        .order_by(Role.tenant_id.is_(None))  # tenant role overrides system role of same code
    ).first()
    if role is None:
        raise ValidationFailed(f"Rôle inconnu : {code}")
    return role


def apply_sector_template(db: Session, company: Company) -> None:
    """Create units, categories, default warehouses and DRAFT HACCP points / quality plans."""
    tpl = get_sector(company.sector)
    tid = company.id
    for u in tpl["units"]:
        db.add(
            Unit(
                tenant_id=tid,
                code=u["code"],
                name=u["name"],
                dimension=u["dimension"],
                factor_to_base=u["factor_to_base"],
            )
        )
    for c in tpl["item_categories"]:
        db.add(ItemCategory(tenant_id=tid, name=c["name"], kind=c["kind"]))
    site = Site(tenant_id=tid, code="USINE", name="Site principal", kind="factory")
    db.add(site)
    db.flush()
    for code, name, kind in (
        ("MP", "Magasin matières premières", "raw"),
        ("PF", "Magasin produits finis", "finished"),
        ("QUA", "Zone quarantaine", "quarantine"),
    ):
        db.add(Warehouse(tenant_id=tid, site_id=site.id, code=code, name=name, kind=kind))
    for h in tpl["haccp_points"]:
        db.add(
            HACCPPoint(
                tenant_id=tid,
                status="draft",
                **{
                    k: h[k]
                    for k in (
                        "code",
                        "name",
                        "point_type",
                        "process_step",
                        "hazard_type",
                        "hazard_description",
                        "parameter",
                        "unit",
                        "critical_min",
                        "critical_max",
                        "target_value",
                        "monitoring_frequency",
                        "monitoring_method",
                        "corrective_action",
                        "verification_method",
                    )
                },
            )
        )
    for p in tpl["quality_plans"]:
        plan = QualityPlan(tenant_id=tid, code=p["code"], name=p["name"], stage=p["stage"], status="draft")
        for i, cp in enumerate(p["checkpoints"]):
            plan.checkpoints.append(
                QualityCheckpoint(
                    tenant_id=tid,
                    sort_order=i,
                    name=cp["name"],
                    value_type=cp["value_type"],
                    unit=cp.get("unit"),
                    min_value=cp.get("min_value"),
                    max_value=cp.get("max_value"),
                    expected_bool=cp.get("expected_bool"),
                    is_critical=cp.get("is_critical", False),
                )
            )
        db.add(plan)
    db.flush()


def create_company(db: Session, data: Any, actor: User, ip: str | None = None) -> Company:
    tpl = get_sector(data.sector)
    company = Company(
        name=data.name,
        legal_name=data.legal_name,
        slug=_slugify(data.name),
        sector=data.sector,
        country=data.country.upper(),
        currency=data.currency.upper(),
        tax_id=data.tax_id,
        address=data.address,
        phone=data.phone,
        email=data.email,
        settings={
            **DEFAULT_SETTINGS,
            "default_stock_strategy": tpl["default_stock_strategy"],
            "requires_quality_release_default": tpl["requires_quality_release_default"],
        },
    )
    db.add(company)
    db.flush()
    set_tenant(db, company.id)  # subsequent tenant rows pass RLS WITH CHECK
    apply_sector_template(db, company)
    max_users, max_sites, price = PLAN_LIMITS[data.plan]
    db.add(
        Subscription(
            company_id=company.id,
            plan=data.plan,
            status="trial",
            max_users=max_users,
            max_sites=max_sites,
            monthly_price=price,
        )
    )
    admin_role = get_role(db, "company_admin", None)
    email = data.admin_email.lower()
    user = db.scalars(select(User).where(User.email == email)).first()
    if user is None:
        user = User(
            email=email,
            full_name=data.admin_full_name,
            password_hash=hash_password(data.admin_password),
            default_company_id=company.id,
        )
        db.add(user)
        db.flush()
    db.add(UserMembership(user_id=user.id, company_id=company.id, role_id=admin_role.id))
    audit(
        db,
        "company.created",
        tenant_id=company.id,
        user_id=actor.id,
        entity_type="company",
        entity_id=company.id,
        details={"sector": company.sector, "plan": data.plan},
        ip_address=ip,
    )
    db.flush()
    set_tenant(db, None)
    return company


def get_company(db: Session, company_id: uuid.UUID) -> Company:
    company = db.get(Company, company_id)
    if company is None or company.deleted_at is not None:
        raise NotFound("Entreprise introuvable")
    return company


def set_company_status(db: Session, company_id: uuid.UUID, status: str, reason: str | None, actor: User) -> Company:
    company = get_company(db, company_id)
    company.status = status
    company.suspended_reason = reason if status == "suspended" else None
    audit(
        db,
        f"company.{'suspended' if status == 'suspended' else 'activated'}",
        tenant_id=company.id,
        user_id=actor.id,
        entity_type="company",
        entity_id=company.id,
        details={"reason": reason},
    )
    return company


def company_stats(db: Session) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(UserMembership.company_id, func.count())
        .where(UserMembership.is_active.is_(True))
        .group_by(UserMembership.company_id)
    ).all()
    return {cid: n for cid, n in rows}


# ------------------------------------------------------------- company-level user management


def _membership_out(m: UserMembership) -> dict[str, Any]:
    return {
        "user_id": m.user.id,
        "email": m.user.email,
        "full_name": m.user.full_name,
        "phone": m.user.phone,
        "role_code": m.role.code,
        "role_name": m.role.name,
        "site_id": m.site_id,
        "is_active": m.is_active and m.user.is_active,
        "last_login_at": m.user.last_login_at,
    }


def list_company_users(db: Session, company_id: uuid.UUID) -> list[dict[str, Any]]:
    ms = db.scalars(select(UserMembership).where(UserMembership.company_id == company_id)).unique().all()
    return sorted((_membership_out(m) for m in ms), key=lambda r: r["full_name"])


def _check_user_quota(db: Session, company_id: uuid.UUID) -> None:
    sub = db.scalars(
        select(Subscription).where(Subscription.company_id == company_id).order_by(Subscription.starts_at.desc())
    ).first()
    if sub is None:
        return
    count = (
        db.scalar(
            select(func.count())
            .select_from(UserMembership)
            .where(UserMembership.company_id == company_id, UserMembership.is_active.is_(True))
        )
        or 0
    )
    if count >= sub.max_users:
        raise Conflict(f"Quota d'utilisateurs atteint pour l'abonnement ({sub.max_users})")


def add_company_user(
    db: Session, company_id: uuid.UUID, data: Any, actor_id: uuid.UUID, *, allow_existing: bool = False
) -> dict[str, Any]:
    """Create a user in the company. Attaching an EXISTING account (multi-company user) is reserved to the
    platform administration: a company admin must not learn about, nor attach, accounts of other companies."""
    if data.role_code == "platform_admin":
        raise ValidationFailed("Rôle non attribuable")
    role = get_role(db, data.role_code, company_id)
    _check_user_quota(db, company_id)
    email = data.email.lower()
    user = db.scalars(select(User).where(User.email == email)).first()
    if user is None:
        user = User(
            email=email,
            full_name=data.full_name,
            phone=data.phone,
            password_hash=hash_password(data.password),
            default_company_id=company_id,
        )
        db.add(user)
        db.flush()
    elif not allow_existing:
        raise Conflict(
            "Adresse e-mail déjà utilisée : le rattachement d'un compte existant "
            "se fait par l'administration plateforme"
        )
    elif user.is_platform_admin:
        raise ValidationFailed("Un administrateur plateforme ne peut pas être rattaché à une entreprise")
    elif db.scalar(
        select(func.count())
        .select_from(UserMembership)
        .where(UserMembership.user_id == user.id, UserMembership.company_id == company_id)
    ):
        raise Conflict("Cet utilisateur est déjà membre de l'entreprise")
    if data.site_id is not None:
        _check_site(db, company_id, data.site_id)
    m = UserMembership(user_id=user.id, company_id=company_id, role_id=role.id, site_id=data.site_id)
    db.add(m)
    db.flush()
    db.refresh(m)
    audit(
        db,
        "users.added",
        tenant_id=company_id,
        user_id=actor_id,
        entity_type="user",
        entity_id=user.id,
        details={"role": role.code},
    )
    return _membership_out(m)


def _check_site(db: Session, company_id: uuid.UUID, site_id: uuid.UUID) -> None:
    site = db.get(Site, site_id)
    if site is None or site.tenant_id != company_id:
        raise ValidationFailed("Site invalide")


def update_company_user(
    db: Session, company_id: uuid.UUID, user_id: uuid.UUID, data: Any, actor_id: uuid.UUID
) -> dict[str, Any]:
    m = db.scalars(
        select(UserMembership).where(UserMembership.company_id == company_id, UserMembership.user_id == user_id)
    ).first()
    if m is None:
        raise NotFound("Utilisateur introuvable")
    if user_id == actor_id and (data.is_active is False or (data.role_code and data.role_code != m.role.code)):
        raise ValidationFailed("Vous ne pouvez pas modifier votre propre rôle ni vous désactiver")
    if data.role_code:
        m.role_id = get_role(db, data.role_code, company_id).id
    if data.site_id is not None:
        _check_site(db, company_id, data.site_id)
        m.site_id = data.site_id
    if data.is_active is not None:
        if data.is_active and not m.is_active:
            _check_user_quota(db, company_id)
        m.is_active = data.is_active
    # Profile fields are global to the user: only editable here if they belong to this company only.
    if data.full_name or data.phone is not None:
        memberships = (
            db.scalar(select(func.count()).select_from(UserMembership).where(UserMembership.user_id == user_id)) or 0
        )
        if memberships == 1:
            if data.full_name:
                m.user.full_name = data.full_name
            if data.phone is not None:
                m.user.phone = data.phone
    db.flush()
    db.refresh(m)
    audit(
        db,
        "users.updated",
        tenant_id=company_id,
        user_id=actor_id,
        entity_type="user",
        entity_id=user_id,
        details=data.model_dump(exclude_none=True),
    )
    return _membership_out(m)


def role_out(role: Role) -> dict[str, Any]:
    return {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "permissions": sorted(rp.permission_code for rp in role.permissions),
    }


def list_roles(db: Session, company_id: uuid.UUID) -> list[dict[str, Any]]:
    roles = db.scalars(
        select(Role)
        .where((Role.tenant_id.is_(None)) | (Role.tenant_id == company_id))
        .order_by(Role.is_system.desc(), Role.name)
    )
    return [role_out(r) for r in roles]


def upsert_custom_role(ctx: TenantContext, data: Any, role_id: uuid.UUID | None = None) -> dict[str, Any]:
    unknown = set(data.permissions) - set(PERMISSIONS)
    if unknown:
        raise ValidationFailed("Permissions inconnues", {"unknown": sorted(unknown)})
    db = ctx.db
    if role_id is None:
        if data.code in SYSTEM_ROLES:
            raise Conflict("Ce code est réservé à un rôle système")
        role = Role(tenant_id=ctx.tenant_id, code=data.code, name=data.name, description=data.description)
        db.add(role)
        db.flush()
    else:
        found = db.get(Role, role_id)
        if found is None or found.tenant_id != ctx.tenant_id:
            raise NotFound("Rôle introuvable (les rôles système ne sont pas modifiables)")
        role = found
        role.name, role.description = data.name, data.description
        db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
        db.flush()
        db.expire(role, ["permissions"])
    for p in sorted(set(data.permissions)):
        db.add(RolePermission(role_id=role.id, permission_code=p))
    db.flush()
    db.refresh(role)
    audit(
        db,
        "roles.saved",
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        entity_type="role",
        entity_id=role.id,
        details={"permissions": sorted(data.permissions)},
    )
    return role_out(role)


def update_settings(ctx: TenantContext, values: dict[str, Any]) -> Company:
    company = ctx.company
    company.settings = {**(company.settings or {}), **{k: v for k, v in values.items() if v is not None}}
    company.updated_at = datetime.now(UTC)
    audit(
        ctx.db,
        "company.settings_updated",
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        entity_type="company",
        entity_id=company.id,
        details=values,
    )
    return company
