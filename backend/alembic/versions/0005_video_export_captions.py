# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Video text overlays, ASR task kind and provider/model kind constraints."""

# ruff: noqa: E501

from alembic import op

revision = "0005_video_export_captions"
down_revision = "0004_prefix_erik"
branch_labels = None
depends_on = None

UPGRADE_SQL = """\
create table erik_video_text_overlay (
  id                 uuid primary key default uuidv7(),
  tenant_id          uuid not null references erik_tenant(id) on delete cascade,
  project_id         uuid not null references erik_project(id) on delete cascade,
  episode_id         uuid not null references erik_episode(id) on delete cascade,
  source             text not null default 'manual'
                     check (source in ('manual','asr')),
  text               text not null,
  start_ms           integer not null check (start_ms >= 0),
  end_ms             integer not null check (end_ms > start_ms),
  x                  numeric(6,4) not null default 0.5 check (x >= 0 and x <= 1),
  y                  numeric(6,4) not null default 0.88 check (y >= 0 and y <= 1),
  anchor             text not null default 'bottom_center'
                     check (anchor in (
                       'top_left','top_center','top_right',
                       'center_left','center','center_right',
                       'bottom_left','bottom_center','bottom_right')),
  font_size          integer not null default 48 check (font_size between 8 and 400),
  font_color         text not null default '#FFFFFF',
  background_color   text not null default '#000000',
  background_opacity numeric(4,3) not null default 0.55
                     check (background_opacity >= 0 and background_opacity <= 1),
  confidence         numeric(5,4) check (confidence is null or (confidence >= 0 and confidence <= 1)),
  language           text,
  segment_index      integer,
  created_by         uuid references erik_app_user(id),
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index erik_video_text_overlay_episode_idx
  on erik_video_text_overlay (episode_id, start_ms, created_at);
alter table erik_video_text_overlay enable row level security;
alter table erik_video_text_overlay force row level security;
create policy tenant_isolation on erik_video_text_overlay
  using (tenant_id = app_tenant_id());
grant select, insert, update, delete on table erik_video_text_overlay to app_rls;

alter table erik_generation_task drop constraint generation_task_kind_check;
alter table erik_generation_task add constraint generation_task_kind_check check (kind in (
  'script_structure','storyboard','keyframe','video','tts','subtitle','continuity_check','asr'));
alter table erik_provider_model drop constraint provider_model_kind_check;
alter table erik_provider_model add constraint provider_model_kind_check check (kind in (
  'llm','keyframe','video','tts','moderation','asr'));
alter table erik_model_route drop constraint model_route_kind_check;
alter table erik_model_route add constraint model_route_kind_check check (kind in (
  'llm','keyframe','video','tts','moderation','asr'));
"""

DOWNGRADE_SQL = """\
alter table erik_model_route drop constraint model_route_kind_check;
alter table erik_model_route add constraint model_route_kind_check check (kind in (
  'llm','keyframe','video','tts','moderation'));
alter table erik_provider_model drop constraint provider_model_kind_check;
alter table erik_provider_model add constraint provider_model_kind_check check (kind in (
  'llm','keyframe','video','tts','moderation'));
alter table erik_generation_task drop constraint generation_task_kind_check;
alter table erik_generation_task add constraint generation_task_kind_check check (kind in (
  'script_structure','storyboard','keyframe','video','tts','subtitle','continuity_check'));

drop table if exists erik_video_text_overlay;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UPGRADE_SQL)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWNGRADE_SQL)
