# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""PoC-3: Celery + RabbitMQ hardened config, acks_late redelivery, SKIP LOCKED polling."""

import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_RABBITMQ_URL = "amqp://app:app@127.0.0.1:5672//"
DEFAULT_PG_URL = "postgresql+psycopg://app:app@127.0.0.1:6432/postgres"

RABBITMQ_URL = os.environ.get("TEST_RABBITMQ_URL", DEFAULT_RABBITMQ_URL)
DATABASE_URL = os.environ.get("TEST_DATABASE_URL", DEFAULT_PG_URL)

EXPECTED_QUEUES = {
    "orchestration",
    "llm",
    "image",
    "video",
    "audio",
    "moderation",
    "check",
    "render",
    "media",
}

# get_settings() requires every Settings field; tests run without deployment env.
WORKER_ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": DATABASE_URL,
    "REDIS_URL": "redis://127.0.0.1:6379/0",
    "RABBITMQ_URL": RABBITMQ_URL,
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret",
}


def _load_workers() -> tuple[Any, Any]:
    """Import the worker modules with settings env set, then restore the environment."""
    saved = {key: os.environ.get(key) for key in WORKER_ENV}
    os.environ.update(WORKER_ENV)
    try:
        from app.workers.celery_app import celery_app
        from app.workers.tasks.poc import process
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    return celery_app, process


def _worker_env() -> dict[str, str]:
    return {**os.environ, **WORKER_ENV}


def _start_worker(log_path: Path) -> subprocess.Popen[bytes]:
    with log_path.open("wb") as log:
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "app.workers.celery_app",
                "worker",
                "-Q",
                "orchestration",
                "--pool=solo",
                "-l",
                "warning",
            ],
            cwd=BACKEND_DIR,
            env=_worker_env(),
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )


def _stop_worker(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=5)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait(timeout=5)


def _kill_worker(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait(timeout=10)


def _log_tail(path: Path, limit: int = 2000) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-limit:]


def _wait_scalar(
    engine: Engine, sql: str, params: dict[str, str], timeout: float
) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with engine.connect() as conn:
            value: Any = conn.execute(text(sql), params).scalar()
        if value is not None:
            return value
        time.sleep(0.05)
    return None


def test_celery_config_hardened() -> None:
    celery_app, _ = _load_workers()
    conf = celery_app.conf
    assert conf.broker_url == RABBITMQ_URL
    assert conf.task_serializer == "json"
    assert conf.result_serializer == "json"
    assert list(conf.accept_content) == ["json"]
    assert conf.acks_late is True
    assert conf.reject_on_worker_lost is True
    assert conf.task_track_started is True
    assert conf.worker_prefetch_multiplier == 1
    assert conf.task_default_queue == "orchestration"
    assert set(conf.task_queues) == EXPECTED_QUEUES
    assert conf.task_routes["poc.process"] == {"queue": "orchestration"}
    assert isinstance(conf.beat_schedule, dict)


def test_task_roundtrip_and_acks_late_redelivery(
    pg_engine: Engine, tmp_path: Path
) -> None:
    celery_app, process = _load_workers()
    schema = f"poc_{uuid.uuid4().hex[:12]}"
    task_id = uuid.uuid4().hex
    worker1: subprocess.Popen[bytes] | None = None
    worker2: subprocess.Popen[bytes] | None = None
    worker1_log = tmp_path / "worker1.log"
    worker2_log = tmp_path / "worker2.log"
    try:
        with pg_engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            conn.execute(
                text(
                    f'CREATE TABLE "{schema}".poc_done ('
                    "id text PRIMARY KEY, attempts int NOT NULL, completed_at timestamptz)"
                )
            )

        worker1 = _start_worker(worker1_log)
        process.apply_async(args=[schema, task_id])

        started = _wait_scalar(
            pg_engine,
            f'SELECT attempts FROM "{schema}".poc_done WHERE id = :id',
            {"id": task_id},
            timeout=30,
        )
        assert started == 1, (
            f"first worker never wrote poc_done row; rc={worker1.poll()} "
            f"log={_log_tail(worker1_log)}"
        )
        _kill_worker(worker1)

        worker2 = _start_worker(worker2_log)
        completed = _wait_scalar(
            pg_engine,
            f'SELECT completed_at FROM "{schema}".poc_done '
            "WHERE id = :id AND completed_at IS NOT NULL",
            {"id": task_id},
            timeout=30,
        )
        assert completed is not None, (
            f"redelivered task never completed; rc={worker2.poll()} "
            f"log={_log_tail(worker2_log)}"
        )

        with pg_engine.connect() as conn:
            rows = conn.execute(
                text(
                    f'SELECT id, attempts, completed_at IS NOT NULL '
                    f'FROM "{schema}".poc_done'
                )
            ).all()
        assert len(rows) == 1
        assert rows[0][0] == task_id
        assert rows[0][1] == 2, "redelivery must hit the idempotent CAS on the same row"
        assert rows[0][2] is True
    finally:
        for worker in (worker1, worker2):
            if worker is not None:
                _stop_worker(worker)
        celery_app.control.purge()
        with pg_engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))


def test_skip_locked_poll_query(pg_engine: Engine, pg_url: str) -> None:
    schema = f"poc_{uuid.uuid4().hex[:12]}"
    second_engine = create_engine(
        pg_url,
        connect_args={"prepare_threshold": None},
        pool_size=1,
        max_overflow=0,
    )
    try:
        with pg_engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            conn.execute(
                text(
                    f'CREATE TABLE "{schema}".poc_jobs ('
                    "id bigserial PRIMARY KEY, status text NOT NULL, "
                    "due_at timestamptz NOT NULL)"
                )
            )
            conn.execute(
                text(
                    f'INSERT INTO "{schema}".poc_jobs (status, due_at) VALUES '
                    "('queued', now() - interval '1 minute'), "
                    "('queued', now() - interval '1 minute'), "
                    "('queued', now() + interval '1 hour')"
                )
            )

        poll = (
            f'SELECT id FROM "{schema}".poc_jobs '
            "WHERE status = 'queued' AND due_at <= now() "
            "ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1"
        )
        with pg_engine.connect() as first, second_engine.connect() as second:
            with first.begin():
                first.execute(text("SET LOCAL statement_timeout = '2s'"))
                locked = first.execute(text(poll)).scalar_one()
                with second.begin():
                    second.execute(text("SET LOCAL statement_timeout = '2s'"))
                    skipped = second.execute(text(poll)).scalar_one()
                    assert {locked, skipped} == {1, 2}
            with second.begin():
                second.execute(text("SET LOCAL statement_timeout = '2s'"))
                assert second.execute(text(poll)).scalar_one() == 1
    finally:
        second_engine.dispose()
        with pg_engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
