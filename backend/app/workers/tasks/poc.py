# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""PoC task exercising acks_late redelivery and idempotent DB writes."""

import re
import time

from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.workers.celery_app import celery_app

SCHEMA_RE = re.compile(r"^[a-z][a-z0-9_]*$")
SLEEP_SECONDS = 2.0


@celery_app.task(name="poc.process")  # type: ignore[untyped-decorator]
def process(schema: str, task_id: str) -> None:
    if not SCHEMA_RE.fullmatch(schema):
        raise ValueError(f"invalid schema name: {schema!r}")
    engine = create_engine(
        get_settings().DATABASE_URL,
        connect_args={"prepare_threshold": None},
        pool_size=1,
        max_overflow=0,
    )
    try:
        # First attempt inserts the row; a redelivery CAS-updates the same row.
        with engine.begin() as conn:
            conn.execute(
                text(
                    f'INSERT INTO "{schema}".poc_done (id, attempts) VALUES (:id, 1) '
                    "ON CONFLICT (id) DO UPDATE SET attempts = poc_done.attempts + 1"
                ),
                {"id": task_id},
            )
        time.sleep(SLEEP_SECONDS)
        with engine.begin() as conn:
            conn.execute(
                text(f'UPDATE "{schema}".poc_done SET completed_at = now() WHERE id = :id'),
                {"id": task_id},
            )
    finally:
        engine.dispose()
