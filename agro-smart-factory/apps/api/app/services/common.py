"""Cross-cutting helpers: tenant-safe lookups, pagination, document numbering, audit trail."""

import uuid
from datetime import UTC, datetime
from typing import Any, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.context import TenantContext
from app.core.errors import NotFound, ValidationFailed
from app.models.identity import AuditLog, DocumentSequence, User, UserMembership

T = TypeVar("T")

NUMBER_PREFIXES = {
    "production_order": "OF",
    "receipt": "REC",
    "purchase_order": "BC",
    "inventory": "INV",
    "non_conformity": "NC",
    "complaint": "RCL",
    "sales_order": "CMD",
    "shipment": "BL",
    "invoice": "FAC",
    "maintenance_order": "MNT",
    "lot": "LOT",
}


def get_owned(ctx: TenantContext, model: type[T], obj_id: uuid.UUID, label: str = "Ressource") -> T:
    """Fetch by id AND tenant (defense in depth on top of RLS). Unknown or foreign → 404."""
    obj = ctx.db.scalars(
        select(model).where(model.id == obj_id, model.tenant_id == ctx.tenant_id)  # type: ignore[attr-defined]
    ).first()
    if obj is None or getattr(obj, "deleted_at", None) is not None:
        raise NotFound(f"{label} introuvable")
    return obj


def paginate(db: Session, stmt: Select[Any], page: int, page_size: int) -> dict[str, Any]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = list(db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).unique())
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def next_number(ctx: TenantContext, key: str) -> str:
    """Gapless, concurrency-safe per-tenant number: PREFIX-YYYY-00001."""
    year = datetime.now(UTC).year
    seq_key = f"{key}:{year}"
    seq = ctx.db.scalars(
        select(DocumentSequence)
        .where(DocumentSequence.tenant_id == ctx.tenant_id, DocumentSequence.key == seq_key)
        .with_for_update()
    ).first()
    if seq is None:
        seq = DocumentSequence(tenant_id=ctx.tenant_id, key=seq_key, next_value=1)
        ctx.db.add(seq)
        ctx.db.flush()
    value = seq.next_value
    seq.next_value = value + 1
    ctx.db.flush()
    prefix = NUMBER_PREFIXES.get(key, key.upper()[:4])
    return f"{prefix}-{year}-{value:05d}"


def audit(
    db: Session,
    action: str,
    *,
    tenant_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            details=details or {},
            ip_address=ip_address,
        )
    )


def audit_ctx(ctx: TenantContext, action: str, entity_type: str, entity_id: Any, **details: Any) -> None:
    audit(
        ctx.db,
        action,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        details={
            k: (str(v) if not isinstance(v, int | float | bool | type(None) | str) else v) for k, v in details.items()
        },
        ip_address=ctx.ip_address,
    )


def check_member(ctx: TenantContext, user_id: uuid.UUID | None) -> None:
    """A user reference (sales rep, assignee, responsible) must be an active member of the current company."""
    if user_id is None:
        return
    found = ctx.db.scalar(
        select(func.count())
        .select_from(UserMembership)
        .join(User, User.id == UserMembership.user_id)
        .where(
            UserMembership.user_id == user_id,
            UserMembership.company_id == ctx.tenant_id,
            UserMembership.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    if not found:
        raise ValidationFailed("Utilisateur inconnu dans cette entreprise")
