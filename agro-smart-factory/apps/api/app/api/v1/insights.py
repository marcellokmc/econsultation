"""Dashboard, industrial costing, reports, notifications and global search."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select

from app.core.context import TenantContext, get_context, require
from app.core.errors import NotFound
from app.models.operations import Notification
from app.schemas.common import Out
from app.services import analytics, reports
from app.services.common import audit_ctx

router = APIRouter(tags=["insights"])
Fin = Annotated[TenantContext, Depends(require("finance.read"))]
AnyUser = Annotated[TenantContext, Depends(get_context)]


def _period(date_from: date | None, date_to: date | None, default_days: int = 30) -> tuple[date, date]:
    end = date_to or datetime.now(UTC).date()
    return date_from or end - timedelta(days=default_days - 1), end


@router.get("/dashboard/summary")
def dashboard(
    ctx: Annotated[TenantContext, Depends(require("dashboard.read"))], days: int = Query(30, ge=1, le=366)
) -> dict[str, Any]:
    return analytics.dashboard_summary(ctx, days)


@router.get("/finance/summary")
def finance_summary(ctx: Fin, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    return analytics.finance_summary(ctx, *_period(date_from, date_to))


@router.get("/finance/product-costs")
def product_costs(ctx: Fin, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    return analytics.product_costs(ctx, *_period(date_from, date_to))


@router.get("/finance/order-costs")
def order_costs(ctx: Fin, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    return analytics.order_costs(ctx, *_period(date_from, date_to))


@router.get("/reports/{kind}", response_model=None)
def report(
    kind: reports.ReportType,
    ctx: Annotated[TenantContext, Depends(require("reports.read"))],
    date_from: date | None = None,
    date_to: date | None = None,
    format: Literal["json", "xlsx", "pdf"] = "json",
) -> dict[str, Any] | Response:
    d_from, d_to = reports.default_period(kind)
    if date_to:
        d_to = date_to
        d_from = date_from or d_to - (reports.default_period(kind)[1] - reports.default_period(kind)[0])
    elif date_from:
        d_from = date_from
    data = reports.build(ctx, kind, d_from, d_to)
    audit_ctx(
        ctx, "report.generated", "report", None, kind=kind, format=format, date_from=str(d_from), date_to=str(d_to)
    )
    if format == "json":
        return data
    name = f"rapport-{kind}-{d_from}-{d_to}"
    if format == "xlsx":
        return Response(
            reports.to_xlsx(data),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
        )
    return Response(
        reports.to_pdf(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )


class NotificationOut(Out):
    id: uuid.UUID
    category: str
    level: str
    title: str
    message: str
    link: str | None
    read_at: datetime | None
    created_at: datetime


class CountOut(BaseModel):
    count: int


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(ctx: AnyUser, unread: bool = False) -> list[Notification]:
    return analytics.list_notifications(ctx, unread)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def read_one(notification_id: uuid.UUID, ctx: AnyUser) -> Notification:
    n = ctx.db.scalars(
        select(Notification).where(*analytics.visible_filter(ctx), Notification.id == notification_id)
    ).first()
    if n is None:
        raise NotFound("Notification introuvable")
    n.read_at = n.read_at or datetime.now(UTC)
    return n


@router.post("/notifications/read-all", response_model=CountOut)
def read_all(ctx: AnyUser) -> dict[str, int]:
    return {"count": analytics.mark_all_read(ctx)}


@router.post("/notifications/refresh", response_model=CountOut)
def refresh(ctx: Annotated[TenantContext, Depends(require("dashboard.read"))]) -> dict[str, int]:
    return {"count": analytics.refresh_notifications(ctx)}


@router.get("/search")
def search(ctx: AnyUser, q: str = Query(min_length=2, max_length=100)) -> list[dict[str, Any]]:
    return analytics.global_search(ctx, q)
