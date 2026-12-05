"""Integrations: transactional outbox → signed webhooks (n8n, ERP…) and e-mail alerts.

- `emit()` writes an IntegrationEvent in the SAME transaction as the business change.
- `dispatch_pending()` (run by `python -m app.scripts.dispatch_events`, cron or worker) delivers events with
  exponential back-off. A webhook is signed: header `X-ASF-Signature: sha256=<hex>` = HMAC-SHA256 of
  `<X-ASF-Timestamp>.<raw body>` with WEBHOOK_SIGNING_SECRET. Receivers must verify it and reject old timestamps.
- Payloads carry identifiers and business facts, never recipe formulations nor personal salary data.
"""

import hashlib
import hmac
import json
import logging
import smtplib
import time
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.context import TenantContext
from app.core.db import session_scope
from app.models.identity import Company, Role, User, UserMembership
from app.models.operations import IntegrationEvent

logger = logging.getLogger("asf.integrations")


def to_jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


MAX_ATTEMPTS = 8
# Events that also trigger an e-mail to the company administrators (when SMTP is configured).
EMAIL_EVENTS = {"quality.nc_created": "critical", "quality.lot_decision": "rejected"}


def emit(ctx: TenantContext, event_type: str, payload: dict[str, Any]) -> None:
    ctx.db.add(
        IntegrationEvent(
            tenant_id=ctx.tenant_id, event_type=event_type, payload=to_jsonable({**payload, "actor_id": ctx.user_id})
        )
    )


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def verify(secret: str, timestamp: str, body: bytes, signature: str, tolerance_s: int = 300) -> bool:
    """Reference verification for receivers (also used in tests)."""
    if abs(time.time() - int(timestamp)) > tolerance_s:
        return False
    return hmac.compare_digest(sign(secret, timestamp, body), signature)


def _envelope(event: IntegrationEvent, company: Company) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "type": event.event_type,
        "occurred_at": event.created_at.isoformat(),
        "tenant": {"id": str(company.id), "name": company.name},
        "data": event.payload,
    }


def _send_webhook(client: httpx.Client, url: str, secret: str, envelope: dict[str, Any]) -> None:
    body = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode()
    ts = str(int(time.time()))
    r = client.post(
        url,
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-ASF-Event": envelope["type"],
            "X-ASF-Delivery": envelope["id"],
            "X-ASF-Timestamp": ts,
            "X-ASF-Signature": sign(secret, ts, body),
        },
    )
    if r.status_code >= 300:
        raise RuntimeError(f"HTTP {r.status_code}")


def _needs_email(event: IntegrationEvent) -> bool:
    expected = EMAIL_EVENTS.get(event.event_type)
    if expected is None:
        return False
    return event.payload.get("severity") == expected or event.payload.get("decision") == expected


def _admin_emails(db: Any, company_id: uuid.UUID) -> list[str]:
    rows = db.execute(
        select(User.email)
        .join(UserMembership, UserMembership.user_id == User.id)
        .join(Role, Role.id == UserMembership.role_id)
        .where(
            UserMembership.company_id == company_id,
            Role.code.in_(("company_admin", "quality_manager")),
            User.is_active.is_(True),
        )
    ).all()
    return sorted({r[0] for r in rows})


def send_email(to: list[str], subject: str, text: str) -> None:
    s = get_settings()
    if not (s.smtp_host and s.smtp_from and to):
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, ", ".join(to), subject
    msg.set_content(text)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        if s.smtp_user and s.smtp_password:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


def _email_text(event: IntegrationEvent, company: Company) -> tuple[str, str]:
    p = event.payload
    if event.event_type == "quality.nc_created":
        return (
            f"[{company.name}] Non-conformité critique {p.get('number')}",
            f"Une non-conformité critique a été enregistrée : {p.get('title')}.\n"
            f"Source : {p.get('source')}. Traitez-la dans AGRO SMART FACTORY > Qualité.",
        )
    return (
        f"[{company.name}] Lot {p.get('lot_number')} rejeté",
        f"Le lot {p.get('lot_number')} a été rejeté. Motif : {p.get('reason') or '—'}.",
    )


def dispatch_pending(limit: int = 200, client: httpx.Client | None = None) -> dict[str, int]:
    """Deliver due events for every active tenant. Safe to run concurrently (row locks, SKIP LOCKED)."""
    s = get_settings()
    stats = {"sent": 0, "retry": 0, "failed": 0, "skipped": 0}
    own_client = client is None
    http = client or httpx.Client(timeout=10.0)
    try:
        with session_scope() as db:
            companies = list(db.scalars(select(Company).where(Company.status == "active")))
        for company in companies:
            with session_scope(company.id) as db:
                events = list(
                    db.scalars(
                        select(IntegrationEvent)
                        .where(
                            IntegrationEvent.status == "pending", IntegrationEvent.next_attempt_at <= datetime.now(UTC)
                        )
                        .order_by(IntegrationEvent.created_at)
                        .limit(limit)
                        .with_for_update(skip_locked=True)
                    )
                )
                admins = _admin_emails(db, company.id) if any(_needs_email(e) for e in events) else []
                for ev in events:
                    try:
                        if s.webhook_url and s.webhook_signing_secret:
                            _send_webhook(http, s.webhook_url, s.webhook_signing_secret, _envelope(ev, company))
                        elif not _needs_email(ev):
                            stats["skipped"] += 1
                            ev.status, ev.sent_at, ev.last_error = "sent", datetime.now(UTC), "no destination"
                            continue
                        if _needs_email(ev):
                            send_email(admins, *_email_text(ev, company))
                        ev.status, ev.sent_at, ev.last_error = "sent", datetime.now(UTC), None
                        stats["sent"] += 1
                    except Exception as exc:  # network / receiver errors: retry with back-off
                        ev.attempts += 1
                        ev.last_error = str(exc)[:500]
                        if ev.attempts >= MAX_ATTEMPTS:
                            ev.status = "failed"
                            stats["failed"] += 1
                        else:
                            ev.next_attempt_at = datetime.now(UTC) + timedelta(minutes=2**ev.attempts)
                            stats["retry"] += 1
                        logger.warning(
                            "integration_delivery_failed",
                            extra={"event_id": str(ev.id), "attempts": ev.attempts, "error": ev.last_error},
                        )
    finally:
        if own_client:
            http.close()
    return stats
