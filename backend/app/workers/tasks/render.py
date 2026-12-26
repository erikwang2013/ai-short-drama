# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Celery tasks for video export rendering."""

import uuid

from app.workers.celery_app import celery_app


@celery_app.task(name="render.export")  # type: ignore[untyped-decorator]
def export_video(job_id: str) -> None:
    from app.modules.v1.render.export_service import run_export_job

    run_export_job(uuid.UUID(str(job_id)))
