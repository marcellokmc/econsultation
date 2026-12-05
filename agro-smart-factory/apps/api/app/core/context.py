"""Request-scoped dependencies: DB session, authenticated user, server-validated tenant context."""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_sessionmaker, set_tenant
from app.core.errors import PermissionDenied, Unauthorized
from app.core.logging import tenant_id_var, user_id_var
from app.core.security import decode_access_token
from app.models.identity import Company, RolePermission, User, UserMembership

bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        set_tenant(session, None)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise Unauthorized("Authentification requise")
    payload = decode_access_token(creds.credentials)
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise Unauthorized("Jeton invalide") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Compte inactif ou inexistant")
    user_id_var.set(str(user.id))
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass
class TenantContext:
    """The ONLY trusted source of the active tenant for business code."""

    db: Session
    user: User
    company: Company
    membership: UserMembership
    permissions: frozenset[str] = field(default_factory=frozenset)
    ip_address: str | None = None

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.company.id

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def require(self, *permissions: str) -> None:
        missing = [p for p in permissions if p not in self.permissions]
        if missing:
            raise PermissionDenied("Permission insuffisante", {"missing": missing})


def load_permissions(db: Session, role_id: uuid.UUID) -> frozenset[str]:
    rows = db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == role_id))
    return frozenset(rows)


def resolve_membership(db: Session, user: User, requested_tenant: str | None) -> UserMembership:
    """Validate server-side that the user belongs to the requested (or default) company."""
    stmt = select(UserMembership).where(UserMembership.user_id == user.id, UserMembership.is_active.is_(True))
    if requested_tenant:
        try:
            tid = uuid.UUID(requested_tenant)
        except ValueError as exc:
            raise PermissionDenied("Entreprise invalide") from exc
        stmt = stmt.where(UserMembership.company_id == tid)
    elif user.default_company_id:
        stmt = stmt.order_by((UserMembership.company_id == user.default_company_id).desc())
    membership = db.scalars(stmt.limit(1)).first()
    if membership is None:
        raise PermissionDenied("Accès refusé à cette entreprise")
    company = membership.company
    if company.deleted_at is not None or company.status != "active":
        raise PermissionDenied("Entreprise suspendue ou inactive")
    return membership


def get_context(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    x_tenant_id: Annotated[str | None, Header(alias="X-Tenant-Id")] = None,
) -> TenantContext:
    membership = resolve_membership(db, user, x_tenant_id)
    set_tenant(db, membership.company_id)
    tenant_id_var.set(str(membership.company_id))
    return TenantContext(
        db=db,
        user=user,
        company=membership.company,
        membership=membership,
        permissions=load_permissions(db, membership.role_id),
        ip_address=request.client.host if request.client else None,
    )


Ctx = Annotated[TenantContext, Depends(get_context)]


def require(*permissions: str) -> Callable[[TenantContext], TenantContext]:
    """Dependency factory: `ctx: TenantContext = Depends(require("stock.write"))`."""

    def _dep(ctx: Ctx) -> TenantContext:
        ctx.require(*permissions)
        return ctx

    return _dep


def get_platform_admin(user: CurrentUser) -> User:
    if not user.is_platform_admin:
        raise PermissionDenied("Réservé à l'administration de la plateforme")
    return user


PlatformAdmin = Annotated[User, Depends(get_platform_admin)]
