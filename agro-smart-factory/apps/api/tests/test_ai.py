"""AGRO AI COPILOT: read-only typed tools, permissions, privacy, forecasts, provider loop."""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import get_settings
from app.core.db import session_scope
from app.models.operations import AIAuditLog, Invoice, InvoiceLine
from tests.conftest import Tenant
from tests.helpers import make_item, make_supplier, receive


def _seed_weekly_sales(t: Tenant, item: dict, weeks: int, base: float = 100.0, slope: float = 5.0) -> None:
    """Synthetic invoiced history: one invoice per week, linear growth."""
    cust = t.ok("post", "/catalog/customers", {"code": f"C-{uuid.uuid4().hex[:5]}", "name": "Client synthétique"})
    today = date.today()
    with session_scope(uuid.UUID(t.id)) as db:
        for w in range(weeks):
            qty = Decimal(str(base + slope * w))
            d = today - timedelta(weeks=weeks - w)
            inv = Invoice(
                tenant_id=uuid.UUID(t.id),
                number=f"FAC-SYN-{item['code']}-{w}",
                customer_id=uuid.UUID(cust["id"]),
                issue_date=d,
                total_excl_tax=qty * 10,
                tax_amount=Decimal("0"),
                total_incl_tax=qty * 10,
            )
            db.add(inv)
            db.flush()
            db.add(
                InvoiceLine(
                    tenant_id=uuid.UUID(t.id),
                    invoice_id=inv.id,
                    item_id=uuid.UUID(item["id"]),
                    description="synthétique",
                    quantity=qty,
                    unit_price=Decimal("10"),
                    line_total=qty * 10,
                )
            )


def test_rule_based_chat_answers_from_tools_and_persists(tenant_a: Tenant) -> None:
    sup = make_supplier(tenant_a)
    lait = make_item(tenant_a, "MP-LAIT", unit="L", name="Lait cru", min_stock="500", shelf_life_days=3)
    receive(tenant_a, sup, lait, "120", price="350")
    r = tenant_a.ok("post", "/ai/chat", {"message": "Quels lots arrivent à péremption dans les 15 jours ?"})
    assert r["provider"] == "rule-based"
    assert "Lait cru" in r["answer"] and any(s["tool"] == "get_expiring_lots" for s in r["sources"])
    r2 = tenant_a.ok(
        "post", "/ai/chat", {"message": "Que dois-je réapprovisionner ?", "conversation_id": r["conversation_id"]}
    )
    assert r2["conversation_id"] == r["conversation_id"] and "Lait cru" in r2["answer"]
    conv = tenant_a.ok("get", f"/ai/conversations/{r['conversation_id']}")
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user", "assistant"]
    assert len(tenant_a.ok("get", "/ai/conversations")) == 1
    with session_scope(uuid.UUID(tenant_a.id)) as db:
        logs = db.query(AIAuditLog).all()
        assert len(logs) == 2 and logs[0].tools_called and logs[0].status == "ok"


def test_conversations_are_private(tenant_a: Tenant, tenant_b: Tenant) -> None:
    r = tenant_a.ok("post", "/ai/chat", {"message": "Synthèse de la semaine"})
    other = tenant_a.add_user("director")
    c = tenant_a.client
    assert c.get(f"/api/v1/ai/conversations/{r['conversation_id']}", headers=other).status_code == 404
    assert (
        c.post(
            "/api/v1/ai/chat", headers=other, json={"message": "suite", "conversation_id": r["conversation_id"]}
        ).status_code
        == 404
    )
    assert tenant_b.get(f"/ai/conversations/{r['conversation_id']}").status_code == 404


def test_permissions_filter_tools(tenant_a: Tenant) -> None:
    c = tenant_a.client
    op = tenant_a.add_user("operator")  # no ai.use
    assert c.post("/api/v1/ai/chat", headers=op, json={"message": "stock ?"}).status_code == 403
    sales = tenant_a.add_user("sales")  # ai.use but no finance.read
    r = c.post("/api/v1/ai/chat", headers=sales, json={"message": "Quelle est la marge du mois ?"}).json()
    assert "droits" in r["answer"] and "get_finance_summary" not in r["data"]
    tools = {t["name"] for t in c.get("/api/v1/ai/suggestions", headers=sales).json()["tools"]}
    assert "get_finance_summary" not in tools and "get_sales_analytics" in tools
    with session_scope(uuid.UUID(tenant_a.id)) as db:
        log = db.query(AIAuditLog).order_by(AIAuditLog.created_at.desc()).first()
        assert log is not None and "get_finance_summary" in log.tools_denied


def test_tool_registry_is_read_only_and_closed() -> None:
    from app.ai import tools as ai_tools

    forbidden = ("create", "update", "delete", "release", "approve", "close", "adjust", "sql", "write")
    assert all(not any(w in t.name for w in forbidden) for t in ai_tools.TOOLS)
    assert all(
        not set(t.permissions) & {"quality.release", "recipes.approve", "production.close"} for t in ai_tools.TOOLS
    )


def test_unknown_tool_is_denied(tenant_a: Tenant) -> None:
    from app.ai import tools as ai_tools
    from app.core.context import TenantContext

    with session_scope(uuid.UUID(tenant_a.id)) as db:
        ctx = TenantContext(
            db=db,
            user=None,
            company=SimpleNamespace(id=uuid.UUID(tenant_a.id)),  # type: ignore[arg-type]
            membership=None,
            permissions=frozenset({"stock.read"}),
        )  # type: ignore[arg-type]
        with pytest.raises(ai_tools.ToolDenied):
            ai_tools.execute(ctx, "release_lot", {})
        with pytest.raises(ai_tools.ToolDenied):
            ai_tools.execute(ctx, "get_finance_summary", {"days": 30})


def test_forecast_requires_history(tenant_a: Tenant) -> None:
    item = make_item(tenant_a, "PF-YAO", kind="finished_product", unit="u", name="Yaourt 125 g")
    f = tenant_a.ok("get", f"/ai/forecast/sales?item_id={item['id']}")
    assert f["status"] == "insufficient_data" and f["available_history"] == 0
    _seed_weekly_sales(tenant_a, item, weeks=4)
    f = tenant_a.ok("get", f"/ai/forecast/sales?item_id={item['id']}")
    assert f["status"] == "insufficient_data" and f["required_history"] == get_settings().forecast_min_history_points
    r = tenant_a.ok("post", "/ai/chat", {"message": "Prévision des ventes de PF-YAO"})
    assert "Historique insuffisant" in r["answer"] and r["missing_data"]


def test_sales_forecast_and_material_needs(tenant_a: Tenant) -> None:
    sup = make_supplier(tenant_a, "F-AI")
    sucre = make_item(tenant_a, "MP-SUC", name="Sucre", standard_cost="600")
    jus = make_item(tenant_a, "PF-JUS", kind="finished_product", unit="u", name="Jus de bissap 1 L")
    recipe = tenant_a.ok(
        "post",
        "/recipes",
        {
            "code": "R-JUS",
            "name": "Jus",
            "product_item_id": jus["id"],
            "version": {"batch_quantity": "100", "lines": [{"item_id": sucre["id"], "quantity": "8"}]},
        },
    )
    tenant_a.ok("post", f"/recipe-versions/{recipe['versions'][0]['id']}/approve")
    receive(tenant_a, sup, sucre, "10", price="600")
    _seed_weekly_sales(tenant_a, jus, weeks=12, base=100, slope=10)
    f = tenant_a.ok("get", f"/ai/forecast/sales?item_id={jus['id']}&horizon_days=28")
    assert f["status"] == "ok" and f["trend_per_week"] == pytest.approx(10, abs=0.01)
    assert len(f["forecast"]) == 4 and f["forecast"][0]["quantity"] > 200
    m = tenant_a.ok("get", "/ai/forecast/material_needs?horizon_days=28")
    row = next(x for x in m["materials"] if x["code"] == "MP-SUC")
    expected = f["total_forecast"] / 100 * 8
    assert float(row["need"]) == pytest.approx(expected, rel=0.01)
    assert float(row["to_order"]) == pytest.approx(expected - 10, rel=0.01)


def test_stock_cover_needs_history_and_anomalies(tenant_a: Tenant) -> None:
    c = tenant_a.ok("get", "/ai/forecast/stock")
    assert c["status"] == "insufficient_data"
    a = tenant_a.ok("get", "/ai/anomalies?days=30")
    assert "anomalies" in a and a["checked"]


# ------------------------------------------------------------------ Anthropic provider loop (fake client)


class _FakeMessages:
    def __init__(self, script: list[Any]) -> None:
        self.script = script
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.script.pop(0)


def _resp(stop: str, blocks: list[Any]) -> Any:
    return SimpleNamespace(
        stop_reason=stop, content=blocks, model="fake-model", usage=SimpleNamespace(input_tokens=100, output_tokens=20)
    )


def _tool(name: str, args: dict[str, Any]) -> Any:
    return SimpleNamespace(type="tool_use", id=f"tu_{name}", name=name, input=args)


def _text(t: str) -> Any:
    return SimpleNamespace(type="text", text=t)


@pytest.fixture
def anthropic_enabled(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_anthropic_loop_runs_permitted_tools_and_audits(
    tenant_a: Tenant, anthropic_enabled: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.ai.providers import anthropic_provider

    script = [
        _resp(
            "tool_use",
            [_text("Je consulte."), _tool("get_stock_summary", {}), _tool("get_finance_summary", {"days": 30})],
        ),
        _resp("end_turn", [_text("Le stock est vide.")]),
    ]
    fake = SimpleNamespace(beta=SimpleNamespace(messages=_FakeMessages(script)))
    monkeypatch.setattr(anthropic_provider.anthropic, "Anthropic", lambda **kw: fake)
    sales = tenant_a.add_user("sales")  # no finance.read
    r = tenant_a.client.post("/api/v1/ai/chat", headers=sales, json={"message": "Où en est le stock ?"}).json()
    assert r["provider"] == "anthropic" and r["answer"] == "Le stock est vide."
    calls = fake.beta.messages.calls
    assert len(calls) == 2
    sent_tools = {t["name"] for t in calls[0]["tools"]}
    assert "get_finance_summary" not in sent_tools  # never offered
    assert calls[0]["fallbacks"] == "default" and calls[0]["model"] == get_settings().anthropic_model
    results = calls[1]["messages"][-1]["content"]
    assert [x["is_error"] for x in results] == [False, True]  # both results in ONE user message
    with session_scope(uuid.UUID(tenant_a.id)) as db:
        log = db.query(AIAuditLog).one()
        assert log.provider == "anthropic" and log.input_tokens == 200 and "get_finance_summary" in log.tools_denied


def test_provider_error_falls_back_to_local_engine(
    tenant_a: Tenant, anthropic_enabled: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.ai.providers import anthropic_provider
    from app.ai.providers.base import ProviderError

    class Boom:
        def create(self, **kw: Any) -> Any:
            raise ProviderError("Fournisseur IA injoignable")

    monkeypatch.setattr(
        anthropic_provider.anthropic, "Anthropic", lambda **kw: SimpleNamespace(beta=SimpleNamespace(messages=Boom()))
    )
    r = tenant_a.ok("post", "/ai/chat", {"message": "Synthèse de la semaine"})
    assert r["provider"] == "rule-based" and "indisponible" in r["answer"]
    with session_scope(uuid.UUID(tenant_a.id)) as db:
        assert db.query(AIAuditLog).one().status == "error"


# ------------------------------------------------------------------ OpenAI provider loop (fake client)


class _OAIMessage(SimpleNamespace):
    def model_dump(self, exclude_none: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            out["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.function.name, "arguments": c.function.arguments},
                }
                for c in self.tool_calls
            ]
        return out


def _oai(content: str | None, calls: list[tuple[str, str]] | None = None) -> Any:
    tool_calls = [
        SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name=n, arguments=a))
        for i, (n, a) in enumerate(calls or [])
    ]
    return SimpleNamespace(
        choices=[SimpleNamespace(message=_OAIMessage(content=content, tool_calls=tool_calls or None))],
        usage=SimpleNamespace(prompt_tokens=50, completion_tokens=10),
    )


def test_openai_loop_respects_permissions_and_bad_arguments(tenant_a: Tenant, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai.providers import openai_provider

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("OPENAI_MODEL", "fake-openai-model")
    get_settings.cache_clear()
    try:
        script = [
            _oai(
                None,
                [("get_stock_summary", "{}"), ("get_finance_summary", '{"days": 30}'), ("get_stock_summary", "{oops")],
            ),
            _oai("Stock consulté."),
        ]
        completions = _FakeMessages(script)
        fake = SimpleNamespace(chat=SimpleNamespace(completions=completions))
        monkeypatch.setattr(openai_provider.openai, "OpenAI", lambda **kw: fake)
        sales = tenant_a.add_user("sales")  # no finance.read
        r = tenant_a.client.post("/api/v1/ai/chat", headers=sales, json={"message": "Où en est le stock ?"}).json()
        assert r["provider"] == "openai" and r["answer"] == "Stock consulté."
        first, second = completions.calls
        assert first["model"] == "fake-openai-model"
        assert "get_finance_summary" not in {t["function"]["name"] for t in first["tools"]}
        tool_msgs = [m for m in second["messages"] if m.get("role") == "tool"]
        assert len(tool_msgs) == 3
        assert "Arguments JSON invalides" in tool_msgs[2]["content"]
        with session_scope(uuid.UUID(tenant_a.id)) as db:
            log = db.query(AIAuditLog).one()
            assert log.provider == "openai" and log.input_tokens == 100
            assert "get_finance_summary" in log.tools_denied
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "question",
    [
        "Y a-t-il des anomalies ce mois ?",
        "Quels besoins en matières premières pour 30 jours ?",
        "Combien de jours de couverture de stock ?",
        "Prévision des ventes du mois prochain",
        "Quels lots arrivent à péremption ?",
        "Quels articles faut-il commander ?",
        "Traçabilité du lot LOT-INCONNU",
        "Rapport de l'OF-2026-9999",
        "Ordres de fabrication en cours",
        "Non-conformités qualité ouvertes",
        "Coût de revient et marge",
        "Chiffre d'affaires et clients",
        "Pannes machines et MTBF",
        "Consommation d'électricité et déchets",
        "Où en est le stock ?",
        "Bonjour",
    ],
)
def test_rule_based_engine_answers_every_intent(tenant_a: Tenant, question: str) -> None:
    r = tenant_a.ok("post", "/ai/chat", {"message": question})
    assert r["provider"] == "rule-based" and r["answer"].strip()


def test_rule_based_engine_never_leaks_denied_data(tenant_a: Tenant) -> None:
    sales = tenant_a.add_user("sales")  # ai.use without finance.read
    r = tenant_a.client.post("/api/v1/ai/chat", headers=sales, json={"message": "Coût de revient et marge"}).json()
    assert r["provider"] == "rule-based"
    assert all(s["tool"] != "get_finance_summary" for s in r["sources"])
