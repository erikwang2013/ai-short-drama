# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""PoC-1: PostgreSQL 18 + PgBouncer transaction pooling + RLS."""

import uuid

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError


def _schema() -> str:
    return f"poc_{uuid.uuid4().hex[:12]}"


def _drop_schema(engine: Engine, schema: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))


def test_uuidv7_default_ordered(pg_engine: Engine) -> None:
    schema = _schema()
    try:
        with pg_engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            conn.execute(
                text(
                    f'CREATE TABLE "{schema}".items ('
                    "id uuid PRIMARY KEY DEFAULT uuidv7(), seq int NOT NULL)"
                )
            )
            conn.execute(text(f'INSERT INTO "{schema}".items (seq) VALUES (1), (2), (3)'))
            raw = (
                conn.execute(text(f'SELECT id FROM "{schema}".items ORDER BY seq'))
                .scalars()
                .all()
            )
        ids = [uuid.UUID(str(value)) for value in raw]
        assert all(item.version == 7 for item in ids)
        assert ids[0] < ids[1] < ids[2]
    finally:
        _drop_schema(pg_engine, schema)


def test_rls_set_local_isolated_and_pool_clean(pg_engine: Engine) -> None:
    schema = _schema()
    role = f"poc_rls_{uuid.uuid4().hex[:12]}"
    tenant_a = str(uuid.uuid4())
    tenant_b = str(uuid.uuid4())
    try:
        with pg_engine.begin() as conn:
            conn.execute(text(f'CREATE ROLE "{role}" NOLOGIN'))
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            conn.execute(text(f'GRANT USAGE ON SCHEMA "{schema}" TO "{role}"'))
            conn.execute(
                text(
                    f'CREATE TABLE "{schema}".notes ('
                    "tenant_id uuid NOT NULL, body text NOT NULL)"
                )
            )
            conn.execute(text(f'ALTER TABLE "{schema}".notes ENABLE ROW LEVEL SECURITY'))
            conn.execute(text(f'ALTER TABLE "{schema}".notes FORCE ROW LEVEL SECURITY'))
            conn.execute(
                text(
                    f'CREATE POLICY tenant_isolation ON "{schema}".notes '
                    "USING (tenant_id = current_setting('app.tenant_id')::uuid) "
                    "WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid)"
                )
            )
            conn.execute(text(f'GRANT SELECT, INSERT ON "{schema}".notes TO "{role}"'))
            conn.execute(
                text(
                    f'INSERT INTO "{schema}".notes (tenant_id, body) '
                    "VALUES (:a, 'a'), (:b, 'b')"
                ),
                {"a": tenant_a, "b": tenant_b},
            )

        with pg_engine.connect() as conn:
            with pytest.raises(RuntimeError):
                with conn.begin():
                    conn.execute(text(f'SET LOCAL ROLE "{role}"'))
                    conn.execute(
                        text("SELECT set_config('app.tenant_id', :tenant, true)"),
                        {"tenant": tenant_a},
                    )
                    seen = (
                        conn.execute(
                            text(f'SELECT tenant_id::text FROM "{schema}".notes')
                        )
                        .scalars()
                        .all()
                    )
                    assert seen == [tenant_a]
                    with pytest.raises(DBAPIError):
                        with conn.begin_nested():
                            conn.execute(
                                text(
                                    f'INSERT INTO "{schema}".notes (tenant_id, body) '
                                    "VALUES (:b, 'cross-tenant')"
                                ),
                                {"b": tenant_b},
                            )
                    raise RuntimeError("force rollback")

            with conn.begin():
                leftover = conn.execute(
                    text("SELECT current_setting('app.tenant_id', true)")
                ).scalar_one()
            assert leftover in (None, "")

            with conn.begin():
                conn.execute(text(f'SET LOCAL ROLE "{role}"'))
                conn.execute(
                    text("SELECT set_config('app.tenant_id', :tenant, true)"),
                    {"tenant": tenant_b},
                )
                seen = (
                    conn.execute(text(f'SELECT tenant_id::text FROM "{schema}".notes'))
                    .scalars()
                    .all()
                )
                assert seen == [tenant_b]
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            conn.execute(text(f'DROP ROLE IF EXISTS "{role}"'))


def test_prepared_statements_disabled_under_pgbouncer(pg_engine: Engine) -> None:
    with pg_engine.connect() as conn:
        for _ in range(10):
            value = conn.execute(
                text("SELECT CAST(:n AS int) + 1"), {"n": 41}
            ).scalar_one()
            assert value == 42
        prepared = conn.execute(
            text("SELECT count(*) FROM pg_prepared_statements")
        ).scalar_one()
    assert prepared == 0


def test_skip_locked_and_partial_unique(pg_engine: Engine, pg_url: str) -> None:
    schema = _schema()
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
                    f'CREATE TABLE "{schema}".jobs ('
                    "id bigserial PRIMARY KEY, status text NOT NULL)"
                )
            )
            conn.execute(
                text(f'INSERT INTO "{schema}".jobs (status) VALUES (\'queued\'), (\'queued\')')
            )
            conn.execute(
                text(
                    f'CREATE TABLE "{schema}".tasks ('
                    "id bigserial PRIMARY KEY, shot_id bigint NOT NULL, "
                    "kind text NOT NULL, status text NOT NULL)"
                )
            )
            conn.execute(
                text(
                    f'CREATE UNIQUE INDEX tasks_one_active_uq ON "{schema}".tasks '
                    "(shot_id, kind) WHERE status IN ('queued', 'running')"
                )
            )

        with pg_engine.connect() as first, second_engine.connect() as second:
            with first.begin():
                first.execute(text("SET LOCAL statement_timeout = '2s'"))
                locked = first.execute(
                    text(
                        f'SELECT id FROM "{schema}".jobs '
                        "ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1"
                    )
                ).scalar_one()
                assert locked == 1
                with second.begin():
                    second.execute(text("SET LOCAL statement_timeout = '2s'"))
                    skipped = second.execute(
                        text(
                            f'SELECT id FROM "{schema}".jobs '
                            "ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1"
                        )
                    ).scalar_one()
                    assert skipped == 2

        with pg_engine.begin() as conn:
            conn.execute(
                text(
                    f'INSERT INTO "{schema}".tasks (shot_id, kind, status) '
                    "VALUES (1, 'video', 'queued')"
                )
            )
        with pytest.raises(IntegrityError):
            with pg_engine.begin() as conn:
                conn.execute(
                    text(
                        f'INSERT INTO "{schema}".tasks (shot_id, kind, status) '
                        "VALUES (1, 'video', 'running')"
                    )
                )
        with pg_engine.begin() as conn:
            conn.execute(
                text(
                    f'INSERT INTO "{schema}".tasks (shot_id, kind, status) '
                    "VALUES (1, 'video', 'done'), (1, 'video', 'done')"
                )
            )
            conn.execute(
                text(
                    f'UPDATE "{schema}".tasks SET status = \'done\' '
                    "WHERE shot_id = 1 AND kind = 'video' AND status = 'queued'"
                )
            )
            conn.execute(
                text(
                    f'INSERT INTO "{schema}".tasks (shot_id, kind, status) '
                    "VALUES (1, 'video', 'running')"
                )
            )
    finally:
        second_engine.dispose()
        _drop_schema(pg_engine, schema)
