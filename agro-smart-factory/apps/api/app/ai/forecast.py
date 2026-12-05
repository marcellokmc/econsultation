"""Forecasts and anomaly detection (pandas + scikit-learn).

Principle: no forecast without enough history. Every function returns `status="insufficient_data"`
with the required vs available history instead of inventing numbers.
"""

import math
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.context import TenantContext
from app.models.catalog import Item
from app.models.operations import EnergyReading, Invoice, InvoiceLine
from app.models.production import Recipe
from app.models.quality import HACCPMonitoringRecord
from app.models.stock import StockMovement
from app.services import analytics
from app.services import stock as stock_svc
from app.services.units import q4

OUTGOING = ("shipment", "production_consumption", "issue", "maintenance_consumption")


def _insufficient(required: int, available: int, unit: str, what: str) -> dict[str, Any]:
    return {
        "status": "insufficient_data",
        "required_history": required,
        "available_history": available,
        "history_unit": unit,
        "message": f"Historique insuffisant pour {what} : {available} {unit} disponible(s), "
        f"{required} requis. Aucune prévision n'est produite.",
    }


def _weekly_sales(ctx: TenantContext, item_id: uuid.UUID, weeks: int = 52) -> pd.Series:
    since = datetime.now(UTC).date() - timedelta(weeks=weeks)
    rows = ctx.db.execute(
        select(Invoice.issue_date, InvoiceLine.quantity)
        .join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id)
        .where(
            Invoice.tenant_id == ctx.tenant_id,
            Invoice.status != "cancelled",
            InvoiceLine.item_id == item_id,
            Invoice.issue_date >= since,
        )
    ).all()
    if not rows:
        return pd.Series(dtype=float)
    df = pd.DataFrame(rows, columns=["d", "q"])
    df["d"] = pd.to_datetime(df["d"])
    df["q"] = df["q"].astype(float)
    s = df.set_index("d")["q"].resample("W-MON", label="left", closed="left").sum()
    # Only COMPLETE weeks are used: the current week is partial and would bias the trend downwards.
    # Weeks without sales between the first sale and last week are real zeros.
    current_week = pd.Timestamp(datetime.now(UTC).date()).to_period("W-SUN").start_time
    s = s[s.index < current_week]
    if s.empty:
        return s
    idx = pd.date_range(s.index.min(), current_week - pd.Timedelta(weeks=1), freq="W-MON")
    return s.reindex(idx, fill_value=0.0)


def sales_forecast(ctx: TenantContext, item_id: uuid.UUID, horizon_days: int = 30) -> dict[str, Any]:
    item = ctx.db.get(Item, item_id)
    if item is None or item.tenant_id != ctx.tenant_id:
        return {"status": "not_found", "message": "Article introuvable"}
    min_points = get_settings().forecast_min_history_points
    s = _weekly_sales(ctx, item_id)
    if len(s) < min_points:
        out = _insufficient(min_points, len(s), "semaine(s)", f"prévoir les ventes de {item.name}")
        return {**out, "item": {"id": item.id, "code": item.code, "name": item.name}}
    y = s.to_numpy()
    x = np.arange(len(y)).reshape(-1, 1)
    horizon_weeks = max(1, math.ceil(horizon_days / 7))
    # back-test on the last 2 weeks to report an honest error
    holdout = 2
    bt = LinearRegression().fit(x[:-holdout], y[:-holdout])
    bt_pred = np.clip(bt.predict(x[-holdout:]), 0, None)
    mae = float(np.mean(np.abs(bt_pred - y[-holdout:])))
    model = LinearRegression().fit(x, y)
    fx = np.arange(len(y), len(y) + horizon_weeks).reshape(-1, 1)
    pred = np.clip(model.predict(fx), 0, None)
    start = s.index[-1] + pd.Timedelta(weeks=1)
    weekly = [
        {"week_start": (start + pd.Timedelta(weeks=i)).date(), "quantity": round(float(v), 2)}
        for i, v in enumerate(pred)
    ]
    total = float(pred.sum()) * horizon_days / (horizon_weeks * 7)
    mean = float(np.mean(y)) or 1.0
    return {
        "status": "ok",
        "kind": "sales",
        "method": "Régression linéaire sur ventes hebdomadaires facturées",
        "item": {"id": item.id, "code": item.code, "name": item.name, "unit": item.base_unit_code},
        "history_weeks": len(y),
        "history": [{"week_start": d.date(), "quantity": round(float(v), 2)} for d, v in s.items()],
        "horizon_days": horizon_days,
        "forecast": weekly,
        "total_forecast": round(total, 2),
        "trend_per_week": round(float(model.coef_[0]), 3),
        "backtest_mae": round(mae, 2),
        "backtest_error_pct": round(mae / mean * 100, 1),
        "confidence": "faible" if mae / mean > 0.5 else "moyenne" if mae / mean > 0.2 else "bonne",
        "disclaimer": "Prévision indicative : à confronter aux commandes connues et au jugement commercial.",
    }


def material_needs(ctx: TenantContext, horizon_days: int = 30) -> dict[str, Any]:
    """Explode the sales forecast of each finished product through its approved recipe."""
    products = list(ctx.db.scalars(select(Recipe).where(Recipe.tenant_id == ctx.tenant_id)))
    needs: dict[uuid.UUID, Decimal] = {}
    used, skipped = [], []
    for recipe in products:
        version = next((v for v in sorted(recipe.versions, key=lambda v: -v.version) if v.status == "approved"), None)
        if version is None:
            continue
        f = sales_forecast(ctx, recipe.product_item_id, horizon_days)
        if f["status"] != "ok":
            skipped.append({"product": recipe.product.name, "reason": f.get("message")})
            continue
        qty = Decimal(str(f["total_forecast"]))
        used.append({"product": recipe.product.name, "forecast_quantity": q4(qty), "recipe_version": version.version})
        factor = qty / version.batch_quantity
        for line in version.lines:
            gross = line.quantity_base * factor * (1 + line.loss_pct / 100)
            needs[line.item_id] = needs.get(line.item_id, Decimal("0")) + gross
    if not used:
        return {
            "status": "insufficient_data",
            "kind": "material_needs",
            "skipped": skipped,
            "message": "Aucun produit fini n'a assez d'historique de ventes pour calculer les besoins matières.",
        }
    stock = {r["item_id"]: r for r in stock_svc.item_stock_summary(ctx)}
    items = {i.id: i for i in ctx.db.scalars(select(Item).where(Item.id.in_(needs)))}
    rows = []
    for item_id, need in needs.items():
        avail = stock.get(item_id, {}).get("available", Decimal("0"))
        shortage = max(need - avail, Decimal("0"))
        rows.append(
            {
                "item_id": item_id,
                "code": items[item_id].code,
                "name": items[item_id].name,
                "unit": items[item_id].base_unit_code,
                "need": q4(need),
                "available": q4(avail),
                "shortage": q4(shortage),
                "to_order": q4(shortage),
            }
        )
    rows.sort(key=lambda r: -Decimal(str(r["shortage"])))
    return {
        "status": "ok",
        "kind": "material_needs",
        "horizon_days": horizon_days,
        "products": used,
        "skipped": skipped,
        "materials": rows,
        "method": "Prévision des ventes × nomenclature approuvée (pertes incluses) − stock libéré",
    }


def stock_cover(ctx: TenantContext, item_id: uuid.UUID | None = None, min_days: int = 30) -> dict[str, Any]:
    """Days of cover = released stock / average daily outgoing quantity over the last 90 days."""
    since = datetime.now(UTC) - timedelta(days=90)
    stmt = (
        select(StockMovement.item_id, func.min(StockMovement.occurred_at), func.sum(-StockMovement.quantity))
        .where(
            StockMovement.tenant_id == ctx.tenant_id,
            StockMovement.movement_type.in_(OUTGOING),
            StockMovement.occurred_at >= since,
        )
        .group_by(StockMovement.item_id)
    )
    if item_id:
        stmt = stmt.where(StockMovement.item_id == item_id)
    first_any = ctx.db.scalar(
        select(func.min(StockMovement.occurred_at)).where(StockMovement.tenant_id == ctx.tenant_id)
    )
    history_days = (datetime.now(UTC) - first_any).days if first_any else 0
    if history_days < min_days:
        return {**_insufficient(min_days, history_days, "jour(s)", "calculer la couverture de stock"), "kind": "stock"}
    stock = {r["item_id"]: r for r in stock_svc.item_stock_summary(ctx)}
    window = min(90, history_days)
    rows = []
    for iid, _first, out_qty in ctx.db.execute(stmt).all():
        daily = Decimal(out_qty or 0) / window
        s = stock.get(iid)
        if s is None or daily <= 0:
            continue
        cover = s["available"] / daily
        rows.append(
            {
                "item_id": iid,
                "code": s["item_code"],
                "name": s["item_name"],
                "unit": s["unit"],
                "available": q4(s["available"]),
                "avg_daily_use": q4(daily),
                "days_of_cover": float(q4(cover)),
                "stockout_date": (datetime.now(UTC).date() + timedelta(days=int(cover))) if cover < 3650 else None,
            }
        )
    rows.sort(key=lambda r: r["days_of_cover"])
    return {
        "status": "ok",
        "kind": "stock",
        "window_days": window,
        "items": rows,
        "method": "Stock libéré / consommation moyenne journalière (sorties des 90 derniers jours)",
    }


def _zscores(series: pd.Series) -> pd.Series:
    std = series.std(ddof=0)
    return (series - series.mean()) / std if std and std > 0 else series * 0


def anomalies(ctx: TenantContext, days: int = 90) -> dict[str, Any]:
    today = datetime.now(UTC).date()
    date_from = today - timedelta(days=days)
    out: list[dict[str, Any]] = []
    checked: list[str] = []
    if ctx.has("finance.read") or ctx.has("production.read"):
        checked.append("écarts matière des OF clôturés")
        for o in analytics.order_costs(ctx, date_from, today):
            if o["variance_pct"] is not None and abs(o["variance_pct"]) >= 10:
                out.append(
                    {
                        "type": "production_cost_variance",
                        "severity": "high" if abs(o["variance_pct"]) >= 20 else "medium",
                        "reference": o["number"],
                        "message": f"OF {o['number']} : écart de coût réel/théorique de {o['variance_pct']} %",
                        "value": o["variance_pct"],
                    }
                )
    if ctx.has("stock.read"):
        checked.append("consommations journalières atypiques (z-score > 3)")
        rows = ctx.db.execute(
            select(StockMovement.item_id, func.date(StockMovement.occurred_at), func.sum(-StockMovement.quantity))
            .where(
                StockMovement.tenant_id == ctx.tenant_id,
                StockMovement.movement_type.in_(OUTGOING),
                StockMovement.occurred_at >= analytics._start(date_from),
            )
            .group_by(StockMovement.item_id, func.date(StockMovement.occurred_at))
        ).all()
        if rows:
            df = pd.DataFrame(rows, columns=["item", "d", "q"])
            df["q"] = df["q"].astype(float)
            names = {i.id: i.name for i in ctx.db.scalars(select(Item).where(Item.id.in_(set(df["item"]))))}
            for item_id, g in df.groupby("item"):
                if len(g) < 14:
                    continue
                z = _zscores(g["q"])
                for (_, r), zv in zip(g.iterrows(), z, strict=True):
                    if zv > 3:
                        out.append(
                            {
                                "type": "consumption_spike",
                                "severity": "medium",
                                "reference": names[item_id],
                                "message": f"Consommation atypique de {names[item_id]} le {r['d']} "
                                f"({r['q']:.2f}, z={zv:.1f})",
                                "value": round(float(zv), 2),
                            }
                        )
    if ctx.has("quality.read"):
        checked.append("écarts HACCP répétés")
        n = ctx.db.scalar(
            select(func.count())
            .select_from(HACCPMonitoringRecord)
            .where(
                HACCPMonitoringRecord.tenant_id == ctx.tenant_id,
                HACCPMonitoringRecord.is_within_limits.is_(False),
                HACCPMonitoringRecord.measured_at >= analytics._start(date_from),
            )
        )
        if n and n >= 3:
            out.append(
                {
                    "type": "haccp_deviations",
                    "severity": "high",
                    "reference": "HACCP",
                    "message": f"{n} écarts HACCP sur {days} jours",
                    "value": n,
                }
            )
    if ctx.has("energy.read"):
        checked.append("pics de consommation énergétique (z-score > 2.5)")
        rows = ctx.db.execute(
            select(EnergyReading.resource_type, EnergyReading.period_start, EnergyReading.quantity).where(
                EnergyReading.tenant_id == ctx.tenant_id, EnergyReading.period_start >= date_from
            )
        ).all()
        if rows:
            df = pd.DataFrame(rows, columns=["r", "d", "q"])
            df["q"] = df["q"].astype(float)
            for res, g in df.groupby("r"):
                if len(g) < 6:
                    continue
                for (_, r), zv in zip(g.iterrows(), _zscores(g["q"]), strict=True):
                    if zv > 2.5:
                        out.append(
                            {
                                "type": "energy_spike",
                                "severity": "medium",
                                "reference": res,
                                "message": f"Relevé {res} du {r['d']} anormalement élevé ({r['q']:.0f})",
                                "value": round(float(zv), 2),
                            }
                        )
    rank = {"high": 0, "medium": 1, "low": 2}
    return {
        "period": {"from": date_from, "to": today},
        "checked": checked,
        "anomalies": sorted(out, key=lambda a: rank[a["severity"]]),
    }
