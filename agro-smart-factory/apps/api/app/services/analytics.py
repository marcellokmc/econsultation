"""Cross-module read models: industrial costing (finance), dashboard, notifications, global search.

Finance here is *management* costing for the plant (cost price, margins). It is not statutory accounting.
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select, update

from app.core.context import TenantContext
from app.models.catalog import Customer, Item, Supplier
from app.models.operations import Invoice, InvoiceLine, MaintenanceOrder, Notification, SalesOrder
from app.models.production import ProductionOrder, ProductionRecord
from app.models.quality import HACCPMonitoringRecord, NonConformity, QualityCheck
from app.models.stock import StockLot, StockMovement
from app.services import production as prod_svc
from app.services import stock as stock_svc
from app.services.units import q4

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def m2(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Decimal("0.01"))


def _start(d: date) -> datetime:
    return datetime.combine(d, datetime.min.time(), UTC)


def _end(d: date) -> datetime:
    return _start(d + timedelta(days=1))


def _pct(num: Decimal, den: Decimal) -> float | None:
    return float(q4(num / den * HUNDRED)) if den else None


# ================================================================== finance


def _closed_orders(ctx: TenantContext, date_from: date, date_to: date) -> list[ProductionOrder]:
    return list(
        ctx.db.scalars(
            select(ProductionOrder)
            .where(
                ProductionOrder.tenant_id == ctx.tenant_id,
                ProductionOrder.status == "closed",
                ProductionOrder.closed_at >= _start(date_from),
                ProductionOrder.closed_at < _end(date_to),
            )
            .order_by(ProductionOrder.closed_at)
            .limit(1000)
        )
    )


def order_costs(ctx: TenantContext, date_from: date, date_to: date) -> list[dict[str, Any]]:
    out = []
    for o in _closed_orders(ctx, date_from, date_to):
        r = prod_svc.order_report(ctx, o)
        c = r["costs"]
        out.append(
            {
                "order_id": o.id,
                "number": o.number,
                "closed_at": o.closed_at,
                "product": r["product"],
                "planned_quantity": r["quantities"]["planned"],
                "produced_quantity": r["quantities"]["produced"],
                "materials": c["materials_actual"],
                "labor": c["labor"],
                "energy": c["energy"],
                "machine": c["machine"],
                "overhead": c["overhead"],
                "theoretical_total": c["theoretical_total_for_actual_output"],
                "actual_total": c["actual_total"],
                "variance": c["variance"],
                "variance_pct": _pct(c["variance"], c["theoretical_total_for_actual_output"]),
                "actual_unit_cost": c["actual_unit_cost"],
            }
        )
    return out


def _revenue(ctx: TenantContext, date_from: date, date_to: date) -> Decimal:
    total = ctx.db.scalar(
        select(func.coalesce(func.sum(Invoice.total_excl_tax), 0)).where(
            Invoice.tenant_id == ctx.tenant_id,
            Invoice.status != "cancelled",
            Invoice.issue_date >= date_from,
            Invoice.issue_date <= date_to,
        )
    )
    return Decimal(total or 0)


def finance_summary(ctx: TenantContext, date_from: date, date_to: date) -> dict[str, Any]:
    rows = order_costs(ctx, date_from, date_to)
    keys = ("materials", "labor", "energy", "machine", "overhead")
    sums = {k: sum((r[k] for r in rows), ZERO) for k in keys}
    maint = ctx.db.scalar(
        select(
            func.coalesce(
                func.sum(MaintenanceOrder.labor_cost + MaintenanceOrder.parts_cost + MaintenanceOrder.external_cost), 0
            )
        ).where(
            MaintenanceOrder.tenant_id == ctx.tenant_id,
            MaintenanceOrder.status == "done",
            MaintenanceOrder.completed_at >= _start(date_from),
            MaintenanceOrder.completed_at < _end(date_to),
        )
    )
    # Cost of goods sold = value of shipped quantities at the lot cost snapshotted on the movement.
    cogs = ctx.db.scalar(
        select(func.coalesce(func.sum(-StockMovement.quantity * StockMovement.unit_cost), 0)).where(
            StockMovement.tenant_id == ctx.tenant_id,
            StockMovement.movement_type == "shipment",
            StockMovement.occurred_at >= _start(date_from),
            StockMovement.occurred_at < _end(date_to),
        )
    )
    revenue = _revenue(ctx, date_from, date_to)
    cogs_d = Decimal(cogs or 0)
    margin = revenue - cogs_d
    return {
        "period": {"from": date_from, "to": date_to},
        **{k: m2(v) for k, v in sums.items()},
        "maintenance": m2(Decimal(maint or 0)),
        "production_total": m2(sum(sums.values(), ZERO)),
        "closed_orders": len(rows),
        "revenue": m2(revenue),
        "cost_of_goods_sold": m2(cogs_d),
        "gross_margin": m2(margin),
        "gross_margin_pct": _pct(margin, revenue),
        "currency": ctx.company.currency,
        "disclaimer": "Coûts industriels de gestion — ne remplace pas la comptabilité générale (SYSCOHADA).",
    }


def product_costs(ctx: TenantContext, date_from: date, date_to: date) -> list[dict[str, Any]]:
    agg: dict[uuid.UUID, dict[str, Any]] = {}
    for r in order_costs(ctx, date_from, date_to):
        p = r["product"]
        a = agg.setdefault(p["id"], {"product": p, "produced": ZERO, "theo": ZERO, "actual": ZERO})
        a["produced"] += r["produced_quantity"]
        a["theo"] += r["theoretical_total"]
        a["actual"] += r["actual_total"]
    sold = {
        row[0]: (Decimal(row[1]), Decimal(row[2]))
        for row in ctx.db.execute(
            select(InvoiceLine.item_id, func.sum(InvoiceLine.quantity), func.sum(InvoiceLine.line_total))
            .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
            .where(
                Invoice.tenant_id == ctx.tenant_id,
                Invoice.status != "cancelled",
                Invoice.issue_date >= date_from,
                Invoice.issue_date <= date_to,
            )
            .group_by(InvoiceLine.item_id)
        ).all()
    }
    items = {i.id: i for i in ctx.db.scalars(select(Item).where(Item.id.in_(agg)))} if agg else {}
    out = []
    for item_id, a in agg.items():
        produced = a["produced"]
        theo_u = q4(a["theo"] / produced) if produced else None
        act_u = q4(a["actual"] / produced) if produced else None
        qty_sold, amount = sold.get(item_id, (ZERO, ZERO))
        sale_price = q4(amount / qty_sold) if qty_sold else items[item_id].sale_price
        unit_margin = q4(sale_price - act_u) if sale_price is not None and act_u is not None else None
        out.append(
            {
                "item_id": item_id,
                "code": a["product"]["code"],
                "name": a["product"]["name"],
                "unit": a["product"]["unit"],
                "produced_quantity": q4(produced),
                "theoretical_unit_cost": theo_u,
                "actual_unit_cost": act_u,
                "variance_pct": _pct(act_u - theo_u, theo_u) if theo_u and act_u is not None else None,
                "sale_price": sale_price,
                "sale_price_source": "invoiced" if qty_sold else "list_price",
                "unit_margin": unit_margin,
                "margin_pct": _pct(unit_margin, sale_price) if unit_margin is not None and sale_price else None,
            }
        )
    return sorted(out, key=lambda r: r["code"])


# ================================================================== dashboard


def _daily(rows: list[tuple[date, Decimal]], date_from: date, date_to: date, key: str) -> list[dict[str, Any]]:
    acc: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for d, v in rows:
        acc[d] += Decimal(v or 0)
    days = (date_to - date_from).days + 1
    return [{"date": date_from + timedelta(days=i), key: q4(acc[date_from + timedelta(days=i)])} for i in range(days)]


def dashboard_summary(ctx: TenantContext, days: int, end: date | None = None) -> dict[str, Any]:
    """KPIs over [end - days + 1, end]. Stock figures are always the current snapshot."""
    today = end or datetime.now(UTC).date()
    date_from = today - timedelta(days=days - 1)
    since, until = _start(date_from), _end(today)
    t = ctx.tenant_id
    alerts: list[dict[str, Any]] = []
    out: dict[str, Any] = {"period": {"from": date_from, "to": today}, "currency": ctx.company.currency}

    if ctx.has("production.read"):
        open_n = ctx.db.scalar(
            select(func.count())
            .select_from(ProductionOrder)
            .where(ProductionOrder.tenant_id == t, ProductionOrder.status.in_(prod_svc.OPEN_STATUSES))
        )
        done = list(
            ctx.db.scalars(
                select(ProductionOrder).where(
                    ProductionOrder.tenant_id == t,
                    ProductionOrder.status.in_(("completed", "closed")),
                    ProductionOrder.actual_end >= since,
                    ProductionOrder.actual_end < until,
                )
            )
        )
        rec = ctx.db.execute(
            select(func.date(ProductionRecord.recorded_at), ProductionRecord.quantity).where(
                ProductionRecord.tenant_id == t,
                ProductionRecord.recorded_at >= since,
                ProductionRecord.recorded_at < until,
            )
        ).all()
        produced_by_order: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
        for oid, qty in (
            ctx.db.execute(
                select(ProductionRecord.production_order_id, ProductionRecord.quantity).where(
                    ProductionRecord.production_order_id.in_([o.id for o in done])
                )
            ).all()
            if done
            else []
        ):
            produced_by_order[oid] += qty
        yields = [produced_by_order[o.id] / o.planned_quantity * HUNDRED for o in done if o.planned_quantity]
        out["production"] = {
            "orders_open": open_n,
            "orders_completed": len(done),
            "produced_by_day": _daily([(r[0], r[1]) for r in rec], date_from, today, "quantity"),
            "avg_yield_pct": float(q4(sum(yields, ZERO) / len(yields))) if yields else None,
        }
    else:
        out["production"] = None

    if ctx.has("stock.read"):
        summary = stock_svc.item_stock_summary(ctx)
        low = [r for r in summary if r["below_min"]]
        expiring = stock_svc.expiring_lots(ctx, 30)
        quarantine = (
            ctx.db.scalar(
                select(func.count(func.distinct(StockLot.id)))
                .select_from(StockLot)
                .join(StockMovement, StockMovement.lot_id == StockLot.id)
                .where(StockLot.tenant_id == t, StockLot.quality_status == "quarantine")
                .group_by(StockLot.tenant_id)
                .having(func.sum(StockMovement.quantity) > 0)
            )
            or 0
        )
        out["stock"] = {
            "low_stock_count": len(low),
            "expiring_count": len(expiring),
            "stock_value": m2(sum((Decimal(r["value"]) for r in summary), ZERO)),
            "lots_in_quarantine": quarantine,
        }
        for r in low[:5]:
            alerts.append(
                {
                    "level": "warning",
                    "category": "stock",
                    "title": f"Stock bas : {r['item_name']}",
                    "message": f"Disponible {q4(r['available'])} {r['unit']} (min {r['min_stock']})",
                    "link": "/stock",
                }
            )
        for r in sorted(expiring, key=lambda x: x["days_left"])[:5]:
            alerts.append(
                {
                    "level": "critical" if r["expired"] else "warning",
                    "category": "expiry",
                    "title": f"Lot {r['lot_number']} {'périmé' if r['expired'] else 'proche péremption'}",
                    "message": f"DLC {r['expiry_date']} ({r['days_left']} j)",
                    "link": "/stock",
                }
            )
    else:
        out["stock"] = None

    if ctx.has("quality.read"):
        open_nc = list(
            ctx.db.scalars(select(NonConformity).where(NonConformity.tenant_id == t, NonConformity.status != "closed"))
        )
        checks = ctx.db.execute(
            select(QualityCheck.result, func.count())
            .where(QualityCheck.tenant_id == t, QualityCheck.performed_at >= since, QualityCheck.performed_at < until)
            .group_by(QualityCheck.result)
        ).all()
        cmap = {r: n for r, n in checks}
        total_checks = sum(cmap.values())
        deviations = ctx.db.scalar(
            select(func.count())
            .select_from(HACCPMonitoringRecord)
            .where(
                HACCPMonitoringRecord.tenant_id == t,
                HACCPMonitoringRecord.is_within_limits.is_(False),
                HACCPMonitoringRecord.measured_at >= since,
                HACCPMonitoringRecord.measured_at < until,
            )
        )
        critical = [n for n in open_nc if n.severity == "critical"]
        out["quality"] = {
            "open_nc": len(open_nc),
            "critical_nc": len(critical),
            "checks_pass_rate_pct": _pct(Decimal(cmap.get("pass", 0)), Decimal(total_checks)),
            "haccp_deviations": deviations,
        }
        for n in critical[:5]:
            alerts.append(
                {
                    "level": "critical",
                    "category": "quality",
                    "title": f"NC critique {n.number}",
                    "message": n.title,
                    "link": f"/quality/nc/{n.id}",
                }
            )
    else:
        out["quality"] = None

    if ctx.has("maintenance.read"):
        open_mo = ctx.db.scalar(
            select(func.count())
            .select_from(MaintenanceOrder)
            .where(
                MaintenanceOrder.tenant_id == t, MaintenanceOrder.status.in_(("requested", "planned", "in_progress"))
            )
        )
        downtime = ctx.db.scalar(
            select(func.coalesce(func.sum(MaintenanceOrder.downtime_minutes), 0)).where(
                MaintenanceOrder.tenant_id == t,
                MaintenanceOrder.requested_at >= since,
                MaintenanceOrder.requested_at < until,
            )
        )
        urgent = list(
            ctx.db.scalars(
                select(MaintenanceOrder)
                .where(
                    MaintenanceOrder.tenant_id == t,
                    MaintenanceOrder.priority == "urgent",
                    MaintenanceOrder.status.in_(("requested", "planned", "in_progress")),
                )
                .limit(5)
            )
        )
        out["maintenance"] = {"open_orders": open_mo, "downtime_minutes": int(downtime or 0)}
        for mo in urgent:
            alerts.append(
                {
                    "level": "critical",
                    "category": "maintenance",
                    "title": f"Intervention urgente {mo.number}",
                    "message": mo.title,
                    "link": "/maintenance",
                }
            )
    else:
        out["maintenance"] = None

    if ctx.has("sales.read"):
        inv = ctx.db.execute(
            select(Invoice.issue_date, Invoice.total_excl_tax).where(
                Invoice.tenant_id == t,
                Invoice.status != "cancelled",
                Invoice.issue_date >= date_from,
                Invoice.issue_date <= today,
            )
        ).all()
        open_so = ctx.db.scalar(
            select(func.count())
            .select_from(SalesOrder)
            .where(SalesOrder.tenant_id == t, SalesOrder.status.in_(("confirmed", "partially_shipped")))
        )
        by_day = _daily([(d, a) for d, a in inv], date_from, today, "amount")
        for row in by_day:
            row["amount"] = m2(row["amount"])
        out["sales"] = {
            "revenue": m2(sum((Decimal(a) for _, a in inv), ZERO)),
            "orders_open": open_so,
            "revenue_by_day": by_day,
        }
    else:
        out["sales"] = None

    rank = {"critical": 0, "warning": 1, "info": 2}
    out["alerts"] = sorted(alerts, key=lambda a: rank[a["level"]])
    return out


# ================================================================== notifications


def refresh_notifications(ctx: TenantContext) -> int:
    """Generate deduplicated broadcast alerts from the current state. Returns the number created."""
    candidates: list[dict[str, Any]] = []
    today = datetime.now(UTC).date().isoformat()
    for r in stock_svc.reorder_needs(ctx):
        candidates.append(
            {
                "category": "stock",
                "level": "warning",
                "required_permission": "stock.read",
                "title": f"Stock bas : {r['item_name']}",
                "message": f"Disponible {q4(r['available'])} {r['unit']}, minimum {r['min_stock']}. "
                f"Réappro. suggéré : {r['suggested_quantity']} {r['unit']}.",
                "link": "/stock",
                "dedup_key": f"low:{r['item_id']}:{today}",
            }
        )
    for r in stock_svc.expiring_lots(ctx, 30):
        candidates.append(
            {
                "category": "expiry",
                "level": "critical" if r["expired"] else "warning",
                "required_permission": "stock.read",
                "title": f"Lot {r['lot_number']} {'périmé' if r['expired'] else 'proche de la DLC'}",
                "message": f"DLC {r['expiry_date']} — {r['days_left']} jour(s).",
                "link": "/stock",
                "dedup_key": f"exp:{r['lot_id']}:{'x' if r['expired'] else 's'}",
            }
        )
    for mo in ctx.db.scalars(
        select(MaintenanceOrder).where(
            MaintenanceOrder.tenant_id == ctx.tenant_id,
            MaintenanceOrder.status.in_(("requested", "planned")),
            MaintenanceOrder.planned_for.is_not(None),
            MaintenanceOrder.planned_for < datetime.now(UTC).date(),
        )
    ):
        candidates.append(
            {
                "category": "maintenance",
                "level": "warning",
                "required_permission": "maintenance.read",
                "title": f"Intervention en retard {mo.number}",
                "message": mo.title,
                "link": "/maintenance",
                "dedup_key": f"mo-late:{mo.id}",
            }
        )
    for nc in ctx.db.scalars(
        select(NonConformity).where(
            NonConformity.tenant_id == ctx.tenant_id,
            NonConformity.status != "closed",
            NonConformity.severity.in_(("major", "critical")),
        )
    ):
        candidates.append(
            {
                "category": "quality",
                "level": "critical" if nc.severity == "critical" else "warning",
                "required_permission": "quality.read",
                "title": f"Non-conformité {nc.number}",
                "message": nc.title,
                "link": f"/quality/nc/{nc.id}",
                "dedup_key": f"nc:{nc.id}",
            }
        )
    if not candidates:
        return 0
    existing = set(
        ctx.db.scalars(
            select(Notification.dedup_key).where(
                Notification.tenant_id == ctx.tenant_id,
                Notification.dedup_key.in_([c["dedup_key"] for c in candidates]),
            )
        )
    )
    created = 0
    for c in candidates:
        if c["dedup_key"] in existing:
            continue
        existing.add(c["dedup_key"])
        ctx.db.add(Notification(tenant_id=ctx.tenant_id, **c))
        created += 1
    ctx.db.flush()
    return created


def visible_filter(ctx: TenantContext) -> Any:
    perms = list(ctx.permissions)
    return (
        Notification.tenant_id == ctx.tenant_id,
        or_(Notification.user_id.is_(None), Notification.user_id == ctx.user_id),
        or_(Notification.required_permission.is_(None), Notification.required_permission.in_(perms)),
    )


def list_notifications(ctx: TenantContext, unread: bool, limit: int = 100) -> list[Notification]:
    stmt = select(Notification).where(*visible_filter(ctx))
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    return list(ctx.db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit)))


def mark_all_read(ctx: TenantContext) -> int:
    res = ctx.db.execute(
        update(Notification)
        .where(*visible_filter(ctx), Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    return int(res.rowcount or 0)  # type: ignore[attr-defined]


# ================================================================== search


def global_search(ctx: TenantContext, q: str, limit: int = 8) -> list[dict[str, Any]]:
    like = f"%{q.strip().lower()}%"
    t = ctx.tenant_id
    out: list[dict[str, Any]] = []
    if ctx.has("catalog.read"):
        for i in ctx.db.scalars(
            select(Item)
            .where(Item.tenant_id == t, or_(func.lower(Item.code).like(like), func.lower(Item.name).like(like)))
            .limit(limit)
        ):
            out.append(
                {"type": "item", "id": i.id, "label": i.name, "sublabel": i.code, "link": f"/catalog/items/{i.id}"}
            )
        for s in ctx.db.scalars(
            select(Supplier)
            .where(
                Supplier.tenant_id == t, or_(func.lower(Supplier.code).like(like), func.lower(Supplier.name).like(like))
            )
            .limit(limit)
        ):
            out.append(
                {"type": "supplier", "id": s.id, "label": s.name, "sublabel": s.code, "link": "/catalog/suppliers"}
            )
    if ctx.has("stock.read") or ctx.has("traceability.read"):
        for lot in ctx.db.scalars(
            select(StockLot)
            .where(
                StockLot.tenant_id == t,
                or_(func.lower(StockLot.lot_number).like(like), func.lower(StockLot.supplier_lot_number).like(like)),
            )
            .limit(limit)
        ):
            out.append(
                {
                    "type": "lot",
                    "id": lot.id,
                    "label": lot.lot_number,
                    "sublabel": lot.quality_status,
                    "link": f"/traceability?lot={lot.id}",
                }
            )
    if ctx.has("production.read"):
        for o in ctx.db.scalars(
            select(ProductionOrder)
            .where(ProductionOrder.tenant_id == t, func.lower(ProductionOrder.number).like(like))
            .limit(limit)
        ):
            out.append(
                {
                    "type": "production_order",
                    "id": o.id,
                    "label": o.number,
                    "sublabel": o.status,
                    "link": f"/production/{o.id}",
                }
            )
    if ctx.has("sales.read"):
        for c in ctx.db.scalars(
            select(Customer)
            .where(
                Customer.tenant_id == t, or_(func.lower(Customer.code).like(like), func.lower(Customer.name).like(like))
            )
            .limit(limit)
        ):
            out.append(
                {"type": "customer", "id": c.id, "label": c.name, "sublabel": c.code, "link": "/sales/customers"}
            )
    if ctx.has("quality.read"):
        for n in ctx.db.scalars(
            select(NonConformity)
            .where(
                NonConformity.tenant_id == t,
                or_(func.lower(NonConformity.number).like(like), func.lower(NonConformity.title).like(like)),
            )
            .limit(limit)
        ):
            out.append(
                {
                    "type": "non_conformity",
                    "id": n.id,
                    "label": n.number,
                    "sublabel": n.title,
                    "link": f"/quality/nc/{n.id}",
                }
            )
    return out
