"""AGRO AI COPILOT tools: typed, READ-ONLY, permission-filtered.

The assistant can only call the functions declared here. There is no free SQL and no write tool:
the assistant never modifies industrial data and never releases a lot.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.ai import forecast
from app.core.context import TenantContext
from app.models.catalog import Item
from app.models.production import ProductionOrder
from app.models.quality import NonConformity
from app.models.stock import StockLot
from app.services import analytics
from app.services import operations as ops_svc
from app.services import stock as stock_svc
from app.services import traceability as trace_svc


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


class DaysArgs(Args):
    days: int = Field(30, ge=1, le=366, description="Période d'analyse en jours, jusqu'à aujourd'hui")


class SearchArgs(Args):
    search: str | None = Field(None, max_length=100, description="Filtre sur code ou nom d'article")


class ExpiryArgs(Args):
    within_days: int = Field(30, ge=0, le=365, description="Horizon en jours avant la date limite")


class OrdersArgs(Args):
    status: Literal["open", "completed", "closed", "all"] = "open"
    limit: int = Field(20, ge=1, le=100)


class OrderNumberArgs(Args):
    number: str = Field(min_length=3, max_length=40, description="Numéro d'OF, ex. OF-2026-00012")


class LotArgs(Args):
    lot_number: str = Field(min_length=1, max_length=60, description="Numéro de lot (interne ou fournisseur)")
    direction: Literal["backward", "forward", "recall"] = "backward"


class ItemForecastArgs(Args):
    item_code: str = Field(min_length=1, max_length=40, description="Code article")
    horizon_days: int = Field(30, ge=7, le=180)


class HorizonArgs(Args):
    horizon_days: int = Field(30, ge=7, le=180)


@dataclass(frozen=True)
class Tool:
    name: str
    label: str
    description: str
    permissions: tuple[str, ...]  # any one of them grants access
    args: type[Args]
    run: Callable[[TenantContext, Any], Any]

    def allowed(self, ctx: TenantContext) -> bool:
        return any(ctx.has(p) for p in self.permissions)

    def json_schema(self) -> dict[str, Any]:
        schema = self.args.model_json_schema()
        schema.pop("title", None)
        schema["additionalProperties"] = False
        schema.setdefault("properties", {})
        return schema


def _period(days: int) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    return today - timedelta(days=days - 1), today


def _item_by_code(ctx: TenantContext, code: str) -> Item | None:
    return ctx.db.scalars(
        select(Item).where(Item.tenant_id == ctx.tenant_id, func.lower(Item.code) == code.strip().lower())
    ).first()


def _stock_summary(ctx: TenantContext, a: SearchArgs) -> Any:
    rows = stock_svc.item_stock_summary(ctx, search=a.search)
    return {"items": rows[:50], "count": len(rows), "truncated": len(rows) > 50}


def _orders(ctx: TenantContext, a: OrdersArgs) -> Any:
    stmt = select(ProductionOrder).where(ProductionOrder.tenant_id == ctx.tenant_id)
    if a.status == "open":
        stmt = stmt.where(ProductionOrder.status.in_(("draft", "planned", "released", "in_progress")))
    elif a.status != "all":
        stmt = stmt.where(ProductionOrder.status == a.status)
    rows = ctx.db.scalars(stmt.order_by(ProductionOrder.created_at.desc()).limit(a.limit))
    return [
        {
            "number": o.number,
            "product": o.product.name,
            "planned_quantity": o.planned_quantity,
            "unit": o.product.base_unit_code,
            "status": o.status,
            "planned_start": o.planned_start,
            "actual_end": o.actual_end,
        }
        for o in rows
    ]


def _order_report(ctx: TenantContext, a: OrderNumberArgs) -> Any:
    from app.services import production as prod_svc

    o = ctx.db.scalars(
        select(ProductionOrder).where(
            ProductionOrder.tenant_id == ctx.tenant_id, func.upper(ProductionOrder.number) == a.number.upper()
        )
    ).first()
    if o is None:
        return {"error": f"OF {a.number} introuvable"}
    report = prod_svc.order_report(ctx, o)
    if not ctx.has("finance.read"):
        report.pop("costs", None)
        for m in report.get("materials", []):
            m.pop("theoretical_cost", None)
            m.pop("actual_cost", None)
    return report


def _open_nc(ctx: TenantContext, _a: NoArgs) -> Any:
    rows = ctx.db.scalars(
        select(NonConformity)
        .where(NonConformity.tenant_id == ctx.tenant_id, NonConformity.status != "closed")
        .order_by(NonConformity.detected_at.desc())
        .limit(50)
    )
    return [
        {
            "number": n.number,
            "severity": n.severity,
            "title": n.title,
            "status": n.status,
            "source": n.source,
            "detected_at": n.detected_at,
        }
        for n in rows
    ]


def _lot(ctx: TenantContext, a: LotArgs) -> Any:
    lot = ctx.db.scalars(
        select(StockLot).where(
            StockLot.tenant_id == ctx.tenant_id,
            (func.lower(StockLot.lot_number) == a.lot_number.lower())
            | (func.lower(StockLot.supplier_lot_number) == a.lot_number.lower()),
        )
    ).first()
    if lot is None:
        return {"error": f"Lot {a.lot_number} introuvable"}
    if a.direction == "forward":
        return trace_svc.forward(ctx, lot.id)
    if a.direction == "recall":
        return trace_svc.recall_simulation(ctx, lot.id)
    return trace_svc.backward(ctx, lot.id)


def _sales(ctx: TenantContext, a: DaysArgs) -> Any:
    from app.services import sales as sales_svc

    return sales_svc.analytics(ctx, *_period(a.days))


def _sales_forecast(ctx: TenantContext, a: ItemForecastArgs) -> Any:
    item = _item_by_code(ctx, a.item_code)
    if item is None:
        return {"error": f"Article {a.item_code} introuvable"}
    return forecast.sales_forecast(ctx, item.id, a.horizon_days)


TOOLS: tuple[Tool, ...] = (
    Tool(
        "get_dashboard",
        "Tableau de bord",
        "Indicateurs clés de l'usine (production, stock, qualité, maintenance, "
        "ventes) et alertes actives sur la période.",
        ("dashboard.read",),
        DaysArgs,
        lambda c, a: analytics.dashboard_summary(c, a.days),
    ),
    Tool(
        "get_stock_summary",
        "État des stocks",
        "Stock par article : disponible (libéré), quarantaine, bloqué, valeur, indicateur sous le minimum.",
        ("stock.read",),
        SearchArgs,
        _stock_summary,
    ),
    Tool(
        "get_expiring_lots",
        "Lots proches de la DLC",
        "Lots en stock dont la date limite arrive dans l'horizon donné (inclut les lots périmés).",
        ("stock.read",),
        ExpiryArgs,
        lambda c, a: stock_svc.expiring_lots(c, a.within_days),
    ),
    Tool(
        "get_reorder_needs",
        "Besoins de réapprovisionnement",
        "Articles sous le stock minimum avec quantité de réapprovisionnement suggérée.",
        ("stock.read",),
        NoArgs,
        lambda c, a: stock_svc.reorder_needs(c),
    ),
    Tool(
        "list_production_orders",
        "Ordres de fabrication",
        "Liste des ordres de fabrication par statut.",
        ("production.read",),
        OrdersArgs,
        _orders,
    ),
    Tool(
        "get_production_order_report",
        "Rapport d'OF",
        "Rapport détaillé d'un OF : matières théoriques vs réelles, rendement, pertes, temps et (si autorisé) coûts.",
        ("production.read",),
        OrderNumberArgs,
        _order_report,
    ),
    Tool(
        "list_open_nonconformities",
        "Non-conformités ouvertes",
        "Non-conformités qualité non clôturées.",
        ("quality.read",),
        NoArgs,
        _open_nc,
    ),
    Tool(
        "trace_lot",
        "Traçabilité lot",
        "Traçabilité d'un lot : amont (origine), aval (destinations) ou simulation de rappel.",
        ("traceability.read",),
        LotArgs,
        _lot,
    ),
    Tool(
        "get_sales_analytics",
        "Analyse des ventes",
        "Ventes facturées HT par produit, client et mois.",
        ("sales.read",),
        DaysArgs,
        _sales,
    ),
    Tool(
        "get_finance_summary",
        "Coûts et marge",
        "Coûts industriels de production (matières, main-d'œuvre, énergie, "
        "frais), coût des ventes et marge brute. Coûts de gestion, pas de comptabilité générale.",
        ("finance.read",),
        DaysArgs,
        lambda c, a: analytics.finance_summary(c, *_period(a.days)),
    ),
    Tool(
        "get_product_costs",
        "Coût de revient par produit",
        "Coût de revient théorique et réel par produit, prix de vente et marge unitaire.",
        ("finance.read",),
        DaysArgs,
        lambda c, a: analytics.product_costs(c, *_period(a.days)),
    ),
    Tool(
        "get_maintenance_kpis",
        "Indicateurs maintenance",
        "Par machine : pannes, arrêts, MTBF, MTTR, disponibilité, coût.",
        ("maintenance.read",),
        DaysArgs,
        lambda c, a: ops_svc.maintenance_kpis(c, max(a.days, 7)),
    ),
    Tool(
        "get_energy_indicators",
        "Énergie et déchets",
        "Consommations par ressource, intensité par unité produite, déchets et taux de valorisation.",
        ("energy.read",),
        DaysArgs,
        lambda c, a: ops_svc.energy_indicators(c, *_period(a.days)),
    ),
    Tool(
        "forecast_sales",
        "Prévision des ventes",
        "Prévision des ventes d'un article (exige un historique minimum, sinon renvoie insufficient_data).",
        ("sales.read",),
        ItemForecastArgs,
        _sales_forecast,
    ),
    Tool(
        "forecast_material_needs",
        "Besoins matières prévisionnels",
        "Besoins matières déduits de la prévision des ventes et des recettes approuvées, comparés au stock.",
        ("stock.read",),
        HorizonArgs,
        lambda c, a: forecast.material_needs(c, a.horizon_days),
    ),
    Tool(
        "get_stock_cover",
        "Couverture de stock",
        "Jours de couverture et date de rupture estimée par article.",
        ("stock.read",),
        NoArgs,
        lambda c, a: forecast.stock_cover(c),
    ),
    Tool(
        "detect_anomalies",
        "Détection d'anomalies",
        "Écarts de coût d'OF, consommations atypiques, écarts HACCP, pics d'énergie.",
        ("dashboard.read",),
        DaysArgs,
        lambda c, a: forecast.anomalies(c, a.days),
    ),
)
BY_NAME = {t.name: t for t in TOOLS}


def available_tools(ctx: TenantContext) -> list[Tool]:
    return [t for t in TOOLS if t.allowed(ctx)]


def _default(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, UUID):
        return str(o)
    raise TypeError(type(o).__name__)


def to_jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=_default))


class ToolDenied(Exception):
    pass


def execute(ctx: TenantContext, name: str, raw_args: dict[str, Any] | None) -> Any:
    """Validate and run one tool. Raises ToolDenied for unknown or unauthorized tools."""
    tool = BY_NAME.get(name)
    if tool is None or not tool.allowed(ctx):
        raise ToolDenied(name)
    args = tool.args.model_validate(raw_args or {})
    nested = ctx.db.begin_nested()  # read-only by design; the savepoint is always rolled back
    try:
        return to_jsonable(tool.run(ctx, args))
    finally:
        nested.rollback()


def json_text(value: Any, limit: int = 60_000) -> str:
    """Serialize a tool result for the model, bounded in size."""
    text = json.dumps(to_jsonable(value), ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + '…"(tronqué)"'
