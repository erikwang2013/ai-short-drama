# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Soft-delete mixin and tenant-scoped alive-row lookup."""

import uuid
from datetime import datetime
from typing import Any, Self, TypeVar

from sqlalchemy import DateTime, Select, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.errors import AppError

T = TypeVar("T", bound="SoftDeleteMixin")


class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @classmethod
    def alive(cls) -> Select[Self]:
        return select(cls).where(cls.deleted_at.is_(None))


def get_alive_or_404(
    session: Session,
    model: type[T],
    id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> T:
    entity: Any = model
    row: T | None = session.scalar(
        model.alive().where(entity.id == id, entity.tenant_id == tenant_id)
    )
    if row is None:
        raise AppError("NOT_FOUND", f"{model.__name__} not found", 404)
    return row
