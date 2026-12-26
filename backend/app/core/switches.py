# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Runtime business kill-switch registry and helpers.

Moderation, audit, login and read APIs are intentionally not switchable:
disabling them would break compliance trails, operator access or lock users out.
Tenant freeze and provider/model/route ``enabled`` flags remain separate controls.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError


@dataclass(frozen=True)
class SwitchDefinition:
    key: str
    name: str
    name_en: str
    category: str
    description: str
    default_enabled: bool = True


SWITCHES: tuple[SwitchDefinition, ...] = (
    SwitchDefinition(
        key="registration",
        name="新用户注册",
        name_en="User registration",
        category="acquisition",
        description="允许新用户注册账号并创建个人空间",
    ),
    SwitchDefinition(
        key="tenant_creation",
        name="创建团队/企业租户",
        name_en="Tenant creation",
        category="workspace",
        description="允许创建新的团队或企业租户",
    ),
    SwitchDefinition(
        key="member_invite",
        name="成员邀请",
        name_en="Member invites",
        category="workspace",
        description="允许向租户邀请新成员并发送邀请邮件",
    ),
    SwitchDefinition(
        key="file_upload",
        name="文件上传",
        name_en="File uploads",
        category="content",
        description="允许上传预签名与上传完成确认",
    ),
    SwitchDefinition(
        key="llm_generation",
        name="LLM 剧本/分镜生成",
        name_en="LLM generation",
        category="ai",
        description="允许剧本结构化与分镜生成的 LLM 调用",
    ),
    SwitchDefinition(
        key="asr_captions",
        name="语音识别字幕",
        name_en="ASR captions",
        category="ai",
        description="允许视频语音识别并生成字幕",
    ),
    SwitchDefinition(
        key="video_export",
        name="视频导出渲染",
        name_en="Video export rendering",
        category="content",
        description="允许创建并执行视频导出渲染任务",
    ),
    SwitchDefinition(
        key="billing_hold",
        name="计费预扣",
        name_en="Billing holds",
        category="billing",
        description="允许为新任务预扣计费额度；结算与释放不受限",
    ),
)

_BY_KEY: dict[str, SwitchDefinition] = {item.key: item for item in SWITCHES}


def get_definition(key: str) -> SwitchDefinition:
    definition = _BY_KEY.get(key)
    if definition is None:
        raise AppError("SWITCH_NOT_FOUND", "Unknown feature switch", 404)
    return definition


def _state(
    definition: SwitchDefinition, row: Mapping[Any, Any] | None
) -> dict[str, Any]:
    if row is None:
        return {
            "key": definition.key,
            "name": definition.name,
            "name_en": definition.name_en,
            "category": definition.category,
            "description": definition.description,
            "default_enabled": definition.default_enabled,
            "enabled": definition.default_enabled,
            "reason": None,
            "updated_by": None,
            "updated_at": None,
        }
    return {
        "key": definition.key,
        "name": definition.name,
        "name_en": definition.name_en,
        "category": definition.category,
        "description": definition.description,
        "default_enabled": definition.default_enabled,
        "enabled": bool(row["enabled"]),
        "reason": row["reason"],
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"],
    }


def is_enabled(session: Session, key: str) -> bool:
    definition = _BY_KEY.get(key)
    if definition is None:
        raise ValueError(f"Unknown feature switch: {key!r}")
    value = session.execute(
        text("SELECT enabled FROM erik_feature_switch WHERE key = :key"), {"key": key}
    ).scalar_one_or_none()
    if value is None:
        return definition.default_enabled
    return bool(value)


def assert_enabled(session: Session, key: str) -> None:
    if not is_enabled(session, key):
        raise AppError(
            "FEATURE_DISABLED",
            f"Feature {key!r} is currently disabled",
            503,
            details={"switch": key},
        )


def list_states(session: Session) -> list[dict[str, Any]]:
    rows = {
        row["key"]: row
        for row in session.execute(
            text(
                "SELECT key, enabled, reason, updated_by, updated_at "
                "FROM erik_feature_switch"
            )
        ).mappings()
    }
    return [_state(definition, rows.get(definition.key)) for definition in SWITCHES]


def set_state(
    session: Session,
    key: str,
    *,
    enabled: bool,
    reason: str | None,
    actor_id: uuid.UUID | None,
) -> dict[str, Any]:
    definition = get_definition(key)
    row = session.execute(
        text(
            "INSERT INTO erik_feature_switch (key, enabled, reason, updated_by) "
            "VALUES (:key, :enabled, :reason, :actor_id) "
            "ON CONFLICT (key) DO UPDATE SET enabled = EXCLUDED.enabled, "
            "reason = EXCLUDED.reason, updated_by = EXCLUDED.updated_by, "
            "updated_at = now() "
            "RETURNING key, enabled, reason, updated_by, updated_at"
        ),
        {
            "key": key,
            "enabled": enabled,
            "reason": reason,
            "actor_id": actor_id,
        },
    ).mappings().one()
    return _state(definition, row)


__all__ = [
    "SWITCHES",
    "SwitchDefinition",
    "assert_enabled",
    "get_definition",
    "is_enabled",
    "list_states",
    "set_state",
]
