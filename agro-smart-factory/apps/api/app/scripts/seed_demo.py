"""Fictitious demonstration company for local development and demos. NEVER for production.

It drives the real API in-process, so every business rule applies (ledger, FEFO, quality release, costing).
All names are fictitious; no real company is represented.

Usage:
    DEMO_PASSWORD='choose-a-password' uv run python -m app.scripts.seed_demo
"""

import os
import secrets
import sys
from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.core.security import hash_password
from app.models.identity import Company, User
from app.services.admin import sync_permissions_and_roles

DEMO_COMPANY = "Saveurs du Sahel (démo)"
ROOT_EMAIL = "demo-platform@example.com"
ADMIN_EMAIL = "demo-admin@example.com"


class Api:
    def __init__(self, client: TestClient, headers: dict[str, str]) -> None:
        self.c, self.h = client, headers

    def __call__(self, method: str, path: str, json: Any = None) -> Any:
        r = self.c.request(method, f"/api/v1{path}", headers=self.h, json=json)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} → {r.status_code} {r.text}")
        return r.json()


def _login(c: TestClient, email: str, password: str) -> dict[str, str]:
    r = c.post("/api/v1/auth/login", json={"email": email, "password": password})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main() -> int:
    settings = get_settings()
    if settings.environment == "production":
        print("Refusé : seed_demo est interdit en production.", file=sys.stderr)
        return 2
    password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
    with session_scope() as db:
        sync_permissions_and_roles(db)
        if db.scalars(select(Company).where(Company.name == DEMO_COMPANY)).first():
            print("La société de démonstration existe déjà : rien à faire.")
            return 0
        root = db.scalars(select(User).where(User.email == ROOT_EMAIL)).first()
        if root is None:
            db.add(
                User(
                    email=ROOT_EMAIL,
                    full_name="Plateforme (démo)",
                    password_hash=hash_password(password),
                    is_platform_admin=True,
                )
            )
        else:
            root.password_hash = hash_password(password)

    from app.main import app

    with TestClient(app) as c:
        root_api = Api(c, _login(c, ROOT_EMAIL, password))
        company = root_api(
            "POST",
            "/platform/companies",
            {
                "name": DEMO_COMPANY,
                "sector": "spices",
                "plan": "pro",
                "admin_email": ADMIN_EMAIL,
                "admin_full_name": "Admin Démo",
                "admin_password": password,
            },
        )
        api = Api(c, {**_login(c, ADMIN_EMAIL, password), "X-Tenant-Id": company["id"]})
        seed_company(api)
    print(f"Société de démonstration créée : {DEMO_COMPANY}")
    print(
        f"Connexion : {ADMIN_EMAIL} / mot de passe = DEMO_PASSWORD"
        + ("" if os.environ.get("DEMO_PASSWORD") else f" (généré : {password})")
    )
    return 0


def seed_company(api: Api) -> None:
    units = {u["code"]: u["id"] for u in api("GET", "/catalog/units")}
    wh = {w["code"]: w["id"] for w in api("GET", "/catalog/warehouses")}

    def item(code: str, name: str, kind: str = "raw_material", unit: str = "kg", **kw: Any) -> dict[str, Any]:
        return api(
            "POST", "/catalog/items", {"code": code, "name": name, "kind": kind, "base_unit_id": units[unit], **kw}
        )

    sup1 = api(
        "POST",
        "/catalog/suppliers",
        {"code": "F-COOP", "name": "Coopérative fictive de Koudougou", "is_approved": True},
    )
    sup2 = api("POST", "/catalog/suppliers", {"code": "F-EMB", "name": "Emballages Démo SARL", "is_approved": True})
    cust = api(
        "POST",
        "/catalog/customers",
        {"code": "C-SUP", "name": "Supérette Démo", "customer_type": "retailer", "city": "Ouagadougou"},
    )
    piment = item("MP-PIM", "Piment séché", standard_cost="1200", min_stock="50", shelf_life_days=365)
    gingembre = item("MP-GIN", "Gingembre séché", standard_cost="1500", min_stock="40", shelf_life_days=365)
    sachet = item("EMB-SAC", "Sachet kraft 100 g", unit="u", standard_cost="35", min_stock="500")
    melange = item(
        "PF-MEL",
        "Mélange piment-gingembre 100 g",
        kind="finished_product",
        unit="u",
        sale_price="750",
        requires_quality_release=True,
        shelf_life_days=365,
    )

    def receipt(sup: dict, it: dict, qty: str, price: str, **kw: Any) -> None:
        api(
            "POST",
            "/stock/receipts",
            {
                "supplier_id": sup["id"],
                "warehouse_id": wh["MP"],
                "lines": [{"item_id": it["id"], "quantity": qty, "unit_price": price, **kw}],
            },
        )

    receipt(sup1, piment, "300", "1150", supplier_lot_number="KDG-PIM-01")
    receipt(sup1, gingembre, "200", "1480", supplier_lot_number="KDG-GIN-07")
    receipt(sup2, sachet, "5000", "32")
    recipe = api(
        "POST",
        "/recipes",
        {
            "code": "R-MEL",
            "name": "Mélange piment-gingembre",
            "product_item_id": melange["id"],
            "version": {
                "batch_quantity": "1000",
                "expected_yield_pct": "98",
                "lines": [
                    {"item_id": piment["id"], "quantity": "60", "loss_pct": "2"},
                    {"item_id": gingembre["id"], "quantity": "40000", "unit_id": units["g"], "loss_pct": "2"},
                    {"item_id": sachet["id"], "quantity": "1000", "loss_pct": "1"},
                ],
            },
        },
    )
    api("POST", f"/recipe-versions/{recipe['versions'][0]['id']}/approve")
    plan = api(
        "POST",
        "/quality/plans",
        {
            "code": "QP-PF",
            "name": "Contrôle produit fini",
            "stage": "finished_product",
            "checkpoints": [
                {"name": "Humidité (%)", "value_type": "numeric", "unit": "%", "max_value": "10", "is_critical": True},
                {
                    "name": "Absence de corps étrangers",
                    "value_type": "boolean",
                    "expected_bool": True,
                    "is_critical": True,
                },
            ],
        },
    )
    plan = api("POST", f"/quality/plans/{plan['id']}/validate")
    order = api(
        "POST",
        "/production/orders",
        {
            "product_item_id": melange["id"],
            "planned_quantity": "1000",
            "source_warehouse_id": wh["MP"],
            "output_warehouse_id": wh["PF"],
        },
    )
    api("POST", f"/production/orders/{order['id']}/backflush", {"output_quantity": "1000"})
    out = api("POST", f"/production/orders/{order['id']}/outputs", {"quantity": "985"})
    api(
        "POST",
        f"/production/orders/{order['id']}/losses",
        {"quantity": "15", "loss_type": "process_loss", "reason": "Pertes au tamisage"},
    )
    api("PUT", f"/production/orders/{order['id']}/times", {"labor_hours": "16", "energy_kwh": "42"})
    api("POST", f"/production/orders/{order['id']}/complete")
    api("POST", f"/production/orders/{order['id']}/close")
    api(
        "POST",
        "/quality/checks",
        {
            "plan_id": plan["id"],
            "lot_id": out["lot_id"],
            "results": [
                {"checkpoint_id": plan["checkpoints"][0]["id"], "numeric_value": "7.5"},
                {"checkpoint_id": plan["checkpoints"][1]["id"], "bool_value": True},
            ],
        },
    )
    api(
        "POST",
        f"/quality/lots/{out['lot_id']}/decision",
        {"decision": "released", "reason": "Conforme (démonstration)"},
    )
    so = api(
        "POST", "/sales/orders", {"customer_id": cust["id"], "lines": [{"item_id": melange["id"], "quantity": "400"}]}
    )
    api("POST", f"/sales/orders/{so['id']}/confirm")
    shipment = api(
        "POST",
        f"/sales/orders/{so['id']}/shipments",
        {"warehouse_id": wh["PF"], "lines": [{"sales_order_line_id": so["lines"][0]["id"], "quantity": "400"}]},
    )
    api("POST", f"/sales/shipments/{shipment['id']}/invoice", {"due_days": 30})
    broyeur = api("POST", "/maintenance/machines", {"code": "BRY-01", "name": "Broyeur à marteaux", "power_kw": "7.5"})
    api(
        "POST",
        "/maintenance/plans",
        {
            "machine_id": broyeur["id"],
            "title": "Contrôle des marteaux et tamis",
            "frequency_days": 30,
            "next_due_at": str(date.today() + timedelta(days=5)),
        },
    )
    team = api(
        "POST", "/hr/teams", {"name": "Équipe matin", "shift": "morning", "shift_start": "06:00", "shift_end": "14:00"}
    )
    for i, (first, last) in enumerate([("Aminata", "Démo"), ("Issouf", "Exemple"), ("Mariam", "Fictif")], start=1):
        api(
            "POST",
            "/hr/employees",
            {
                "matricule": f"D{i:03}",
                "first_name": first,
                "last_name": last,
                "team_id": team["id"],
                "hourly_cost": "650",
            },
        )
    api(
        "POST",
        "/energy/readings",
        {
            "resource_type": "electricity",
            "quantity": "420",
            "unit": "kWh",
            "cost": "50400",
            "source": "grid",
            "machine_id": broyeur["id"],
            "period_start": str(date.today() - timedelta(days=7)),
            "period_end": str(date.today()),
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
