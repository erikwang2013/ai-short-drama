# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Architecture checks: tenant-table RLS coverage and ORM/DDL table parity."""

from types import ModuleType

from sqlalchemy import text

EXPECTED_TABLES = frozenset(
    {
        "plan",
        "tenant",
        "app_user",
        "user_session",
        "auth_token",
        "tenant_member",
        "tenant_invite",
        "subscription",
        "billing_account",
        "quota_usage",
        "project",
        "project_member",
        "asset",
        "asset_version",
        "asset_consent",
        "episode",
        "scene",
        "shot",
        "shot_version",
        "shot_comment",
        "shot_dialogue",
        "upload",
        "generation_task",
        "generation_attempt",
        "moderation_record",
        "review",
        "render_job",
        "notification",
        "credit_ledger",
        "credit_hold",
        "audit_log",
        "provider",
        "provider_model",
        "provider_credential",
        "model_route",
        "model_price",
    }
)

EXPECTED_RLS_TABLES = frozenset(
    {
        "tenant_member",
        "tenant_invite",
        "subscription",
        "billing_account",
        "quota_usage",
        "project",
        "asset",
        "asset_version",
        "asset_consent",
        "episode",
        "scene",
        "shot",
        "shot_version",
        "shot_comment",
        "shot_dialogue",
        "upload",
        "generation_task",
        "generation_attempt",
        "moderation_record",
        "review",
        "render_job",
        "notification",
        "credit_ledger",
        "credit_hold",
        "audit_log",
        "project_member",
        "model_route",
        "provider_credential",
    }
)

EXPECTED_AUDIT_PARTITIONS = frozenset({"audit_log_2026_12", "audit_log_default"})


def _table_info(db_module: ModuleType) -> list[tuple[str, bool, bool, bool, int, str | None]]:
    with db_module.engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT c.relname,
                       c.relrowsecurity,
                       c.relforcerowsecurity,
                       c.relispartition,
                       (SELECT count(*) FROM pg_policies p
                        WHERE p.schemaname = n.nspname AND p.tablename = c.relname),
                       (SELECT parent.relname FROM pg_inherits i
                        JOIN pg_class parent ON parent.oid = i.inhparent
                        WHERE i.inhrelid = c.oid) AS parent
                FROM information_schema.columns col
                JOIN pg_namespace n ON n.nspname = col.table_schema
                JOIN pg_class c ON c.relname = col.table_name AND c.relnamespace = n.oid
                WHERE col.table_schema = 'public' AND col.column_name = 'tenant_id'
                  AND c.relkind IN ('r', 'p')
                ORDER BY c.relname
                """
            )
        ).all()
    return [tuple(row) for row in rows]


def test_every_tenant_table_has_rls(app_db: ModuleType) -> None:
    rows = _table_info(app_db)
    partitions = [row for row in rows if row[3]]
    base_tables = [row for row in rows if not row[3]]

    # tenant_id-bearing base tables must all be protected by enabled+forced RLS.
    assert {row[0] for row in base_tables} == EXPECTED_RLS_TABLES - {"project_member"}
    for name, rls, force_rls, _partition, policy_count, _parent in base_tables:
        assert rls, f"{name} has tenant_id but RLS is disabled"
        assert force_rls, f"{name} is missing FORCE ROW LEVEL SECURITY"
        assert policy_count >= 1, f"{name} has tenant_id but no RLS policy"

    # audit_log partitions are partition children, not standalone ORM tables: their
    # parent carries the RLS policy and app_rls is deliberately not granted on them.
    assert {row[0] for row in partitions} == EXPECTED_AUDIT_PARTITIONS
    for name, _rls, _force, _partition, _policies, parent in partitions:
        assert parent == "audit_log", f"{name} is not a partition of audit_log"
    for name in EXPECTED_AUDIT_PARTITIONS:
        with app_db.engine.connect() as conn:
            has_direct = conn.execute(
                text("SELECT has_table_privilege('app_rls', :name, 'SELECT')"),
                {"name": name},
            ).scalar_one()
        assert has_direct is False, f"app_rls must access {name} only via audit_log"

    with app_db.engine.connect() as conn:
        rls_tables = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT c.relname FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
                      AND c.relrowsecurity
                    """
                )
            ).all()
        }
        policy_count = conn.execute(
            text("SELECT count(*) FROM pg_policies WHERE schemaname = 'public'")
        ).scalar_one()
    assert rls_tables == EXPECTED_RLS_TABLES
    assert policy_count == len(EXPECTED_RLS_TABLES)


def test_model_metadata_matches_ddl_tables(app_db: ModuleType) -> None:
    from app.models import Base

    with app_db.engine.connect() as conn:
        db_tables = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT c.relname FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
                      AND NOT c.relispartition AND c.relname <> 'alembic_version'
                    """
                )
            ).all()
        }
        partitions = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT c.relname FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relispartition
                      AND c.relkind IN ('r', 'p')
                    """
                )
            ).all()
        }

    metadata_tables = set(Base.metadata.tables)
    assert db_tables == EXPECTED_TABLES
    assert metadata_tables == EXPECTED_TABLES
    assert partitions == EXPECTED_AUDIT_PARTITIONS
    assert "audit_log" in metadata_tables
    assert not partitions & metadata_tables
