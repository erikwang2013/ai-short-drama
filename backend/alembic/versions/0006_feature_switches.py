# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Platform-level feature switches (global config table, no RLS)."""

# ruff: noqa: E501

from alembic import op

revision = "0006_feature_switches"
down_revision = "0005_video_export_captions"
branch_labels = None
depends_on = None

UPGRADE_SQL = """\
create table erik_feature_switch (
  key        text primary key,
  enabled    boolean not null default true,
  reason     text,
  updated_by uuid references erik_app_user(id) on delete set null,
  updated_at timestamptz not null default now()
);
grant select on table erik_feature_switch to app_rls;
"""

DOWNGRADE_SQL = """\
drop table if exists erik_feature_switch;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UPGRADE_SQL)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWNGRADE_SQL)
