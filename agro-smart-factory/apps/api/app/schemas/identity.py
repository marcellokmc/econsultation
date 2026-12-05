"""Auth, companies, users, roles, subscriptions."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import EmailStr, Field

from app.schemas.common import In, Out

SectorCode = Literal[
    "spices", "cereals", "dairy", "beverages", "fruits_vegetables", "packaged_food", "edible_oils"
]


class LoginIn(In):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)


class RefreshIn(In):
    refresh_token: str = Field(min_length=20, max_length=200)


class TokenOut(Out):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class ChangePasswordIn(In):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class MembershipOut(Out):
    company_id: uuid.UUID
    company_name: str
    company_sector: str
    company_status: str
    role_code: str
    role_name: str


class MeOut(Out):
    id: uuid.UUID
    email: str
    full_name: str
    is_platform_admin: bool
    locale: str
    memberships: list[MembershipOut]
    active_company_id: uuid.UUID | None = None
    active_company_name: str | None = None
    active_company_sector: str | None = None
    currency: str | None = None
    permissions: list[str] = []


class CompanyCreateIn(In):
    name: str = Field(min_length=2, max_length=200)
    legal_name: str | None = None
    sector: SectorCode
    country: str = Field(default="BF", min_length=2, max_length=2)
    currency: str = Field(default="XOF", min_length=3, max_length=3)
    tax_id: str | None = None
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    plan: Literal["starter", "pro", "enterprise"] = "starter"
    admin_email: EmailStr
    admin_full_name: str = Field(min_length=2, max_length=200)
    admin_password: str = Field(min_length=10, max_length=200)


class CompanyUpdateIn(In):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    legal_name: str | None = None
    tax_id: str | None = None
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)


class CompanySettingsIn(In):
    labor_rate_per_hour: float | None = Field(default=None, ge=0)
    energy_cost_per_kwh: float | None = Field(default=None, ge=0)
    overhead_rate_pct: float | None = Field(default=None, ge=0, le=500)
    machine_rate_per_hour: float | None = Field(default=None, ge=0)
    default_tax_rate_pct: float | None = Field(default=None, ge=0, le=100)
    expiry_alert_days: int | None = Field(default=None, ge=1, le=365)


class CompanyOut(Out):
    id: uuid.UUID
    name: str
    legal_name: str | None
    slug: str
    sector: str
    country: str
    currency: str
    tax_id: str | None
    address: str | None
    phone: str | None
    email: str | None
    status: str
    suspended_reason: str | None
    settings: dict[str, Any]
    created_at: datetime


class SuspendIn(In):
    reason: str = Field(min_length=3, max_length=500)


class SubscriptionIn(In):
    plan: Literal["starter", "pro", "enterprise"]
    status: Literal["trial", "active", "past_due", "cancelled"]
    ends_at: datetime | None = None
    max_users: int = Field(ge=1, le=10000)
    max_sites: int = Field(ge=1, le=1000)
    monthly_price: int = Field(ge=0)
    notes: str | None = None


class SubscriptionOut(Out):
    id: uuid.UUID
    company_id: uuid.UUID
    plan: str
    status: str
    starts_at: datetime
    ends_at: datetime | None
    max_users: int
    max_sites: int
    monthly_price: int
    notes: str | None


class UserCreateIn(In):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = None
    password: str = Field(min_length=10, max_length=200)
    role_code: str
    site_id: uuid.UUID | None = None


class UserUpdateIn(In):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = None
    role_code: str | None = None
    site_id: uuid.UUID | None = None
    is_active: bool | None = None


class CompanyUserOut(Out):
    user_id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role_code: str
    role_name: str
    site_id: uuid.UUID | None
    is_active: bool
    last_login_at: datetime | None


class RoleIn(In):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{2,59}$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    permissions: list[str]


class RoleOut(Out):
    id: uuid.UUID
    code: str
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]


class PermissionOut(Out):
    code: str
    module: str
    description: str


class SiteIn(In):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    kind: Literal["factory", "warehouse", "office"] = "factory"
    address: str | None = None
    is_active: bool = True


class SiteOut(Out):
    id: uuid.UUID
    code: str
    name: str
    kind: str
    address: str | None
    is_active: bool


class AuditLogOut(Out):
    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: datetime
