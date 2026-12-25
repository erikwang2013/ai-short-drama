"""Shared test fixtures."""

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine

DEFAULT_PG_URL = "postgresql+psycopg://app:app@127.0.0.1:6432/postgres"


@pytest.fixture(scope="session")
def pg_url() -> str:
    return os.environ.get("TEST_DATABASE_URL", DEFAULT_PG_URL)


@pytest.fixture(scope="session")
def pg_engine(pg_url: str) -> Iterator[Engine]:
    # PgBouncer transaction pooling cannot hold server-side prepared statements across
    # transactions, so psycopg must not prepare (prepare_threshold=None disables it).
    # A single pooled connection forces the pool-reuse assertions in the RLS PoC.
    engine = create_engine(
        pg_url,
        connect_args={"prepare_threshold": None},
        pool_size=1,
        max_overflow=0,
    )
    yield engine
    engine.dispose()
