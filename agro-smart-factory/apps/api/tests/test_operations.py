"""Maintenance (CMMS), HR and energy flows."""

from datetime import date, timedelta

from tests.conftest import Tenant
from tests.helpers import make_item, make_supplier, receive, warehouse_id


def _machine(t: Tenant, code: str = "BRY-01") -> dict:
    return t.ok("post", "/maintenance/machines", {"code": code, "name": "Broyeur", "power_kw": "15"})


def test_corrective_flow_with_parts_and_kpis(tenant_a: Tenant) -> None:
    m = _machine(tenant_a)
    sup = make_supplier(tenant_a)
    part = make_item(tenant_a, "PDR-ROUL", kind="spare_part", unit="u", name="Roulement")
    receive(tenant_a, sup, part, "10", price="2500")
    mo = tenant_a.ok(
        "post",
        "/maintenance/orders",
        {
            "machine_id": m["id"],
            "order_type": "corrective",
            "priority": "urgent",
            "title": "Bruit anormal",
            "machine_down": True,
        },
    )
    assert mo["number"].startswith("MNT-") and mo["status"] == "requested"
    assert tenant_a.ok("get", f"/maintenance/machines/{m['id']}")["status"] == "down"
    tenant_a.ok("post", f"/maintenance/orders/{mo['id']}/start")
    mo = tenant_a.ok(
        "post",
        f"/maintenance/orders/{mo['id']}/parts",
        {"item_id": part["id"], "warehouse_id": warehouse_id(tenant_a, "MP"), "quantity": "2"},
    )
    assert mo["parts_cost"] == "5000.00"
    summary = next(r for r in tenant_a.ok("get", "/stock/summary") if r["item_id"] == part["id"])
    assert float(summary["available"]) == 8
    mo = tenant_a.ok(
        "post",
        f"/maintenance/orders/{mo['id']}/complete",
        {"downtime_minutes": 120, "labor_hours": "2", "labor_cost": "3000"},
    )
    assert mo["status"] == "done"
    assert tenant_a.ok("get", f"/maintenance/machines/{m['id']}")["status"] == "operational"
    # closed order can't be modified
    assert tenant_a.post(f"/maintenance/orders/{mo['id']}/start").status_code == 409
    k = next(r for r in tenant_a.ok("get", "/maintenance/kpis?days=30") if r["machine_id"] == m["id"])
    assert k["failures"] == 1 and k["downtime_minutes"] == 120 and k["mttr_hours"] == 2.0
    assert k["total_cost"] == "8000.00" and 99 < k["availability_pct"] < 100


def test_insufficient_part_stock_rejected(tenant_a: Tenant) -> None:
    m = _machine(tenant_a, "PRS-01")
    part = make_item(tenant_a, "PDR-JOINT", kind="spare_part", unit="u")
    mo = tenant_a.ok(
        "post", "/maintenance/orders", {"machine_id": m["id"], "order_type": "corrective", "title": "Fuite"}
    )
    r = tenant_a.post(
        f"/maintenance/orders/{mo['id']}/parts",
        {"item_id": part["id"], "warehouse_id": warehouse_id(tenant_a, "MP"), "quantity": "1"},
    )
    assert r.status_code == 409


def test_preventive_generation_is_idempotent_and_reschedules(tenant_a: Tenant) -> None:
    m = _machine(tenant_a, "SCH-01")
    plan = tenant_a.ok(
        "post",
        "/maintenance/plans",
        {"machine_id": m["id"], "title": "Graissage", "frequency_days": 30, "next_due_at": str(date.today())},
    )
    first = tenant_a.ok("post", "/maintenance/plans/generate")
    assert len(first) == 1 and first[0]["order_type"] == "preventive"
    assert tenant_a.ok("post", "/maintenance/plans/generate") == []
    tenant_a.ok("post", f"/maintenance/orders/{first[0]['id']}/complete", {"downtime_minutes": 30})
    p = next(p for p in tenant_a.ok("get", "/maintenance/plans") if p["id"] == plan["id"])
    assert p["next_due_at"] == str(date.today() + timedelta(days=30))
    assert p["last_done_at"] == str(date.today())


def test_hr_employee_attendance_training(tenant_a: Tenant) -> None:
    pos = tenant_a.ok("post", "/hr/positions", {"title": "Opérateur", "department": "Production"})
    team = tenant_a.ok(
        "post", "/hr/teams", {"name": "Équipe A", "shift": "night", "shift_start": "22:00", "shift_end": "06:00"}
    )
    emp = tenant_a.ok(
        "post",
        "/hr/employees",
        {
            "matricule": "E001",
            "first_name": "Awa",
            "last_name": "Ouédraogo",
            "position_id": pos["id"],
            "team_id": team["id"],
            "hourly_cost": "750",
        },
    )
    d = str(date.today())
    att = tenant_a.ok(
        "post",
        "/hr/attendances",
        {"employee_id": emp["id"], "work_date": d, "status": "present", "check_in": "22:00", "check_out": "06:30"},
    )
    assert att["hours_worked"] == "8.5000"
    att2 = tenant_a.ok("post", "/hr/attendances", {"employee_id": emp["id"], "work_date": d, "status": "sick"})
    assert att2["id"] == att["id"] and att2["hours_worked"] == "0.0000"
    assert len(tenant_a.ok("get", f"/hr/attendances?work_date={d}")) == 1
    tr = tenant_a.ok(
        "post",
        "/hr/trainings",
        {"title": "Hygiène HACCP", "session_date": d, "duration_hours": "4", "validity_months": 12},
    )
    p = tenant_a.ok("post", f"/hr/trainings/{tr['id']}/participants", {"employee_id": emp["id"], "result": "passed"})
    assert p["valid_until"] is not None
    tenant_a.ok(
        "post",
        "/hr/qualifications",
        {
            "employee_id": emp["id"],
            "name": "Habilitation électrique",
            "issued_at": d,
            "expires_at": str(date.today() + timedelta(days=10)),
        },
    )
    assert len(tenant_a.ok("get", "/hr/qualifications?expiring_days=30")) == 1
    found = tenant_a.ok("get", "/hr/employees?q=ouéd")
    assert found["total"] == 1


def test_hr_permissions_and_salary_masking(tenant_a: Tenant) -> None:
    tenant_a.ok(
        "post", "/hr/employees", {"matricule": "E900", "first_name": "Ali", "last_name": "Sanou", "hourly_cost": "900"}
    )
    tech = tenant_a.add_user("maintenance_tech")
    c = tenant_a.client
    assert c.get("/api/v1/hr/employees", headers=tech).status_code == 403
    assert c.post("/api/v1/maintenance/machines", headers=tech, json={"code": "X1", "name": "X"}).status_code == 201
    hr = tenant_a.add_user("hr")
    assert c.post("/api/v1/maintenance/machines", headers=hr, json={"code": "X2", "name": "X"}).status_code == 403
    rows = c.get("/api/v1/hr/employees", headers=hr).json()["items"]
    assert rows[0]["hourly_cost"] == "900.00"


def test_energy_readings_and_indicators(tenant_a: Tenant) -> None:
    m = _machine(tenant_a, "SEC-01")
    d = date.today()
    tenant_a.ok(
        "post",
        "/energy/readings",
        {
            "resource_type": "electricity",
            "quantity": "1200",
            "unit": "kWh",
            "cost": "120000",
            "period_start": str(d - timedelta(days=5)),
            "period_end": str(d),
            "machine_id": m["id"],
            "source": "grid",
        },
    )
    r = tenant_a.post(
        "/energy/readings",
        {
            "resource_type": "water",
            "quantity": "5",
            "unit": "m3",
            "period_start": str(d),
            "period_end": str(d - timedelta(days=1)),
        },
    )
    assert r.status_code == 422
    tenant_a.ok(
        "post",
        "/energy/waste",
        {"waste_type": "organic", "quantity_kg": "80", "destination": "composting", "recorded_on": str(d)},
    )
    tenant_a.ok(
        "post",
        "/energy/waste",
        {"waste_type": "plastic", "quantity_kg": "20", "destination": "landfill", "recorded_on": str(d)},
    )
    ind = tenant_a.ok("get", "/energy/indicators")
    assert ind["by_resource"][0]["quantity"] == "1200.0000"
    assert ind["by_machine"][0]["machine_id"] == m["id"]
    assert ind["waste"]["recovery_rate_pct"] == 80.0
    assert tenant_a.ok("get", "/energy/readings")["total"] == 1


def test_operations_tenant_isolation(tenant_a: Tenant, tenant_b: Tenant) -> None:
    m = _machine(tenant_a, "ISO-01")
    emp = tenant_a.ok("post", "/hr/employees", {"matricule": "I1", "first_name": "A", "last_name": "B"})
    assert tenant_b.get(f"/maintenance/machines/{m['id']}").status_code == 404
    assert tenant_b.get(f"/hr/employees/{emp['id']}").status_code == 404
    r = tenant_b.post("/maintenance/orders", {"machine_id": m["id"], "order_type": "corrective", "title": "Intrus"})
    assert r.status_code == 404
    r = tenant_b.post(
        "/hr/attendances", {"employee_id": emp["id"], "work_date": str(date.today()), "status": "present"}
    )
    assert r.status_code == 404
    assert all(x["id"] != m["id"] for x in tenant_b.ok("get", "/maintenance/machines"))
    assert tenant_b.ok("get", "/hr/employees")["total"] == 0
