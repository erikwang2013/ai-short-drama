# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Celery application with hardened broker, serializer, ack, and queue settings."""

from celery import Celery

from app.core.config import get_settings

TASK_QUEUES = (
    "orchestration",
    "llm",
    "image",
    "video",
    "audio",
    "moderation",
    "check",
    "render",
    "media",
)

celery_app = Celery(
    "ai_short_drama",
    broker=get_settings().RABBITMQ_URL,
    include=[
        "app.workers.tasks.poc",
        "app.workers.tasks.script",
        "app.workers.tasks.storyboard",
        "app.workers.tasks.upload_scan",
        "app.workers.tasks.upload_cleanup",
        "app.workers.tasks.captions",
        "app.workers.tasks.render",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    acks_late=True,
    reject_on_worker_lost=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_default_queue="orchestration",
    task_queues={name: {"exchange": name, "routing_key": name} for name in TASK_QUEUES},
    task_routes={
        **{f"app.workers.tasks.{name}.*": {"queue": name} for name in TASK_QUEUES},
        "poc.process": {"queue": "orchestration"},
        "script.structure_episode": {"queue": "llm"},
        "script.*": {"queue": "llm"},
        "storyboard.generate_scene": {"queue": "llm"},
        "storyboard.*": {"queue": "llm"},
        "upload.scan": {"queue": "moderation"},
        "captions.transcribe": {"queue": "audio"},
        "captions.*": {"queue": "audio"},
        "render.export": {"queue": "render"},
        "render.*": {"queue": "render"},
    },
    beat_schedule={
        "upload-cleanup-pending": {
            "task": "upload.cleanup_pending",
            "schedule": 1800.0,
        },
    },
)
