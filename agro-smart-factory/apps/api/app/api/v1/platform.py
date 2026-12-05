"""Central (platform) administration: companies, subscriptions, users of any company."""

import uuid

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.core.context import DbSession, PlatformAdmin
from app.models.identity import Company, Subscription
from app.schemas.identity import (
    CompanyCreateIn,
    CompanyOut,
    CompanyUpdateIn,
    CompanyUserOut,
    SubscriptionIn,
    SubscriptionOut,
    SuspendIn,
    UserCreateIn,
)
from app.sectors.templates import SECTORS
from app.services import admin as svc
from app.services.common import audit

router = APIRouter(prefix="/platform", tags=["platform-admin"])


@router.get("/sectors")
def sectors(_: PlatformAdmin) -> list[dict[str, str]]:
    return [{"code": k, "label": v["label"], "description": v["description"]} for k, v in SECTORS.items()]


@router.get("/companies")
def list_companies(db: DbSession, _: PlatformAdmin) -> list[dict[str, object]]:
    stats = svc.company_stats(db)
    subs = {s.company_id: s for s in db.scalars(select(Subscription).order_by(Subscription.starts_at))}
    out = []
    for c in db.scalars(select(Company).where(Company.deleted_at.is_(None)).order_by(Company.name)):
        sub = subs.get(c.id)
        out.append(
            {
                **CompanyOut.model_validate(c).model_dump(),
                "active_users": stats.get(c.id, 0),
                "subscription": SubscriptionOut.model_validate(sub).model_dump() if sub else None,
            }
        )
    return out


@router.post("/companies", response_model=CompanyOut, status_code=201)
def create_company(data: CompanyCreateIn, request: Request, db: DbSession, admin: PlatformAdmin) -> Company:
    return svc.create_company(db, data, admin, request.client.host if request.client else None)


@router.get("/companies/{company_id}", response_model=CompanyOut)
def get_company(company_id: uuid.UUID, db: DbSession, _: PlatformAdmin) -> Company:
    return svc.get_company(db, company_id)


@router.patch("/companies/{company_id}", response_model=CompanyOut)
def update_company(company_id: uuid.UUID, data: CompanyUpdateIn, db: DbSession, admin: PlatformAdmin) -> Company:
    company = svc.get_company(db, company_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(company, k, v)
    audit(
        db,
        "company.updated",
        tenant_id=company.id,
        user_id=admin.id,
        entity_type="company",
        entity_id=company.id,
        details=data.model_dump(exclude_unset=True, mode="json"),
    )
    return company


@router.post("/companies/{company_id}/suspend", response_model=CompanyOut)
def suspend(company_id: uuid.UUID, data: SuspendIn, db: DbSession, admin: PlatformAdmin) -> Company:
    return svc.set_company_status(db, company_id, "suspended", data.reason, admin)


@router.post("/companies/{company_id}/activate", response_model=CompanyOut)
def activate(company_id: uuid.UUID, db: DbSession, admin: PlatformAdmin) -> Company:
    return svc.set_company_status(db, company_id, "active", None, admin)


@router.put("/companies/{company_id}/subscription", response_model=SubscriptionOut)
def set_subscription(company_id: uuid.UUID, data: SubscriptionIn, db: DbSession, admin: PlatformAdmin) -> Subscription:
    svc.get_company(db, company_id)
    sub = db.scalars(
        select(Subscription).where(Subscription.company_id == company_id).order_by(Subscription.starts_at.desc())
    ).first()
    if sub is None:
        sub = Subscription(company_id=company_id, **data.model_dump())
        db.add(sub)
    else:
        for k, v in data.model_dump().items():
            setattr(sub, k, v)
    db.flush()
    audit(
        db,
        "subscription.updated",
        tenant_id=company_id,
        user_id=admin.id,
        entity_type="subscription",
        entity_id=sub.id,
        details=data.model_dump(mode="json"),
    )
    return sub


@router.get("/companies/{company_id}/users", response_model=list[CompanyUserOut])
def company_users(company_id: uuid.UUID, db: DbSession, _: PlatformAdmin) -> list[dict[str, object]]:
    svc.get_company(db, company_id)
    return svc.list_company_users(db, company_id)


@router.post("/companies/{company_id}/users", response_model=CompanyUserOut, status_code=201)
def add_user(company_id: uuid.UUID, data: UserCreateIn, db: DbSession, admin: PlatformAdmin) -> dict[str, object]:
    svc.get_company(db, company_id)
    return svc.add_company_user(db, company_id, data, admin.id, allow_existing=True)
