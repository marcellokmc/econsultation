"""Database engine, declarative base, common mixins and tenant-scoped sessions."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import DateTime, ForeignKey, MetaData, Numeric, create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, declared_attr, mapped_column, sessionmaker

from app.core.config import get_settings

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

Qty = Numeric(18, 4)
Money = Numeric(18, 2)


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map = {Decimal: Qty, datetime: DateTime(timezone=True)}


class UUIDPk:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class SoftDelete:
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)


class TenantMixin:
    """Every business table carries tenant_id. RLS policies are created in migrations."""

    @declared_attr
    def tenant_id(cls) -> Mapped[uuid.UUID]:  # noqa: N805
        return mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"), index=True, nullable=False)


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    return create_engine(s.database_url, pool_size=s.db_pool_size, pool_pre_ping=True, future=True)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=True)


_SET_TENANT_SQL = text("SELECT set_config('app.tenant_id', :t, true)")


@event.listens_for(Session, "after_begin")
def _apply_tenant_on_begin(session: Session, _transaction: object, connection: object) -> None:
    """Re-apply the tenant at the start of EVERY transaction of the session.

    set_config(..., true) is transaction-local, so a commit inside a request would otherwise
    drop the tenant binding and RLS would hide every row.
    """
    tid = session.info.get("tenant_id")
    connection.execute(_SET_TENANT_SQL, {"t": str(tid) if tid else ""})  # type: ignore[attr-defined]


def set_tenant(session: Session, tenant_id: uuid.UUID | None) -> None:
    """Bind the RLS tenant for this session (current and future transactions)."""
    session.info["tenant_id"] = tenant_id
    session.execute(_SET_TENANT_SQL, {"t": str(tenant_id) if tenant_id else ""})


@contextmanager
def session_scope(tenant_id: uuid.UUID | None = None) -> Iterator[Session]:
    """Standalone transactional scope (scripts, jobs, sync worker)."""
    session = get_sessionmaker()()
    try:
        set_tenant(session, tenant_id)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
