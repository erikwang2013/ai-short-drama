# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""SQLAlchemy engine, session factory and tenant-scoped RLS transaction context."""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def _database_url() -> str:
    # Prefer the plain env var so importing model modules does not require every
    # Settings field to be present (unit tests import models without full env).
    return os.environ.get("DATABASE_URL") or get_settings().DATABASE_URL


engine: Engine = create_engine(
    _database_url(),
    # PgBouncer transaction pooling breaks server-side prepared statements.
    # Keep connectivity failures short so readiness probes and API threads do not hang.
    connect_args={"prepare_threshold": None, "connect_timeout": 3},
    pool_pre_ping=True,
)

SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine, autoflush=False, expire_on_commit=False
)


@contextmanager
def with_tenant(tenant_id: str | uuid.UUID) -> Iterator[Session]:
    """Run one transaction as the RLS-enforced app_rls role scoped to tenant_id."""
    tid = str(uuid.UUID(str(tenant_id)))
    with SessionLocal() as session:
        try:
            # SET LOCAL ROLE must come first so the tenant GUC and all queries are
            # evaluated as the non-privileged role; SET statements cannot be bound,
            # so set_config(..., true) sets app.tenant_id transaction-locally.
            session.execute(text("SET LOCAL ROLE app_rls"))
            session.execute(
                text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": tid}
            )
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
