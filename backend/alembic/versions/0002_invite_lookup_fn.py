# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""RLS-safe cross-tenant invite lookup via a SECURITY DEFINER function."""

from alembic import op

revision = "0002_invite_lookup_fn"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

UPGRADE_SQL = """\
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
  FROM public.tenant_invite i
  WHERE i.token_hash = p_token_hash
  LIMIT 1;
$$;

REVOKE ALL ON FUNCTION lookup_invite_by_hash(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lookup_invite_by_hash(text) TO app_rls;
"""

DOWNGRADE_SQL = """\
DROP FUNCTION IF EXISTS lookup_invite_by_hash(text);
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UPGRADE_SQL)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWNGRADE_SQL)
