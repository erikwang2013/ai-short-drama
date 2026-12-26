# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Celery tasks for video export rendering."""

import uuid

from app.workers.celery_app import celery_app


@celery_app.task(name="render.export", bind=True)  # type: ignore[untyped-decorator]
def export_video(self: object, job_id: str) -> None:
    from app.core.config import get_settings
    from app.modules.v1.render.export_service import run_export_job

    state = run_export_job(uuid.UUID(str(job_id)))
    if state == "busy":
        retry = getattr(self, "retry")
        raise retry(
            countdown=max(1, int(get_settings().RENDER_JOB_LEASE_S)),
            max_retries=None,
        )
