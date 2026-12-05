"""HACCP, control plans, automatic NCs, CAPA, human-only lot release."""

from tests.conftest import Tenant
from tests.helpers import create_order, make_item, make_supplier, receive, setup_recipe


def make_plan(t: Tenant, stage: str, item_id: str | None = None, code: str = "PC1") -> dict:
    plan = t.ok(
        "post",
        "/quality/plans",
        {
            "code": code,
            "name": f"Plan {code}",
            "stage": stage,
            "item_id": item_id,
            "checkpoints": [
                {"name": "Humidité", "value_type": "numeric", "unit": "%", "max_value": "12", "is_critical": True},
                {"name": "Absence corps étrangers", "value_type": "boolean", "expected_bool": True},
            ],
        },
    )
    return t.ok("post", f"/quality/plans/{plan['id']}/validate")


def check(t: Tenant, plan: dict, lot_id: str, humidity: str, clean: bool = True) -> dict:
    cps = plan["checkpoints"]
    return t.ok(
        "post",
        "/quality/checks",
        {
            "plan_id": plan["id"],
            "lot_id": lot_id,
            "results": [
                {"checkpoint_id": cps[0]["id"], "numeric_value": humidity},
                {"checkpoint_id": cps[1]["id"], "bool_value": clean},
            ],
        },
    )


def test_sector_template_seeded_draft_haccp(tenant_a: Tenant):
    points = tenant_a.ok("get", "/quality/haccp-points")
    assert points and all(p["status"] == "draft" for p in points)
    plans = tenant_a.ok("get", "/quality/plans")
    assert {p["stage"] for p in plans} >= {"reception", "finished_product"}


def test_haccp_requires_validation_and_creates_nc(tenant_a: Tenant):
    pt = tenant_a.ok(
        "post",
        "/quality/haccp-points",
        {
            "code": "CCP-T1",
            "name": "Torréfaction",
            "point_type": "CCP",
            "process_step": "Torréfaction",
            "hazard_type": "biological",
            "parameter": "Température",
            "unit": "°C",
            "critical_min": "120",
        },
    )
    r = tenant_a.post("/quality/monitoring", {"haccp_point_id": pt["id"], "value": "125"})
    assert r.status_code == 409  # not validated yet
    tenant_a.ok("post", f"/quality/haccp-points/{pt['id']}/validate")
    ok = tenant_a.ok("post", "/quality/monitoring", {"haccp_point_id": pt["id"], "value": "125"})
    assert ok["is_within_limits"] is True and ok["non_conformity_id"] is None
    bad = tenant_a.ok("post", "/quality/monitoring", {"haccp_point_id": pt["id"], "value": "110"})
    assert bad["is_within_limits"] is False
    nc = tenant_a.ok("get", f"/quality/non-conformities/{bad['non_conformity_id']}")
    assert nc["severity"] == "critical" and nc["source"] == "haccp"
    # editing a validated point resets it to draft
    upd = tenant_a.ok(
        "put",
        f"/quality/haccp-points/{pt['id']}",
        {
            "code": "CCP-T1",
            "name": "Torréfaction",
            "point_type": "CCP",
            "process_step": "Torréfaction",
            "hazard_type": "biological",
            "parameter": "Température",
            "unit": "°C",
            "critical_min": "130",
        },
    )
    assert upd["status"] == "draft"


def test_ccp_deviation_blocks_lot(tenant_a: Tenant):
    item = make_item(tenant_a, "CCPL-1")
    rec = receive(tenant_a, make_supplier(tenant_a, "FQ1"), item, "10")
    lot_id = rec["lines"][0]["lot_id"]
    pt = tenant_a.ok(
        "post",
        "/quality/haccp-points",
        {
            "code": "CCP-M",
            "name": "Détection métaux",
            "point_type": "CCP",
            "process_step": "Conditionnement",
            "hazard_type": "physical",
            "parameter": "Sphère Fe",
            "unit": "mm",
            "critical_max": "2",
        },
    )
    tenant_a.ok("post", f"/quality/haccp-points/{pt['id']}/validate")
    tenant_a.ok("post", "/quality/monitoring", {"haccp_point_id": pt["id"], "value": "3", "lot_id": lot_id})
    assert tenant_a.ok("get", f"/stock/lots/{lot_id}")["quality_status"] == "blocked"


def test_failed_check_creates_nc_and_blocks_release(tenant_a: Tenant):
    item = make_item(tenant_a, "QC-1", requires_quality_release=True)
    rec = receive(tenant_a, make_supplier(tenant_a, "FQ2"), item, "100")
    lot_id = rec["lines"][0]["lot_id"]
    plan = make_plan(tenant_a, "reception", item["id"], "REC-QC1")
    readiness = tenant_a.ok("get", f"/quality/lots/{lot_id}/release-readiness")
    assert readiness["can_release"] is False  # no check yet
    failed = check(tenant_a, plan, lot_id, "14.5")
    assert failed["result"] == "fail"
    ncs = tenant_a.ok("get", f"/quality/non-conformities?lot_id={lot_id}")["items"]
    assert len(ncs) == 1 and ncs[0]["severity"] == "critical"
    r = tenant_a.post(f"/quality/lots/{lot_id}/decision", {"decision": "released"})
    assert r.status_code == 409 and r.json()["error"]["details"]["blockers"]
    # CAPA: action, root cause, close NC, recheck → release
    nc = ncs[0]
    action = tenant_a.ok(
        "post",
        f"/quality/non-conformities/{nc['id']}/actions",
        {"action_type": "correction", "description": "Re-séchage du lot 24 h"},
    )
    assert (
        tenant_a.post(f"/quality/non-conformities/{nc['id']}/close", {"verification_notes": "Vérifié"}).status_code
        == 422
    )  # no root cause
    tenant_a.ok("patch", f"/quality/non-conformities/{nc['id']}", {"root_cause": "Séchage insuffisant fournisseur"})
    assert (
        tenant_a.post(f"/quality/non-conformities/{nc['id']}/close", {"verification_notes": "Vérifié"}).status_code
        == 409
    )  # action not done
    tenant_a.ok("patch", f"/quality/actions/{action['id']}", {"status": "done"})
    tenant_a.ok("post", f"/quality/non-conformities/{nc['id']}/close", {"verification_notes": "Humidité 10 %"})
    check(tenant_a, plan, lot_id, "10.2")
    decision = tenant_a.ok("post", f"/quality/lots/{lot_id}/decision", {"decision": "released"})
    assert decision["previous_status"] == "quarantine"
    assert tenant_a.ok("get", f"/stock/lots/{lot_id}")["quality_status"] == "released"
    logs = tenant_a.ok("get", "/company/audit-logs?action=quality.lot_released")["items"]
    assert logs


def test_only_quality_release_permission_can_release(tenant_a: Tenant, client):
    item = make_item(tenant_a, "QC-2", requires_quality_release=True)
    lot_id = receive(tenant_a, make_supplier(tenant_a, "FQ3"), item, "5")["lines"][0]["lot_id"]
    for role in ("operator", "production_manager", "storekeeper"):
        h = tenant_a.add_user(role)
        r = client.post(f"/api/v1/quality/lots/{lot_id}/decision", headers=h, json={"decision": "released"})
        assert r.status_code == 403, role
    qm = tenant_a.add_user("quality_manager")
    r = client.post(f"/api/v1/quality/lots/{lot_id}/decision", headers=qm, json={"decision": "released"})
    assert r.status_code == 201


def test_reject_requires_reason_and_is_final(tenant_a: Tenant):
    item = make_item(tenant_a, "QC-3", requires_quality_release=True)
    lot_id = receive(tenant_a, make_supplier(tenant_a, "FQ4"), item, "5")["lines"][0]["lot_id"]
    assert tenant_a.post(f"/quality/lots/{lot_id}/decision", {"decision": "rejected"}).status_code == 422
    tenant_a.ok("post", f"/quality/lots/{lot_id}/decision", {"decision": "rejected", "reason": "Moisissures"})
    assert tenant_a.post(f"/quality/lots/{lot_id}/decision", {"decision": "released"}).status_code == 409


def test_plan_checkpoint_validation(tenant_a: Tenant):
    r = tenant_a.post(
        "/quality/plans",
        {"code": "BAD", "name": "x", "stage": "reception", "checkpoints": [{"name": "pH", "value_type": "numeric"}]},
    )
    assert r.status_code == 422


def test_complaint_major_creates_nc(tenant_a: Tenant):
    c = tenant_a.ok("post", "/quality/complaints", {"description": "Goût anormal", "severity": "major"})
    assert c["number"].startswith("RCL-") and c["non_conformity_id"]


def test_quality_isolation(tenant_a: Tenant, tenant_b: Tenant):
    d = setup_recipe(tenant_a, "QISO")
    order = create_order(tenant_a, d, "10")
    out = tenant_a.ok("post", f"/production/orders/{order['id']}/outputs", {"quantity": "5"})
    assert (
        tenant_b.post(
            f"/quality/lots/{out['lot_id']}/decision", {"decision": "rejected", "reason": "sabotage"}
        ).status_code
        == 404
    )
    nc = tenant_a.ok("post", "/quality/non-conformities", {"severity": "minor", "title": "Test isolation"})
    assert tenant_b.get(f"/quality/non-conformities/{nc['id']}").status_code == 404
    plan_b = tenant_b.ok("get", "/quality/plans")[0]
    r = tenant_a.post(
        "/quality/checks",
        {
            "plan_id": plan_b["id"],
            "lot_id": out["lot_id"],
            "results": [{"checkpoint_id": plan_b["checkpoints"][0]["id"], "numeric_value": "1"}],
        },
    )
    assert r.status_code == 404
