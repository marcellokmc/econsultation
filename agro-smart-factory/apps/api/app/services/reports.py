"""Report builder: one JSON structure rendered as JSON, Excel (openpyxl) or PDF (reportlab).

Each section is only included if the user holds the matching read permission.
"""

import io
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select

from app.core.context import TenantContext
from app.core.errors import ValidationFailed
from app.models.operations import MaintenanceOrder
from app.models.quality import NonConformity
from app.services import analytics
from app.services import operations as ops_svc
from app.services import stock as stock_svc

ReportType = Literal["daily", "weekly", "monthly", "production", "quality", "stock", "maintenance", "management"]
TITLES = {
    "daily": "Rapport journalier",
    "weekly": "Rapport hebdomadaire",
    "monthly": "Rapport mensuel",
    "production": "Rapport de production",
    "quality": "Rapport qualité",
    "stock": "Rapport de stock",
    "maintenance": "Rapport de maintenance",
    "management": "Rapport de direction",
}
SECTIONS: dict[str, tuple[str, ...]] = {
    "daily": ("production", "stock", "quality", "maintenance", "sales"),
    "weekly": ("production", "stock", "quality", "maintenance", "sales", "finance"),
    "monthly": ("production", "stock", "quality", "maintenance", "sales", "finance", "energy"),
    "production": ("production", "orders"),
    "quality": ("quality", "nc"),
    "stock": ("stock", "expiring", "reorder"),
    "maintenance": ("maintenance", "machines"),
    "management": ("finance", "products", "production", "quality", "sales", "energy"),
}
PERM = {
    "production": "production.read",
    "orders": "finance.read",
    "stock": "stock.read",
    "expiring": "stock.read",
    "reorder": "stock.read",
    "quality": "quality.read",
    "nc": "quality.read",
    "maintenance": "maintenance.read",
    "machines": "maintenance.read",
    "sales": "sales.read",
    "finance": "finance.read",
    "products": "finance.read",
    "energy": "energy.read",
}


def default_period(kind: str) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    days = {"daily": 1, "weekly": 7}.get(kind, 30)
    return today - timedelta(days=days - 1), today


def _kpi(label: str, value: Any, unit: str = "") -> dict[str, Any]:
    return {"label": label, "value": value, "unit": unit}


def _table(columns: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    return {"columns": columns, "rows": rows}


def build(ctx: TenantContext, kind: str, date_from: date, date_to: date) -> dict[str, Any]:
    if kind not in TITLES:
        raise ValidationFailed("Type de rapport inconnu", details={"allowed": list(TITLES)})
    if date_to < date_from:
        raise ValidationFailed("La date de fin précède la date de début")
    if (date_to - date_from).days > 366:
        raise ValidationFailed("Période limitée à 366 jours")
    cur = ctx.company.currency
    days = (date_to - date_from).days + 1
    dash = analytics.dashboard_summary(ctx, days, date_to)
    sections: list[dict[str, Any]] = []
    for s in SECTIONS[kind]:
        if not ctx.has(PERM[s]):
            continue
        if s == "production" and dash and dash["production"]:
            p = dash["production"]
            sections.append(
                {
                    "title": "Production",
                    "kpis": [
                        _kpi("OF ouverts", p["orders_open"]),
                        _kpi("OF terminés", p["orders_completed"]),
                        _kpi("Rendement moyen", p["avg_yield_pct"], "%"),
                    ],
                    "table": _table(
                        ["Date", "Quantité produite"], [[r["date"], r["quantity"]] for r in p["produced_by_day"]]
                    ),
                }
            )
        elif s == "orders":
            rows = analytics.order_costs(ctx, date_from, date_to)
            sections.append(
                {
                    "title": "Ordres de fabrication clôturés",
                    "kpis": [_kpi("OF clôturés", len(rows))],
                    "table": _table(
                        ["OF", "Produit", "Produit (qté)", "Coût théorique", "Coût réel", "Écart %", "Coût unitaire"],
                        [
                            [
                                r["number"],
                                r["product"]["name"],
                                r["produced_quantity"],
                                r["theoretical_total"],
                                r["actual_total"],
                                r["variance_pct"],
                                r["actual_unit_cost"],
                            ]
                            for r in rows
                        ],
                    ),
                }
            )
        elif s == "stock" and dash and dash["stock"]:
            st = dash["stock"]
            sections.append(
                {
                    "title": "Stock",
                    "kpis": [
                        _kpi("Valeur du stock", st["stock_value"], cur),
                        _kpi("Articles sous le minimum", st["low_stock_count"]),
                        _kpi("Lots proches DLC (30 j)", st["expiring_count"]),
                        _kpi("Lots en quarantaine", st["lots_in_quarantine"]),
                    ],
                    "table": None,
                }
            )
        elif s == "stock":
            summary = stock_svc.item_stock_summary(ctx)
            sections.append(
                {
                    "title": "Stock (état actuel)",
                    "kpis": [],
                    "table": _table(
                        ["Code", "Article", "Unité", "Disponible", "Quarantaine", "Valeur"],
                        [
                            [r["item_code"], r["item_name"], r["unit"], r["available"], r["quarantine"], r["value"]]
                            for r in summary
                        ],
                    ),
                }
            )
        elif s == "expiring":
            rows = stock_svc.expiring_lots(ctx, 30)
            sections.append(
                {
                    "title": "Lots proches de la péremption",
                    "kpis": [],
                    "table": _table(
                        ["Lot", "Article", "Quantité", "DLC", "Jours restants"],
                        [
                            [r["lot_number"], r["item_name"], r["quantity"], r["expiry_date"], r["days_left"]]
                            for r in rows
                        ],
                    ),
                }
            )
        elif s == "reorder":
            rows = stock_svc.reorder_needs(ctx)
            sections.append(
                {
                    "title": "Besoins de réapprovisionnement",
                    "kpis": [],
                    "table": _table(
                        ["Code", "Article", "Disponible", "Minimum", "Suggéré"],
                        [
                            [r["item_code"], r["item_name"], r["available"], r["min_stock"], r["suggested_quantity"]]
                            for r in rows
                        ],
                    ),
                }
            )
        elif s == "quality" and dash and dash["quality"]:
            q = dash["quality"]
            sections.append(
                {
                    "title": "Qualité",
                    "kpis": [
                        _kpi("NC ouvertes", q["open_nc"]),
                        _kpi("NC critiques", q["critical_nc"]),
                        _kpi("Taux de conformité contrôles", q["checks_pass_rate_pct"], "%"),
                        _kpi("Écarts HACCP", q["haccp_deviations"]),
                    ],
                    "table": None,
                }
            )
        elif s == "nc":
            ncs = list(
                ctx.db.scalars(
                    select(NonConformity)
                    .where(
                        NonConformity.tenant_id == ctx.tenant_id,
                        NonConformity.detected_at >= analytics._start(date_from),
                        NonConformity.detected_at < analytics._end(date_to),
                    )
                    .order_by(NonConformity.detected_at)
                )
            )
            sections.append(
                {
                    "title": "Non-conformités de la période",
                    "kpis": [_kpi("Total", len(ncs))],
                    "table": _table(
                        ["N°", "Gravité", "Titre", "Statut", "Détectée le"],
                        [[n.number, n.severity, n.title, n.status, n.detected_at.date()] for n in ncs],
                    ),
                }
            )
        elif s == "maintenance" and dash and dash["maintenance"]:
            m = dash["maintenance"]
            sections.append(
                {
                    "title": "Maintenance",
                    "kpis": [
                        _kpi("Interventions ouvertes", m["open_orders"]),
                        _kpi("Arrêts", m["downtime_minutes"], "min"),
                    ],
                    "table": None,
                }
            )
        elif s == "maintenance":
            done = list(
                ctx.db.scalars(
                    select(MaintenanceOrder).where(
                        MaintenanceOrder.tenant_id == ctx.tenant_id,
                        MaintenanceOrder.status == "done",
                        MaintenanceOrder.completed_at >= analytics._start(date_from),
                        MaintenanceOrder.completed_at < analytics._end(date_to),
                    )
                )
            )
            sections.append(
                {
                    "title": "Interventions réalisées",
                    "kpis": [_kpi("Total", len(done))],
                    "table": _table(
                        ["N°", "Type", "Titre", "Arrêt (min)"],
                        [[o.number, o.order_type, o.title, o.downtime_minutes] for o in done],
                    ),
                }
            )
        elif s == "machines":
            rows = ops_svc.maintenance_kpis(ctx, max(days, 7))
            sections.append(
                {
                    "title": "Indicateurs machines",
                    "kpis": [],
                    "table": _table(
                        ["Code", "Machine", "Pannes", "Arrêt (min)", "MTBF (h)", "MTTR (h)", "Disponibilité %", "Coût"],
                        [
                            [
                                r["code"],
                                r["name"],
                                r["failures"],
                                r["downtime_minutes"],
                                r["mtbf_hours"],
                                r["mttr_hours"],
                                r["availability_pct"],
                                r["total_cost"],
                            ]
                            for r in rows
                        ],
                    ),
                }
            )
        elif s == "sales" and dash and dash["sales"]:
            sa = dash["sales"]
            sections.append(
                {
                    "title": "Ventes",
                    "kpis": [
                        _kpi("Chiffre d'affaires HT", sa["revenue"], cur),
                        _kpi("Commandes ouvertes", sa["orders_open"]),
                    ],
                    "table": None,
                }
            )
        elif s == "finance":
            f = analytics.finance_summary(ctx, date_from, date_to)
            sections.append(
                {
                    "title": "Coûts industriels et marge",
                    "kpis": [
                        _kpi("Coût de production", f["production_total"], cur),
                        _kpi("Matières", f["materials"], cur),
                        _kpi("Main-d'œuvre", f["labor"], cur),
                        _kpi("Énergie", f["energy"], cur),
                        _kpi("Maintenance", f["maintenance"], cur),
                        _kpi("Chiffre d'affaires HT", f["revenue"], cur),
                        _kpi("Coût des ventes", f["cost_of_goods_sold"], cur),
                        _kpi("Marge brute", f["gross_margin"], cur),
                        _kpi("Taux de marge", f["gross_margin_pct"], "%"),
                    ],
                    "table": None,
                }
            )
        elif s == "products":
            rows = analytics.product_costs(ctx, date_from, date_to)
            sections.append(
                {
                    "title": "Coût de revient par produit",
                    "kpis": [],
                    "table": _table(
                        [
                            "Code",
                            "Produit",
                            "Qté produite",
                            "Coût théorique/u",
                            "Coût réel/u",
                            "Prix de vente",
                            "Marge %",
                        ],
                        [
                            [
                                r["code"],
                                r["name"],
                                r["produced_quantity"],
                                r["theoretical_unit_cost"],
                                r["actual_unit_cost"],
                                r["sale_price"],
                                r["margin_pct"],
                            ]
                            for r in rows
                        ],
                    ),
                }
            )
        elif s == "energy":
            e = ops_svc.energy_indicators(ctx, date_from, date_to)
            sections.append(
                {
                    "title": "Énergie et environnement",
                    "kpis": [
                        _kpi("Déchets", e["waste"]["total_kg"], "kg"),
                        _kpi("Taux de valorisation", e["waste"]["recovery_rate_pct"], "%"),
                    ],
                    "table": _table(
                        ["Ressource", "Unité", "Quantité", "Coût"],
                        [[r["resource_type"], r["unit"], r["quantity"], r["cost"]] for r in e["by_resource"]],
                    ),
                }
            )
    return {
        "title": TITLES[kind],
        "type": kind,
        "company": ctx.company.name,
        "period": {"from": date_from, "to": date_to},
        "generated_at": datetime.now(UTC),
        "currency": cur,
        "sections": sections,
    }


def _cell(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    return "" if v is None else v


def _txt(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, Decimal):
        return f"{v:,.2f}".replace(",", " ")
    if isinstance(v, float):
        return f"{v:,.2f}".replace(",", " ")
    return str(v)


_FORMULA_PREFIXES = ("=", "+", "@", "\t", "\r")


def _safe(v: Any) -> Any:
    """Neutralise spreadsheet formula injection from user-entered text (item names, NC titles…)."""
    if isinstance(v, str) and v and (v.startswith(_FORMULA_PREFIXES) or (v[0] == "-" and not v[1:2].isdigit())):
        return "'" + v
    return v


def to_xlsx(report: dict[str, Any]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Rapport"
    raw_append = ws.append
    ws.append = lambda row: raw_append([_safe(v) for v in row])  # type: ignore[method-assign]
    head = PatternFill("solid", fgColor="122B35")
    ws.append([report["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([report["company"], f"Du {report['period']['from']} au {report['period']['to']}"])
    ws.append([f"Généré le {report['generated_at']:%d/%m/%Y %H:%M} UTC"])
    for sec in report["sections"]:
        ws.append([])
        ws.append([sec["title"]])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=12, color="25845C")
        for k in sec["kpis"]:
            ws.append([k["label"], _cell(k["value"]), k["unit"]])
        if sec["table"]:
            ws.append(sec["table"]["columns"])
            for c in ws[ws.max_row]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = head
            for row in sec["table"]["rows"]:
                ws.append([_cell(v) for v in row])
    for col in ws.columns:
        letter = col[0].column_letter
        ws.column_dimensions[letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 50)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(report: dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=report["title"],
    )
    styles = getSampleStyleSheet()
    navy, green = colors.HexColor("#122B35"), colors.HexColor("#25845C")
    styles["Title"].textColor = navy
    styles["Heading2"].textColor = green
    story: list[Any] = [
        Paragraph(report["title"], styles["Title"]),
        Paragraph(
            f"{report['company']} — du {report['period']['from']:%d/%m/%Y} au {report['period']['to']:%d/%m/%Y}"
            f" — généré le {report['generated_at']:%d/%m/%Y %H:%M} UTC",
            styles["Normal"],
        ),
        Spacer(1, 0.4 * cm),
    ]
    if not report["sections"]:
        story.append(Paragraph("Aucune section accessible avec vos permissions.", styles["Normal"]))
    for sec in report["sections"]:
        story.append(Paragraph(sec["title"], styles["Heading2"]))
        if sec["kpis"]:
            kt = Table(
                [[k["label"], f"{_txt(k['value'])} {k['unit']}".strip()] for k in sec["kpis"]],
                colWidths=[8 * cm, 6 * cm],
                hAlign="LEFT",
            )
            kt.setStyle(
                TableStyle(
                    [
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("TEXTCOLOR", (0, 0), (0, -1), navy),
                        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDE3E6")),
                    ]
                )
            )
            story.append(kt)
        if sec["table"] and sec["table"]["rows"]:
            data = [sec["table"]["columns"]] + [[_txt(v) for v in r] for r in sec["table"]["rows"][:500]]
            tt = Table(data, repeatRows=1, hAlign="LEFT")
            tt.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), navy),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F6")]),
                        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDE3E6")),
                    ]
                )
            )
            story.append(Spacer(1, 0.2 * cm))
            story.append(tt)
        elif sec["table"]:
            story.append(Paragraph("Aucune donnée sur la période.", styles["Italic"]))
        story.append(Spacer(1, 0.4 * cm))
    doc.build(story)
    return buf.getvalue()
