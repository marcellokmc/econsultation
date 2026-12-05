"""Transactional outbox: events emitted with business changes, signed webhooks, retries, isolation."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import session_scope
from app.models.operations import IntegrationEvent
from app.services import integrations
from tests.conftest import Tenant
from tests.helpers import make_item, make_supplier, receive

SECRET = "test-signing-secret-synthetic"  # noqa: S105 - synthetic test value


def events(t: Tenant, event_type: str | None = None) -> list[IntegrationEvent]:
    with session_scope(uuid.UUID(t.id)) as db:
        q = select(IntegrationEvent).order_by(IntegrationEvent.created_at)
        if event_type:
            q = q.where(IntegrationEvent.event_type == event_type)
        rows = list(db.scalars(q))
        db.expunge_all()
    return rows


def configure(monkeypatch: pytest.MonkeyPatch, **values: Any) -> None:
    patched = get_settings().model_copy(update=values)
    monkeypatch.setattr(integrations, "get_settings", lambda: patched)


def reject_lot(t: Tenant, code: str) -> str:
    item = make_item(t, code, requires_quality_release=True)
    lot_id = receive(t, make_supplier(t, f"S{code}"), item, "5")["lines"][0]["lot_id"]
    t.ok("post", f"/quality/lots/{lot_id}/decision", {"decision": "rejected", "reason": "Moisissures"})
    return lot_id


def test_business_changes_emit_events_in_same_transaction(tenant_a: Tenant):
    lot_id = reject_lot(tenant_a, "INT-1")
    nc = tenant_a.ok("post", "/quality/non-conformities", {"severity": "critical", "title": "Corps étranger"})
    decisions = [e for e in events(tenant_a, "quality.lot_decision") if e.payload["lot_id"] == lot_id]
    assert len(decisions) == 1
    assert decisions[0].payload["decision"] == "rejected" and decisions[0].status == "pending"
    created = [e for e in events(tenant_a, "quality.nc_created") if e.payload["nc_id"] == nc["id"]]
    assert created and created[0].payload["severity"] == "critical" and created[0].payload["actor_id"]


def test_failed_business_change_emits_nothing(tenant_a: Tenant):
    item = make_item(tenant_a, "INT-2", requires_quality_release=True)
    lot_id = receive(tenant_a, make_supplier(tenant_a, "SINT2"), item, "5")["lines"][0]["lot_id"]
    before = len(events(tenant_a, "quality.lot_decision"))
    assert tenant_a.post(f"/quality/lots/{lot_id}/decision", {"decision": "rejected"}).status_code == 422
    assert len(events(tenant_a, "quality.lot_decision")) == before


def test_dispatch_sends_signed_webhook_and_email(tenant_a: Tenant, monkeypatch: pytest.MonkeyPatch):
    reject_lot(tenant_a, "INT-3")
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(204)

    mails: list[tuple[list[str], str]] = []
    monkeypatch.setattr(integrations, "send_email", lambda to, subject, text: mails.append((to, subject)))
    configure(monkeypatch, webhook_url="https://hooks.example.com/asf", webhook_signing_secret=SECRET)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        stats = integrations.dispatch_pending(client=client)
    assert stats["sent"] >= 1 and stats["retry"] == 0
    assert all(e.status == "sent" and e.sent_at for e in events(tenant_a))

    mine = [r for r in received if json.loads(r.content)["tenant"]["id"] == tenant_a.id]
    assert mine
    for r in mine:
        assert integrations.verify(SECRET, r.headers["X-ASF-Timestamp"], r.content, r.headers["X-ASF-Signature"])
        assert not integrations.verify(
            "wrong-secret", r.headers["X-ASF-Timestamp"], r.content, r.headers["X-ASF-Signature"]
        )
        body = json.loads(r.content)
        assert r.headers["X-ASF-Event"] == body["type"] and r.headers["X-ASF-Delivery"] == body["id"]
    # tampered body or stale timestamp are rejected by the reference verifier
    r = mine[0]
    assert not integrations.verify(SECRET, r.headers["X-ASF-Timestamp"], r.content + b" ", r.headers["X-ASF-Signature"])
    old = str(int(r.headers["X-ASF-Timestamp"]) - 3600)
    assert not integrations.verify(SECRET, old, r.content, integrations.sign(SECRET, old, r.content))
    # rejected lot ⇒ e-mail to the company admin
    assert any(tenant_a.admin_email in to and "rejeté" in subject for to, subject in mails)

    # a second pass delivers nothing more (no duplicate)
    received.clear()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        integrations.dispatch_pending(client=client)
    assert not [r for r in received if json.loads(r.content)["tenant"]["id"] == tenant_a.id]


def test_dispatch_retries_with_backoff_then_fails(tenant_a: Tenant, monkeypatch: pytest.MonkeyPatch):
    tenant_a.ok("post", "/quality/non-conformities", {"severity": "minor", "title": "Retry"})
    monkeypatch.setattr(integrations, "send_email", lambda *a: None)
    configure(monkeypatch, webhook_url="https://hooks.example.com/asf", webhook_signing_secret=SECRET)
    failing = httpx.MockTransport(lambda request: httpx.Response(500))
    with httpx.Client(transport=failing) as client:
        integrations.dispatch_pending(client=client)
    ev = events(tenant_a, "quality.nc_created")[-1]
    assert ev.status == "pending" and ev.attempts == 1 and ev.last_error == "HTTP 500"
    assert ev.next_attempt_at > datetime.now(UTC) + timedelta(seconds=90)

    # not due yet ⇒ untouched by the next pass
    with httpx.Client(transport=failing) as client:
        integrations.dispatch_pending(client=client)
    assert events(tenant_a, "quality.nc_created")[-1].attempts == 1

    # last allowed attempt ⇒ failed for good
    with session_scope(uuid.UUID(tenant_a.id)) as db:
        db.execute(
            update(IntegrationEvent)
            .where(IntegrationEvent.id == ev.id)
            .values(attempts=integrations.MAX_ATTEMPTS - 1, next_attempt_at=datetime.now(UTC))
        )
    with httpx.Client(transport=failing) as client:
        integrations.dispatch_pending(client=client)
    final = next(e for e in events(tenant_a) if e.id == ev.id)
    assert final.status == "failed" and final.attempts == integrations.MAX_ATTEMPTS


def test_without_destination_events_are_closed(tenant_a: Tenant, monkeypatch: pytest.MonkeyPatch):
    tenant_a.ok("post", "/quality/non-conformities", {"severity": "minor", "title": "Sans destination"})
    configure(monkeypatch, webhook_url=None, webhook_signing_secret=None)
    integrations.dispatch_pending()
    ev = events(tenant_a, "quality.nc_created")[-1]
    assert ev.status == "sent" and ev.last_error == "no destination"


def test_integration_events_are_tenant_isolated(tenant_a: Tenant, tenant_b: Tenant):
    reject_lot(tenant_a, "INT-ISO")
    a_ids = {e.id for e in events(tenant_a)}
    assert a_ids
    assert not a_ids & {e.id for e in events(tenant_b)}
