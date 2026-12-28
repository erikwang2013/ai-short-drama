# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Prefix every application table with erik_ and refresh the invite lookup function."""

from alembic import op

revision = "0004_prefix_erik"
down_revision = "0003_fix_hardening"
branch_labels = None
depends_on = None

TABLES = [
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
    "audit_log_2026_12",
    "audit_log_default",
]

_TABLE_LIST = ",\n  ".join(f"'{name}'" for name in TABLES)

UPGRADE_RENAME_SQL = f"""\
DO $$
DECLARE
  old_name text;
BEGIN
  FOREACH old_name IN ARRAY ARRAY[
  {_TABLE_LIST}
  ] LOOP
    IF to_regclass('public.' || quote_ident(old_name)) IS NOT NULL
       AND to_regclass('public.' || quote_ident('erik_' || old_name)) IS NULL THEN
      EXECUTE 'ALTER TABLE public.' || quote_ident(old_name)
        || ' RENAME TO ' || quote_ident('erik_' || old_name);
    END IF;
  END LOOP;
END
$$;
"""

DOWNGRADE_RENAME_SQL = f"""\
DO $$
DECLARE
  old_name text;
BEGIN
  FOREACH old_name IN ARRAY ARRAY[
  {_TABLE_LIST}
  ] LOOP
    IF to_regclass('public.' || quote_ident('erik_' || old_name)) IS NOT NULL
       AND to_regclass('public.' || quote_ident(old_name)) IS NULL THEN
      EXECUTE 'ALTER TABLE public.' || quote_ident('erik_' || old_name)
        || ' RENAME TO ' || quote_ident(old_name);
    END IF;
  END LOOP;
END
$$;
"""

INVITE_FN_SQL = """\
CREATE OR REPLACE FUNCTION lookup_invite_by_hash(p_token_hash text)
RETURNS TABLE (
  id uuid,
  tenant_id uuid,
  email text,
  role text,
  expires_at timestamptz,
  accepted_at timestamptz
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT i.id, i.tenant_id, i.email, i.role, i.expires_at, i.accepted_at
  FROM public.{table} i
  WHERE i.token_hash = p_token_hash
  LIMIT 1;
$$;

REVOKE ALL ON FUNCTION lookup_invite_by_hash(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lookup_invite_by_hash(text) TO app_rls;
"""


def upgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(UPGRADE_RENAME_SQL)
    bind.exec_driver_sql(INVITE_FN_SQL.format(table="erik_tenant_invite"))


def downgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(DOWNGRADE_RENAME_SQL)
    bind.exec_driver_sql(INVITE_FN_SQL.format(table="tenant_invite"))
