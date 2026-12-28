# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Episode preflight validation framework (pure read, no side effects).

Downstream plans append checks via ``register_check`` at import time. Checks are
duck-typed: they receive ``(session, tenant_id, episode)`` where ``episode`` is
the project module's ``Episode`` instance, and return a list of ``Blocker``.
Optional credit estimates register via ``register_estimate`` and are summed for
``PreflightResult.estimated_credits`` (defaults to zero).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError

Action = Literal["generate", "render"]


class Blocker(BaseModel):
    code: str
    shot_id: uuid.UUID | None = None
    message: str


class PreflightResult(BaseModel):
    blockers: list[Blocker]
    warnings: list[str]
    estimated_credits: Decimal
    available_credits: Decimal


CheckFn = Callable[[Session, uuid.UUID, Any], list[Blocker]]
EstimateFn = Callable[[Session, uuid.UUID, Any], Decimal]

_CHECKS: dict[Action, list[CheckFn]] = {"generate": [], "render": []}
_ESTIMATES: dict[Action, list[EstimateFn]] = {"generate": [], "render": []}


def register_check(action: Action, fn: CheckFn) -> None:
    """Append a check for ``action``; checks run in registration order."""
    if action not in _CHECKS:
        raise ValueError(f"Unknown preflight action: {action!r}")
    _CHECKS[action].append(fn)


def register_estimate(action: Action, fn: EstimateFn) -> None:
    """Append a credit estimator for ``action``; results are summed."""
    if action not in _ESTIMATES:
        raise ValueError(f"Unknown preflight action: {action!r}")
    _ESTIMATES[action].append(fn)


def clear_checks(action: Action | None = None) -> None:
    """Unregister checks and estimators for one action (or all when None)."""
    actions = list(_CHECKS) if action is None else [action]
    for key in actions:
        if key not in _CHECKS:
            raise ValueError(f"Unknown preflight action: {key!r}")
        _CHECKS[key].clear()
        _ESTIMATES[key].clear()


def _builtin_blockers(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID, script_status: str
) -> list[Blocker]:
    params = {"tid": tenant_id, "eid": episode_id}
    blockers: list[Blocker] = []
    if script_status != "confirmed":
        blockers.append(
            Blocker(
                code="SCRIPT_NOT_CONFIRMED",
                message="Episode script must be confirmed before generation",
            )
        )
    scene_count = session.scalar(
        text(
            "SELECT count(*) FROM erik_scene "
            "WHERE tenant_id = :tid AND episode_id = :eid AND deleted_at IS NULL"
        ),
        params,
    )
    if not scene_count:
        blockers.append(Blocker(code="NO_SCENES", message="Episode has no scenes"))
    shot_count = session.scalar(
        text(
            "SELECT count(*) FROM erik_shot s "
            "JOIN erik_scene sc ON sc.id = s.scene_id AND sc.tenant_id = s.tenant_id "
            "WHERE s.tenant_id = :tid AND s.episode_id = :eid "
            "AND s.deleted_at IS NULL AND sc.deleted_at IS NULL"
        ),
        params,
    )
    if not shot_count:
        blockers.append(Blocker(code="NO_SHOTS", message="Episode has no shots"))
    orphan_ids: list[uuid.UUID] = list(
        session.execute(
            text(
                "SELECT s.id FROM erik_shot s "
                "JOIN erik_scene sc ON sc.id = s.scene_id AND sc.tenant_id = s.tenant_id "
                "WHERE s.tenant_id = :tid AND s.episode_id = :eid "
                "AND s.deleted_at IS NULL AND sc.deleted_at IS NOT NULL "
                "ORDER BY s.order_no, s.id"
            ),
            params,
        )
        .scalars()
        .all()
    )
    for shot_id in orphan_ids:
        blockers.append(
            Blocker(
                code="DELETED_PARENT_REFERENCE",
                shot_id=shot_id,
                message="Shot references a soft-deleted scene",
            )
        )
    return blockers


def validate_episode(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    action: Action,
) -> PreflightResult:
    """Validate an alive episode for ``action``; pure read, raises 404/422."""
    # Lazy imports keep app.main importable without runtime settings/env.
    from app.modules.v1.billing.service import available_credits as _available_credits
    from app.modules.v1.project import _episode_service

    # Episodes of a soft-deleted project also resolve to 404 here.
    episode = _episode_service.get_episode(session, tenant_id, episode_id)
    if action not in _CHECKS:
        raise AppError("VALIDATION_ERROR", "action must be 'generate' or 'render'", 422)
    blockers = _builtin_blockers(session, tenant_id, episode_id, episode.script_status)
    for check in _CHECKS[action]:
        blockers.extend(check(session, tenant_id, episode))
    estimated = Decimal("0")
    for estimator in _ESTIMATES[action]:
        estimated += estimator(session, tenant_id, episode)
    return PreflightResult(
        blockers=blockers,
        warnings=[],
        estimated_credits=estimated,
        available_credits=_available_credits(session, tenant_id),
    )
