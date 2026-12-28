# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared test fixtures."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import Engine, create_engine

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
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


@pytest.fixture(scope="session")
def migrated_db(pg_url: str) -> None:
    """Bring the test database to the Alembic head once per test session."""
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": pg_url},
        check=True,
    )


@pytest.fixture()
def app_db(pg_url: str, migrated_db: None) -> Iterator[ModuleType]:
    """Yield app.core.db bound to the test DB without leaking env or Settings cache."""
    saved_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = pg_url
    get_settings.cache_clear()
    db_module: ModuleType | None = None
    try:
        import app.core.db as db_module
        import app.models  # noqa: F401  # register every ORM table on Base.metadata

        yield db_module
    finally:
        if db_module is not None:
            db_module.engine.dispose()
        if saved_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = saved_url
        get_settings.cache_clear()
