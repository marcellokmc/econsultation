"""Deterministic assistant: French intent detection → typed tools → templated answer.

Default engine (no external call, no API key, no cost). It uses exactly the same read-only tools as the
LLM providers, so permissions and data scoping are identical.
"""

import re
import unicodedata
from typing import Any

from sqlalchemy import select

from app.ai import tools as ai_tools
from app.ai.providers.base import ChatResult, ToolRunner
from app.core.context import TenantContext
from app.models.catalog import Item


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _num(v: Any, dec: int = 2) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    txt = f"{f:,.{dec}f}".replace(",", " ")
    return txt.rstrip("0").rstrip(".") if "." in txt else txt


INTENTS: list[tuple[str, str]] = [
    ("anomalies", r"anomal|anormal|inhabituel|atypique|derive"),
    ("material_needs", r"besoin.{0,12}(matiere|mp)|matieres? a (commander|acheter)|approvisionnement prevision"),
    ("stock_cover", r"couverture|combien de jours|tenir.{0,20}stock|date de rupture"),
    ("forecast", r"prevision|prevoir|forecast|projection|vendre.{0,20}(prochain|mois prochain)"),
    ("expiring", r"peremption|perime|dlc|ddm|expir|date limite"),
    ("reorder", r"rupture|reappro|commander|acheter|sous le minimum|stock (bas|faible|minimum)"),
    ("trace", r"tracab|rappel|retrait|origine du lot|ou est (alle|parti)|destination"),
    ("order_report", r"\bof[- ]?\d{4}-\d+"),
    ("orders", r"\bof\b|ordres? de fabrication|production|fabrication|produit(e|s)? (aujourd|cette)"),
    ("quality", r"non[- ]?conformite|\bnc\b|qualite|haccp|ccp"),
    ("finance", r"cout|marge|rentab|prix de revient|benefice|perte financiere"),
    ("sales", r"vente|chiffre d.affaire|\bca\b|client|facture"),
    ("maintenance", r"maintenance|panne|machine|mtbf|mttr|arret|disponibilite"),
    ("energy", r"energie|electricite|eau|gasoil|diesel|groupe electrogene|dechet|kwh"),
    ("stock", r"stock|inventaire|quantite disponible|combien.{0,20}(reste|avons)"),
]


class RuleBasedProvider:
    name = "rule-based"

    def chat(self, ctx: TenantContext, message: str, history: list[dict[str, str]]) -> ChatResult:
        result = ChatResult(answer="", provider=self.name)
        runner = ToolRunner(ctx, result)
        text = _norm(message)
        days = self._days(text)
        intents = [name for name, pattern in INTENTS if re.search(pattern, text)]
        if not intents:
            intents = ["dashboard"]
        parts: list[str] = []
        for intent in intents[:3]:
            part = getattr(self, f"_{intent}")(ctx, runner, text, message, days)
            if part:
                parts.append(part)
        if result.tools_denied and not parts:
            parts.append(
                "Vous n'avez pas les droits nécessaires pour consulter ces données. Contactez votre "
                "administrateur si besoin."
            )
        result.answer = "\n\n".join(parts) or (
            "Je n'ai pas compris la demande. Exemples : « Quels produits arrivent à péremption ? », "
            "« Coût de revient du mois », « État de l'OF OF-2026-00012 », « Tracer le lot L-123 »."
        )
        if result.missing_data:
            result.answer += "\n\nDonnées manquantes : " + " ".join(result.missing_data)
        return result

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _days(text: str) -> int:
        if m := re.search(r"(\d{1,3})\s*(jours|j\b)", text):
            return max(1, min(366, int(m.group(1))))
        if "aujourd" in text or "jour" in text and "journ" in text:
            return 1
        if "semaine" in text:
            return 7
        if "trimestre" in text:
            return 90
        if "annee" in text or " an " in f" {text} ":
            return 365
        return 30

    @staticmethod
    def _item_code(ctx: TenantContext, text: str) -> str | None:
        codes = ctx.db.scalars(select(Item.code).where(Item.tenant_id == ctx.tenant_id, Item.is_active.is_(True)))
        for code in sorted(codes, key=len, reverse=True):
            if re.search(rf"(?<![\w-]){re.escape(_norm(code))}(?![\w-])", text):
                return code
        names = ctx.db.execute(select(Item.code, Item.name).where(Item.tenant_id == ctx.tenant_id))
        for code, name in names:
            if len(name) > 3 and _norm(name) in text:
                return code
        return None

    # ------------------------------------------------------------ intents
    def _dashboard(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        d, ok = r.run("get_dashboard", {"days": days})
        if not ok:
            return ""
        lines = [f"Synthèse sur {days} jour(s) :"]
        if d.get("production"):
            p = d["production"]
            lines.append(
                f"• Production : {p['orders_open']} OF ouverts, {p['orders_completed']} terminés"
                + (f", rendement moyen {_num(p['avg_yield_pct'])} %" if p["avg_yield_pct"] else "")
                + "."
            )
        if d.get("stock"):
            s = d["stock"]
            lines.append(
                f"• Stock : valeur {_num(s['stock_value'], 0)} {d['currency']}, {s['low_stock_count']} "
                f"article(s) sous le minimum, {s['expiring_count']} lot(s) proches de la DLC."
            )
        if d.get("quality"):
            q = d["quality"]
            lines.append(
                f"• Qualité : {q['open_nc']} NC ouvertes dont {q['critical_nc']} critiques, "
                f"{q['haccp_deviations']} écart(s) HACCP."
            )
        if d.get("maintenance"):
            lines.append(f"• Maintenance : {d['maintenance']['open_orders']} intervention(s) ouverte(s).")
        if d.get("sales"):
            lines.append(f"• Ventes : {_num(d['sales']['revenue'], 0)} {d['currency']} HT facturés.")
        for a in d.get("alerts", [])[:5]:
            lines.append(f"⚠ {a['title']} — {a['message']}")
        return "\n".join(lines)

    def _stock(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        code = self._item_code(ctx, text)
        data, ok = r.run("get_stock_summary", {"search": code} if code else {})
        if not ok:
            return ""
        items = data["items"]
        if not items:
            return "Aucun stock enregistré pour cette recherche."
        lines = ["État des stocks (disponible = lots libérés) :"]
        for i in items[:10]:
            flag = " ⚠ sous le minimum" if i["below_min"] else ""
            lines.append(
                f"• {i['item_name']} ({i['item_code']}) : {_num(i['available'])} {i['unit']} disponible, "
                f"{_num(i['quarantine'])} en quarantaine{flag}"
            )
        if data["count"] > 10:
            lines.append(f"… et {data['count'] - 10} autre(s) article(s).")
        return "\n".join(lines)

    def _expiring(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        horizon = days if re.search(r"\d+\s*j", text) else 30
        rows, ok = r.run("get_expiring_lots", {"within_days": min(horizon, 365)})
        if not ok:
            return ""
        if not rows:
            return f"Aucun lot n'arrive à péremption dans les {horizon} prochains jours."
        lines = [f"{len(rows)} lot(s) arrivent à péremption sous {horizon} jours :"]
        for x in sorted(rows, key=lambda x: x["days_left"])[:10]:
            state = "PÉRIMÉ" if x["expired"] else f"J-{x['days_left']}"
            lines.append(
                f"• {x['item_name']} — lot {x['lot_number']} : {_num(x['quantity'])} {x['unit']}, "
                f"DLC {x['expiry_date']} ({state})"
            )
        lines.append("Recommandation : écouler en priorité (FEFO) ; un lot périmé doit être bloqué par la qualité.")
        return "\n".join(lines)

    def _reorder(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        rows, ok = r.run("get_reorder_needs", {})
        if not ok:
            return ""
        if not rows:
            return "Aucun article n'est sous son stock minimum."
        lines = ["Articles à réapprovisionner :"]
        for x in rows[:10]:
            lines.append(
                f"• {x['item_name']} : {_num(x['available'])} {x['unit']} disponible (min "
                f"{_num(x['min_stock'])}) → commander {_num(x['suggested_quantity'])} {x['unit']}"
            )
        return "\n".join(lines)

    def _orders(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        rows, ok = r.run("list_production_orders", {"status": "open"})
        if not ok:
            return ""
        if not rows:
            return "Aucun ordre de fabrication en cours."
        lines = [f"{len(rows)} OF en cours :"]
        for o in rows[:10]:
            lines.append(
                f"• {o['number']} — {o['product']} : {_num(o['planned_quantity'])} {o['unit']} ({o['status']})"
            )
        return "\n".join(lines)

    def _order_report(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        m = re.search(r"of[- ]?(\d{4})-(\d+)", text)
        assert m
        rep, ok = r.run("get_production_order_report", {"number": f"OF-{m.group(1)}-{m.group(2)}"})
        if not ok:
            return ""
        if "error" in rep:
            return rep["error"]
        q = rep["quantities"]
        lines = [
            f"OF {rep['number']} — {rep['product']['name']} ({rep['status']}) : prévu {_num(q['planned'])}, "
            f"produit {_num(q['produced'])} {rep['product']['unit']}, pertes {_num(q['losses'])}."
        ]
        if q.get("yield_vs_plan_pct") is not None:
            lines.append(f"Rendement / prévu : {_num(q['yield_vs_plan_pct'])} %.")
        for mat in rep["materials"]:
            if mat["variance_pct"] is not None and abs(mat["variance_pct"]) >= 5:
                lines.append(
                    f"• Écart {mat['item_name']} : {_num(mat['variance_pct'])} % "
                    f"({_num(mat['actual'])} réel vs {_num(mat['theoretical_for_actual_output'])} théorique)"
                )
        if rep.get("costs"):
            c = rep["costs"]
            lines.append(
                f"Coût réel {_num(c['actual_total'], 0)} {c['currency']} (théorique "
                f"{_num(c['theoretical_total_for_actual_output'], 0)}), coût unitaire "
                f"{_num(c['actual_unit_cost'])}."
            )
        return "\n".join(lines)

    def _quality(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        rows, ok = r.run("list_open_nonconformities", {})
        if not ok:
            return ""
        if not rows:
            return "Aucune non-conformité ouverte."
        crit = sum(1 for n in rows if n["severity"] == "critical")
        lines = [f"{len(rows)} non-conformité(s) ouverte(s), dont {crit} critique(s) :"]
        for n in rows[:8]:
            lines.append(f"• {n['number']} [{n['severity']}] {n['title']} — {n['status']}")
        lines.append("La libération ou le blocage d'un lot reste une décision du responsable qualité.")
        return "\n".join(lines)

    def _trace(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        m = re.search(r"lot\s+([\w./-]+)", raw, flags=re.IGNORECASE)
        if not m:
            return "Précisez le numéro de lot, par exemple « Tracer le lot L-2026-00012 »."
        direction = (
            "recall"
            if re.search(r"rappel|retrait", text)
            else ("forward" if re.search(r"aval|ou est|destination|client", text) else "backward")
        )
        data, ok = r.run("trace_lot", {"lot_number": m.group(1), "direction": direction})
        if not ok:
            return ""
        if "error" in data:
            return data["error"]
        if direction == "recall":
            s = data.get("summary", {})
            return (
                f"Simulation de rappel du lot {m.group(1)} : {s.get('lots_count', '—')} lot(s) concerné(s), "
                f"{s.get('customers_count', '—')} client(s) livré(s), {_num(s.get('quantity_in_stock'))} en stock, "
                f"{_num(s.get('quantity_shipped'))} expédié(s). Simulation uniquement : aucun lot n'a été bloqué, "
                "cette décision reste humaine."
            )
        return (
            f"Traçabilité {'aval' if direction == 'forward' else 'amont'} du lot {m.group(1)} calculée "
            "(détail dans les données jointes et l'écran Traçabilité)."
        )

    def _finance(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        s, ok = r.run("get_finance_summary", {"days": days})
        if not ok:
            return ""
        cur = s["currency"]
        lines = [
            f"Coûts industriels sur {days} jours ({s['closed_orders']} OF clôturés) : production "
            f"{_num(s['production_total'], 0)} {cur} (matières {_num(s['materials'], 0)}, main-d'œuvre "
            f"{_num(s['labor'], 0)}, énergie {_num(s['energy'], 0)}), maintenance {_num(s['maintenance'], 0)}.",
            f"Ventes HT {_num(s['revenue'], 0)} {cur}, coût des ventes {_num(s['cost_of_goods_sold'], 0)}, "
            f"marge brute {_num(s['gross_margin'], 0)} {cur}"
            + (f" ({_num(s['gross_margin_pct'])} %)." if s["gross_margin_pct"] is not None else "."),
        ]
        pc, ok = r.run("get_product_costs", {"days": days})
        if ok and pc:
            lines.append("Par produit :")
            for p in pc[:8]:
                lines.append(
                    f"• {p['name']} : coût réel {_num(p['actual_unit_cost'])} / {p['unit']}"
                    + (
                        f", prix {_num(p['sale_price'])}, marge {_num(p['margin_pct'])} %"
                        if p["margin_pct"] is not None
                        else ""
                    )
                )
        if s["closed_orders"] == 0:
            r.result.missing_data.append(
                "Aucun OF clôturé sur la période : le coût de revient réel n'est pas calculable."
            )
        return "\n".join(lines)

    def _sales(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        s, ok = r.run("get_sales_analytics", {"days": days})
        if not ok:
            return ""
        lines = [f"Ventes facturées HT sur {days} jours : {_num(s['total_excl_tax'], 0)} {s['currency']}."]
        for p in s["by_product"][:5]:
            lines.append(f"• {p['item_name']} : {_num(p['quantity'])} — {_num(p['amount'], 0)} {s['currency']}")
        return "\n".join(lines)

    def _maintenance(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        rows, ok = r.run("get_maintenance_kpis", {"days": max(days, 7)})
        if not ok:
            return ""
        if not rows:
            return "Aucune machine enregistrée."
        lines = [f"Maintenance sur {max(days, 7)} jours :"]
        for m in rows[:8]:
            lines.append(
                f"• {m['name']} : {m['failures']} panne(s), {m['downtime_minutes']} min d'arrêt"
                + (f", MTBF {_num(m['mtbf_hours'])} h, MTTR {_num(m['mttr_hours'])} h" if m["failures"] else "")
                + f", disponibilité {_num(m['availability_pct'])} %"
            )
        return "\n".join(lines)

    def _energy(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        e, ok = r.run("get_energy_indicators", {"days": days})
        if not ok:
            return ""
        if not e["by_resource"] and not e["waste"]["total_kg"]:
            r.result.missing_data.append("Aucun relevé d'énergie ou de déchets sur la période.")
            return ""
        lines = [f"Énergie et environnement sur {days} jours :"]
        for x in e["by_resource"]:
            lines.append(
                f"• {x['resource_type']} : {_num(x['quantity'])} {x['unit']} — {_num(x['cost'], 0)} {e['currency']}"
            )
        for i in e["intensity"][:4]:
            lines.append(f"• Intensité : {_num(i['per_unit_produced'], 4)} {i['unit']} par {i['product_unit']} produit")
        if e["waste"]["total_kg"]:
            lines.append(
                f"• Déchets : {_num(e['waste']['total_kg'])} kg, valorisation {_num(e['waste']['recovery_rate_pct'])} %"
            )
        return "\n".join(lines)

    def _forecast(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        code = self._item_code(ctx, text)
        if not code:
            return "Précisez l'article à prévoir (code ou nom), par exemple « Prévision des ventes de PF-CUR-100 »."
        f, ok = r.run("forecast_sales", {"item_code": code, "horizon_days": max(7, min(days, 180))})
        if not ok:
            return ""
        if f.get("status") != "ok":
            return f.get("message") or f.get("error", "")
        return (
            f"Prévision des ventes de {f['item']['name']} sur {f['horizon_days']} jours : "
            f"{_num(f['total_forecast'])} {f['item']['unit']} (tendance {_num(f['trend_per_week'], 3)} / semaine, "
            f"{f['history_weeks']} semaines d'historique, confiance {f['confidence']}, erreur de test "
            f"{_num(f['backtest_error_pct'], 1)} %). {f['disclaimer']}"
        )

    def _material_needs(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        m, ok = r.run("forecast_material_needs", {"horizon_days": max(7, min(days, 180))})
        if not ok:
            return ""
        if m.get("status") != "ok":
            return m.get("message", "")
        lines = [f"Besoins matières prévisionnels sur {m['horizon_days']} jours :"]
        for x in m["materials"][:10]:
            lines.append(
                f"• {x['name']} : besoin {_num(x['need'])} {x['unit']}, disponible {_num(x['available'])}"
                + (f" → à commander {_num(x['to_order'])}" if float(x["to_order"]) > 0 else "")
            )
        return "\n".join(lines)

    def _stock_cover(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        c, ok = r.run("get_stock_cover", {})
        if not ok:
            return ""
        if c.get("status") != "ok":
            return c.get("message", "")
        if not c["items"]:
            return "Pas assez de sorties de stock pour estimer une couverture."
        lines = ["Couverture de stock (au rythme des 90 derniers jours) :"]
        for x in c["items"][:10]:
            lines.append(
                f"• {x['name']} : {_num(x['days_of_cover'], 1)} jours"
                + (f" (rupture estimée le {x['stockout_date']})" if x["stockout_date"] else "")
            )
        return "\n".join(lines)

    def _anomalies(self, ctx: TenantContext, r: ToolRunner, text: str, raw: str, days: int) -> str:
        a, ok = r.run("detect_anomalies", {"days": max(days, 30)})
        if not ok:
            return ""
        if not a["anomalies"]:
            return "Aucune anomalie détectée (contrôles : " + ", ".join(a["checked"]) + ")."
        lines = [f"{len(a['anomalies'])} anomalie(s) détectée(s) :"]
        lines += [f"• [{x['severity']}] {x['message']}" for x in a["anomalies"][:10]]
        return "\n".join(lines)


_ = ai_tools  # tools module is the single source of executable capabilities
