# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Architecture checks: tenant-table RLS coverage and ORM/DDL table parity."""

from types import ModuleType

from sqlalchemy import text

EXPECTED_TABLES = frozenset(
    {
        "erik_plan",
        "erik_tenant",
        "erik_app_user",
        "erik_user_session",
        "erik_auth_token",
        "erik_tenant_member",
        "erik_tenant_invite",
        "erik_subscription",
        "erik_billing_account",
        "erik_quota_usage",
        "erik_project",
        "erik_project_member",
        "erik_asset",
        "erik_asset_version",
        "erik_asset_consent",
        "erik_episode",
        "erik_scene",
        "erik_shot",
        "erik_shot_version",
        "erik_shot_comment",
        "erik_shot_dialogue",
        "erik_upload",
        "erik_generation_task",
        "erik_generation_attempt",
        "erik_moderation_record",
        "erik_review",
        "erik_render_job",
        "erik_video_text_overlay",
        "erik_notification",
        "erik_credit_ledger",
        "erik_credit_hold",
        "erik_audit_log",
        "erik_provider",
        "erik_provider_model",
        "erik_provider_credential",
        "erik_model_route",
        "erik_model_price",
        "erik_feature_switch",
    }
)

EXPECTED_RLS_TABLES = frozenset(
    {
        "erik_tenant_member",
        "erik_tenant_invite",
        "erik_subscription",
        "erik_billing_account",
        "erik_quota_usage",
        "erik_project",
        "erik_asset",
        "erik_asset_version",
        "erik_asset_consent",
        "erik_episode",
        "erik_scene",
        "erik_shot",
        "erik_shot_version",
        "erik_shot_comment",
        "erik_shot_dialogue",
        "erik_upload",
        "erik_generation_task",
        "erik_generation_attempt",
        "erik_moderation_record",
        "erik_review",
        "erik_render_job",
        "erik_video_text_overlay",
        "erik_notification",
        "erik_credit_ledger",
        "erik_credit_hold",
        "erik_audit_log",
        "erik_project_member",
        "erik_model_route",
        "erik_provider_credential",
    }
)

EXPECTED_AUDIT_PARTITIONS = frozenset({"erik_audit_log_2026_12", "erik_audit_log_default"})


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
    assert {row[0] for row in base_tables} == EXPECTED_RLS_TABLES - {"erik_project_member"}
    for name, rls, force_rls, _partition, policy_count, _parent in base_tables:
        assert rls, f"{name} has tenant_id but RLS is disabled"
        assert force_rls, f"{name} is missing FORCE ROW LEVEL SECURITY"
        assert policy_count >= 1, f"{name} has tenant_id but no RLS policy"

    # audit_log partitions are partition children, not standalone ORM tables: their
    # parent carries the RLS policy and app_rls is deliberately not granted on them.
    assert {row[0] for row in partitions} == EXPECTED_AUDIT_PARTITIONS
    for name, _rls, _force, _partition, _policies, parent in partitions:
        assert parent == "erik_audit_log", f"{name} is not a partition of erik_audit_log"
    for name in EXPECTED_AUDIT_PARTITIONS:
        with app_db.engine.connect() as conn:
            has_direct = conn.execute(
                text("SELECT has_table_privilege('app_rls', :name, 'SELECT')"),
                {"name": name},
            ).scalar_one()
        assert has_direct is False, f"app_rls must access {name} only via erik_audit_log"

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
    assert "erik_audit_log" in metadata_tables
    assert not partitions & metadata_tables
