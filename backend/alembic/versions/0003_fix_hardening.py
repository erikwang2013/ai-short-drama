# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Hardening fixes: shot order uniqueness, quota precision, audit append-only grants."""

from alembic import op

revision = "0003_fix_hardening"
down_revision = "0002_invite_lookup_fn"
branch_labels = None
depends_on = None

UPGRADE_SQL = """\
CREATE UNIQUE INDEX IF NOT EXISTS shot_scene_order_uq
  ON shot (scene_id, order_no) WHERE deleted_at IS NULL;
ALTER TABLE quota_usage
  ALTER COLUMN used TYPE numeric(20,2),
  ALTER COLUMN limit_value TYPE numeric(20,2);
REVOKE UPDATE, DELETE ON TABLE audit_log FROM app_rls;
"""

DOWNGRADE_SQL = """\
GRANT UPDATE, DELETE ON TABLE audit_log TO app_rls;
ALTER TABLE quota_usage
  ALTER COLUMN used TYPE numeric(14,2),
  ALTER COLUMN limit_value TYPE numeric(14,2);
DROP INDEX IF EXISTS shot_scene_order_uq;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UPGRADE_SQL)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWNGRADE_SQL)
