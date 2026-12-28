# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Celery tasks for storyboard generation."""

import uuid

from app.workers.celery_app import celery_app


@celery_app.task(name="storyboard.generate_scene")  # type: ignore[untyped-decorator]
def generate_scene(task_id: str) -> None:
    from app.modules.v1.storyboard.storyboard_gen import run_generate_scene

    run_generate_scene(uuid.UUID(str(task_id)))
