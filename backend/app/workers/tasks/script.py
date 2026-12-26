# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Celery tasks for script structuring."""

import uuid

from app.workers.celery_app import celery_app


@celery_app.task(name="script.structure_episode")  # type: ignore[untyped-decorator]
def structure_episode(task_id: str) -> None:
    from app.modules.v1.script.structure_service import run_structure_task

    run_structure_task(uuid.UUID(str(task_id)))
