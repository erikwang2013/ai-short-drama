# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""RLS isolation through the app connection and app.core.db.with_tenant()."""

import uuid
from collections.abc import Iterator
from types import ModuleType

import pytest
from sqlalchemy import select, text


@pytest.fixture()
def tenants(app_db: ModuleType) -> Iterator[tuple[uuid.UUID, uuid.UUID]]:
    t1, t2 = uuid.uuid4(), uuid.uuid4()
    with app_db.engine.begin() as conn:
        for tid in (t1, t2):
            conn.execute(
                text(
                    "INSERT INTO erik_tenant (id, name, type, plan_code) "
                    "VALUES (:id, :name, 'personal', 'personal_free')"
                ),
                {"id": tid, "name": f"rls-test-{tid.hex}"},
            )
            conn.execute(
                text("INSERT INTO erik_project (tenant_id, name) VALUES (:tid, :name)"),
                {"tid": tid, "name": f"project-{tid.hex}"},
            )
    try:
        yield t1, t2
    finally:
        with app_db.engine.begin() as conn:
            for tid in (t1, t2):
                conn.execute(text("DELETE FROM erik_project WHERE tenant_id = :tid"), {"tid": tid})
                conn.execute(text("DELETE FROM erik_tenant WHERE id = :tid"), {"tid": tid})


def test_with_tenant_isolates_rows(
    app_db: ModuleType, tenants: tuple[uuid.UUID, uuid.UUID]
) -> None:
    from app.modules.v1.project.models import Project

    t1, _t2 = tenants
    with app_db.with_tenant(t1) as session:
        assert session.execute(text("SELECT current_user")).scalar_one() == "app_rls"
        rows = session.execute(select(Project)).scalars().all()
        assert [row.tenant_id for row in rows] == [t1]
        assert rows[0].name == f"project-{t1.hex}"


def test_with_tenant_rollback_no_context_leak(
    app_db: ModuleType, tenants: tuple[uuid.UUID, uuid.UUID]
) -> None:
    from app.modules.v1.project.models import Project

    t1, t2 = tenants
    with pytest.raises(RuntimeError, match="boom"):
        with app_db.with_tenant(t1) as session:
            session.add(Project(tenant_id=t1, name=f"rolled-back-{t1.hex}"))
            session.flush()
            assert len(session.execute(select(Project)).scalars().all()) == 2
            raise RuntimeError("boom")

    with app_db.engine.connect() as conn:
        rolled_back = conn.execute(
            text("SELECT count(*) FROM erik_project WHERE name = :name"),
            {"name": f"rolled-back-{t1.hex}"},
        ).scalar_one()
        assert rolled_back == 0
        assert conn.execute(text("SELECT current_user")).scalar_one() == "app"
        assert conn.execute(
            text("SELECT current_setting('app.tenant_id', true)")
        ).scalar_one() in (None, "")

    with app_db.with_tenant(t2) as session:
        assert session.execute(text("SELECT current_user")).scalar_one() == "app_rls"
        assert session.execute(text("SELECT app_tenant_id()")).scalar_one() == t2
        rows = session.execute(select(Project)).scalars().all()
        assert [row.tenant_id for row in rows] == [t2]
