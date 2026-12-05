from fastapi import APIRouter, Header, Request
from sqlalchemy import select

from app.core.config import get_settings
from app.core.context import CurrentUser, DbSession, load_permissions, resolve_membership
from app.core.errors import PermissionDenied
from app.models.identity import UserMembership
from app.schemas.common import Message
from app.schemas.identity import ChangePasswordIn, LoginIn, MeOut, RefreshIn, TokenOut
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(access: str, refresh: str) -> TokenOut:
    return TokenOut(access_token=access, refresh_token=refresh, expires_in=get_settings().access_token_minutes * 60)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: DbSession) -> TokenOut:
    ip = request.client.host if request.client else None
    access, refresh = svc.login(db, data.email, data.password, ip, request.headers.get("user-agent"))
    return _tokens(access, refresh)


@router.post("/refresh", response_model=TokenOut)
def refresh(data: RefreshIn, request: Request, db: DbSession) -> TokenOut:
    access, refresh_ = svc.refresh(db, data.refresh_token, request.headers.get("user-agent"))
    return _tokens(access, refresh_)


@router.post("/logout", response_model=Message)
def logout(data: RefreshIn, db: DbSession) -> Message:
    svc.logout(db, data.refresh_token)
    return Message(message="Déconnecté")


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser, db: DbSession, x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id")) -> MeOut:
    memberships = (
        db.scalars(select(UserMembership).where(UserMembership.user_id == user.id, UserMembership.is_active.is_(True)))
        .unique()
        .all()
    )
    out = MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_platform_admin=user.is_platform_admin,
        locale=user.locale,
        memberships=[
            {
                "company_id": m.company_id,
                "company_name": m.company.name,
                "company_sector": m.company.sector,
                "company_status": m.company.status,
                "role_code": m.role.code,
                "role_name": m.role.name,
            }
            for m in memberships
            if m.company.deleted_at is None
        ],
    )
    if memberships:
        try:
            m = resolve_membership(db, user, x_tenant_id)
        except PermissionDenied:
            if x_tenant_id:
                raise
            return out
        out.active_company_id = m.company_id
        out.active_company_name = m.company.name
        out.active_company_sector = m.company.sector
        out.currency = m.company.currency
        out.permissions = sorted(load_permissions(db, m.role_id))
    return out


@router.post("/change-password", response_model=Message)
def change_password(data: ChangePasswordIn, user: CurrentUser, db: DbSession) -> Message:
    svc.change_password(db, user, data.current_password, data.new_password)
    return Message(message="Mot de passe modifié. Reconnectez-vous sur vos autres appareils.")
