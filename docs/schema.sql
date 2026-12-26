-- ===========================================================================
-- AI 短剧生产系统 · 核心表 DDL（PostgreSQL 18+）
-- 约定：
--   * 业务表带 tenant_id，应用层按认证上下文过滤；RLS 作为第二道防线（见 §6）
--   * 主键 uuid（PG18 原生 uuidv7()，时间有序，减少索引页分裂）；流水表 bigserial
--     若环境仅 PG16/17：应用层生成 UUIDv7/ULID，或临时退回 gen_random_uuid（见 docs/adr/0003）
--   * 状态用 text + CHECK，不用 enum（便于演进）
--   * 时间统一 timestamptz
--   * 删除 = 软删（deleted_at），列表默认过滤；定时任务物理清理
--   * 真实项目用 Alembic 迁移，本文件是基线草稿
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- 1. 租户 / 账号 / 会话 / 计费基础
-- ---------------------------------------------------------------------------

create table erik_plan (
  code                  text primary key,
  name                  text not null,
  tenant_type           text not null check (tenant_type in ('personal','team','enterprise')),
  price_monthly_cents   integer not null default 0,
  monthly_credits       integer not null default 0,
  features              jsonb not null default '{}',
  limits                jsonb not null default '{}',
  created_at            timestamptz not null default now()
);

create table erik_tenant (
  id          uuid primary key default uuidv7(),
  name        text not null,
  type        text not null check (type in ('personal','team','enterprise')),
  plan_code   text not null references erik_plan(code),
  settings    jsonb not null default '{}',
  status      text not null default 'active' check (status in ('active','suspended')),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table erik_app_user (
  id                  uuid primary key default uuidv7(),
  email               text not null unique,
  password_hash       text not null,                  -- Argon2id
  display_name        text not null,
  avatar_url          text,
  email_verified_at   timestamptz,
  pending_email       text,                           -- 待确认的新邮箱（双验证期间）
  phone               text,
  phone_verified_at   timestamptz,
  password_changed_at timestamptz,
  mfa_enabled         boolean not null default false,
  auth_version        integer not null default 1,    -- 改密/禁用/重置时自增，旧 access token 立即失效
  status              text not null default 'active' check (status in ('active','disabled')),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

-- 会话 / 设备：refresh token 轮换 + 重用检测 + 登出撤销
create table erik_user_session (
  id                  uuid primary key default uuidv7(),
  user_id             uuid not null references erik_app_user(id) on delete cascade,
  refresh_token_hash  text not null,                  -- 只存哈希
  user_agent          text,
  ip                  inet,
  expires_at          timestamptz not null,
  revoked_at          timestamptz,
  replaced_by         uuid references erik_user_session(id) on delete set null,
  created_at          timestamptz not null default now()
);
create index user_session_user_idx on erik_user_session (user_id) where revoked_at is null;

-- 邮箱验证 / 重置密码 / 改邮箱 token（只存哈希，单次使用，短 TTL）
create table erik_auth_token (
  id          uuid primary key default uuidv7(),
  user_id     uuid not null references erik_app_user(id) on delete cascade,
  purpose     text not null check (purpose in ('verify_email','reset_password','change_email')),
  token_hash  text not null,
  expires_at  timestamptz not null,
  used_at     timestamptz,
  created_at  timestamptz not null default now()
);
create index auth_token_user_idx on erik_auth_token (user_id, purpose);

create table erik_tenant_member (
  tenant_id   uuid not null references erik_tenant(id) on delete cascade,
  user_id     uuid not null references erik_app_user(id) on delete cascade,
  role        text not null check (role in ('owner','admin','producer','editor','reviewer','viewer')),
  created_at  timestamptz not null default now(),
  primary key (tenant_id, user_id)
);

-- 租户邀请（只存哈希，单次使用，有有效期）
create table erik_tenant_invite (
  id           uuid primary key default uuidv7(),
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  email        text not null,
  role         text not null check (role in ('admin','producer','editor','reviewer','viewer')),
  token_hash   text not null,
  expires_at   timestamptz not null,
  accepted_at  timestamptz,
  created_by   uuid references erik_app_user(id),
  created_at   timestamptz not null default now()
);
create index tenant_invite_tenant_idx on erik_tenant_invite (tenant_id, accepted_at);

create table erik_subscription (
  id            uuid primary key default uuidv7(),
  tenant_id     uuid not null references erik_tenant(id) on delete cascade,
  plan_code     text not null references erik_plan(code),
  status        text not null default 'active'
                check (status in ('trialing','active','past_due','canceled')),
  period_start  timestamptz not null,
  period_end    timestamptz not null,
  created_at    timestamptz not null default now()
);
create unique index subscription_one_active_idx
  on erik_subscription (tenant_id) where status in ('trialing','active');

create table erik_billing_account (
  tenant_id       uuid primary key references erik_tenant(id) on delete cascade,
  credit_balance  numeric(14,2) not null default 0,
  updated_at      timestamptz not null default now()
);

create table erik_quota_usage (
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  metric       text not null,                 -- credits / storage_bytes / api_calls / render_seconds
  period_start date not null,
  used         numeric(14,2) not null default 0,
  limit_value  numeric(14,2),
  primary key (tenant_id, metric, period_start)
);

-- ---------------------------------------------------------------------------
-- 2. 项目结构：项目 / 资产 / 剧集 / 场景 / 镜头
-- ---------------------------------------------------------------------------

create table erik_project (
  id                uuid primary key default uuidv7(),
  tenant_id         uuid not null references erik_tenant(id) on delete cascade,
  name              text not null,
  description       text,
  cover_url         text,
  default_style_id  uuid,                      -- FK -> asset(id)，建表后补
  budget_credits    numeric(14,2),             -- null = 不限
  status            text not null default 'active' check (status in ('active','archived')),
  deleted_at        timestamptz,               -- 软删（回收站）
  created_by        uuid references erik_app_user(id),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index project_tenant_idx on erik_project (tenant_id);

create table erik_project_member (
  project_id  uuid not null references erik_project(id) on delete cascade,
  user_id     uuid not null references erik_app_user(id) on delete cascade,
  role        text not null check (role in ('manager','editor','reviewer','viewer')),
  created_at  timestamptz not null default now(),
  primary key (project_id, user_id)
);

-- 资产库：角色 / 场景 / 道具 / 服装 / 风格 统一为 asset，asset_type 区分
create table erik_asset (
  id                  uuid primary key default uuidv7(),
  tenant_id           uuid not null references erik_tenant(id) on delete cascade,
  project_id          uuid references erik_project(id) on delete set null,  -- null = 租户级共享资产
  asset_type          text not null check (asset_type in ('character','scene','prop','costume','style')),
  name                text not null,
  description         text,
  attributes          jsonb not null default '{}',   -- 类型差异字段：外观/声音/时段/提示词/色彩等
  tags                text[] not null default '{}',
  current_version_id  uuid,                          -- FK -> asset_version(id)，建表后补
  status              text not null default 'active' check (status in ('active','archived')),
  deleted_at          timestamptz,
  created_by          uuid references erik_app_user(id),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);
create index asset_tenant_type_idx on erik_asset (tenant_id, asset_type);

create table erik_asset_version (
  id           uuid primary key default uuidv7(),
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  asset_id     uuid not null references erik_asset(id) on delete cascade,
  version_no   integer not null,
  description  text,
  attributes   jsonb not null default '{}',
  ref_images   jsonb not null default '[]',   -- [{storage_key, role, width, height}] role: turnaround/front/side/face/layout/key；storage_key 必须来自 upload.status=ready
  derivatives  jsonb not null default '{}',   -- 派生媒体：{thumb:{storage_key,width,height}, normalized:{...}}
  created_by   uuid references erik_app_user(id),
  created_at   timestamptz not null default now(),
  unique (asset_id, version_no)
);

-- 授权 / 版权留痕：真人肖像、声音克隆、版权素材
create table erik_asset_consent (
  id                    uuid primary key default uuidv7(),
  tenant_id             uuid not null references erik_tenant(id) on delete cascade,
  asset_id              uuid not null references erik_asset(id) on delete cascade,
  consent_type          text not null check (consent_type in ('likeness','voice','copyright')),
  subject_name          text,
  document_storage_key  text,                 -- 授权书扫描件（upload.storage_key）
  status                text not null default 'valid' check (status in ('valid','expired','revoked')),
  expires_at            date,
  note                  text,
  created_by            uuid references erik_app_user(id),
  created_at            timestamptz not null default now()
);
create index asset_consent_asset_idx on erik_asset_consent (asset_id, consent_type);

alter table erik_asset
  add constraint asset_current_version_fk
  foreign key (current_version_id) references erik_asset_version(id) on delete set null;

alter table erik_project
  add constraint project_default_style_fk
  foreign key (default_style_id) references erik_asset(id) on delete set null;

create table erik_episode (
  id                 uuid primary key default uuidv7(),
  tenant_id          uuid not null references erik_tenant(id) on delete cascade,
  project_id         uuid not null references erik_project(id) on delete cascade,
  order_no           integer not null,
  title              text,
  summary            text,
  script_raw         text,                                 -- 原始剧本
  script_status      text not null default 'empty'
                     check (script_status in ('empty','imported','structuring','structured','confirmed')),
  structured_script  jsonb,                                -- 结构化草稿（场景/角色/动作/对白），待人工确认
  budget_credits     numeric(14,2),
  status             text not null default 'draft'
                     check (status in ('draft','in_production','review_pending','rendering','rendered')),
  deleted_at         timestamptz,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create unique index episode_project_order_uq on erik_episode (project_id, order_no) where deleted_at is null;

create table erik_scene (
  id              uuid primary key default uuidv7(),
  tenant_id       uuid not null references erik_tenant(id) on delete cascade,
  episode_id      uuid not null references erik_episode(id) on delete cascade,
  order_no        integer not null,
  title           text,
  location_desc   text,
  time_of_day     text,
  summary         text,
  scene_asset_id  uuid references erik_asset(id) on delete set null,
  status          text not null default 'draft' check (status in ('draft','storyboard_ready')),
  deleted_at      timestamptz,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create unique index scene_episode_order_uq on erik_scene (episode_id, order_no) where deleted_at is null;

create table erik_shot (
  id                 uuid primary key default uuidv7(),
  tenant_id          uuid not null references erik_tenant(id) on delete cascade,
  project_id         uuid not null references erik_project(id) on delete cascade,   -- 冗余，便于按项目查
  episode_id         uuid not null references erik_episode(id) on delete cascade,
  scene_id           uuid not null references erik_scene(id) on delete cascade,
  order_no           integer not null,
  duration_sec       numeric(5,2) not null default 3,

  -- 分镜结构（人工可编辑）
  shot_size          text,                 -- 景别：特写/近景/中景/全景/远景
  camera_angle       text,                 -- 机位：平视/俯拍/仰拍/过肩/主观
  camera_move        text,                 -- 运镜：固定/推/拉/摇/移/跟
  action_desc        text,
  dialogue           text,
  emotion            text,

  -- 资产绑定（uuid[] 应用层校验，不建中间表）
  character_ids      uuid[] not null default '{}',
  scene_asset_id     uuid references erik_asset(id) on delete set null,
  prop_ids           uuid[] not null default '{}',
  costume_ids        uuid[] not null default '{}',
  ref_image_ids      uuid[] not null default '{}',   -- asset_version.id（参考图版本）

  -- 提示词
  prompt             text,
  negative_prompt    text,

  -- 连续性 / 排序
  prev_shot_id       uuid references erik_shot(id) on delete set null,
  next_shot_id       uuid references erik_shot(id) on delete set null,
  continuity_anchor  jsonb not null default '{}',   -- {positions, axis, direction, prop_state}

  budget_credits     numeric(14,2),

  status             text not null default 'draft' check (status in (
                       'draft','storyboard_ready','assets_bound',
                       'keyframe_generating','keyframe_ready',
                       'video_generating','video_ready',
                       'continuity_checking','review_pending',
                       'approved','rendered')),
  last_error         text,
  failed_stage       text,                 -- keyframe / video / continuity_check / tts
  current_version_id uuid,                 -- FK -> shot_version(id)，建表后补
  rev                integer not null default 1,      -- 乐观锁：PATCH 带 If-Match，冲突 409 STALE_WRITE
  locked             boolean not null default false,  -- 人工锁定，防重新生成/批量替换覆盖
  deleted_at         timestamptz,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index shot_scene_order_idx on erik_shot (scene_id, order_no);
create index shot_episode_order_idx on erik_shot (episode_id, order_no);
create index shot_project_idx on erik_shot (project_id);
create index shot_tenant_status_idx on erik_shot (tenant_id, status);
-- 数组引用查询（删资产/换版查 affected_shots）
create index shot_character_ids_gin on erik_shot using gin (character_ids);
create index shot_prop_ids_gin on erik_shot using gin (prop_ids);
create index shot_costume_ids_gin on erik_shot using gin (costume_ids);
create index shot_ref_image_ids_gin on erik_shot using gin (ref_image_ids);

create table erik_shot_version (
  id               uuid primary key default uuidv7(),
  tenant_id        uuid not null references erik_tenant(id) on delete cascade,
  shot_id          uuid not null references erik_shot(id) on delete cascade,
  version_no       integer not null,
  snapshot         jsonb not null,                 -- 镜头字段快照
  outputs          jsonb not null default '{}',    -- {keyframe:{...}, video:{...}, audio:{...}, subtitle:{...}, thumb:{...}, poster:{...}, preview:{...}}
  source_task_ids  jsonb not null default '[]',
  stale            boolean not null default false, -- 任务完成时镜头 rev 已变/已锁定：不更新 current_version、不推进状态
  note             text,
  created_by       uuid references erik_app_user(id),
  created_at       timestamptz not null default now(),
  unique (shot_id, version_no)
);

-- 审片批注：镜头级评论 + 时间点批注
create table erik_shot_comment (
  id           uuid primary key default uuidv7(),
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  shot_id      uuid not null references erik_shot(id) on delete cascade,
  author_id    uuid not null references erik_app_user(id),
  body         text not null,
  timecode_ms  integer,                    -- 视频时间点批注（可空）
  resolved_at  timestamptz,
  created_at   timestamptz not null default now()
);
create index shot_comment_shot_idx on erik_shot_comment (shot_id, created_at);

-- 对白行：说话人 / 音色 维度（TTS、字幕、Lip-sync 按行消费）
create table erik_shot_dialogue (
  id           uuid primary key default uuidv7(),
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  shot_id      uuid not null references erik_shot(id) on delete cascade,
  order_no     integer not null,
  character_id uuid references erik_asset(id) on delete set null,
  voice_id     text,
  text         text not null,
  emotion      text,
  created_at   timestamptz not null default now()
);
create unique index shot_dialogue_order_uq on erik_shot_dialogue (shot_id, order_no);

alter table erik_shot
  add constraint shot_current_version_fk
  foreign key (current_version_id) references erik_shot_version(id) on delete set null;

-- ---------------------------------------------------------------------------
-- 3. 上传 / 生成 / 审核 / 合成
-- ---------------------------------------------------------------------------

-- 上传登记：预签名创建记录 → 完成后病毒扫描 + 内容审核 → ready 才可被引用
create table erik_upload (
  id             uuid primary key default uuidv7(),
  tenant_id      uuid not null references erik_tenant(id) on delete cascade,
  storage_key    text not null unique,        -- 服务端生成，带 tenants/{tid}/ 前缀
  filename       text not null,               -- 仅展示用，不作路径
  content_type   text not null,
  size_bytes     bigint,
  purpose        text not null default 'other',   -- asset_ref / license_doc / cover / other
  status         text not null default 'pending'
                 check (status in ('pending','scanning','ready','rejected')),
  reject_reason  text,
  created_by     uuid references erik_app_user(id),
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
create index upload_tenant_idx on erik_upload (tenant_id, status);

create table erik_generation_task (
  id                 uuid primary key default uuidv7(),
  tenant_id          uuid not null references erik_tenant(id) on delete cascade,
  project_id         uuid not null references erik_project(id) on delete cascade,
  episode_id         uuid references erik_episode(id) on delete cascade,
  shot_id            uuid references erik_shot(id) on delete cascade,
  kind               text not null check (kind in (
                       'script_structure','storyboard','keyframe','video','tts','subtitle','continuity_check','asr')),
  purpose            text,                 -- 路由用途：character_sheet/scene_layout/main_shot/transition/voice
  provider           text,                 -- 最终/首选 provider code
  model              text,                 -- 最终/首选 model_key
  current_attempt_no integer not null default 0,   -- 当前/最后一次 attempt 序号（明细见 generation_attempt）
  prompt             text,
  negative_prompt    text,
  params             jsonb not null default '{}',   -- seed/时长/分辨率/参考图等
  input_snapshot     jsonb,                -- 创建时冻结：prompt/负向词/参考图 asset_version ids/params；worker 只读快照
  input_hash         text,                 -- 缓存/复用键：kind + 资产版本 + 模型 + prompt + params
  idempotency_key    text,                 -- 请求级幂等键
  idempotency_hash   text,                 -- 请求体 hash：同 key 不同 payload → 409 IDEMPOTENCY_CONFLICT
  status             text not null default 'queued'
                     check (status in ('queued','running','succeeded','failed','canceled')),
  attempt            integer not null default 0,
  max_attempts       integer not null default 3,
  cache_hit_task_id  uuid references erik_generation_task(id) on delete set null,
  cost_credits       numeric(14,2) not null default 0,   -- 汇总：对内扣费（实际结算）
  cost_amount        numeric(18,6),        -- 汇总：所有 attempt 的供应商成本之和
  duration_ms        integer,
  output             jsonb not null default '{}',   -- 仅摘要：{storage_key, width, height, ...}；大报文在 generation_attempt.provider_raw_key
  error              text,
  error_code         text,                 -- transient / content / invalid / moderation_blocked
  created_by         uuid references erik_app_user(id),
  started_at         timestamptz,
  finished_at        timestamptz,
  created_at         timestamptz not null default now()
);
create index generation_task_tenant_status_idx on erik_generation_task (tenant_id, status);
create index generation_task_shot_idx on erik_generation_task (shot_id, created_at desc);
create index generation_task_hash_idx on erik_generation_task (input_hash);
create unique index generation_task_idem_idx
  on erik_generation_task (tenant_id, idempotency_key) where idempotency_key is not null;
-- 同一镜头同一阶段只允许一个活跃任务（防重复点击/批量并发写版本、重复扣费）
create unique index generation_task_one_active_uq
  on erik_generation_task (shot_id, kind)
  where status in ('queued','running') and shot_id is not null;

-- 每次 provider 调用单独记账（重试 / fallback 候选可分别追踪与对账）
create table erik_generation_attempt (
  id                uuid primary key default uuidv7(),
  tenant_id         uuid not null references erik_tenant(id) on delete cascade,
  task_id           uuid not null references erik_generation_task(id) on delete cascade,
  attempt_no        integer not null,
  provider_model_id uuid not null,             -- FK -> provider_model(id)，模型表在 §4 建表后补
  provider_job_id   text,                      -- 异步 provider 作业号（两段式：submit → poll → finalize）
  next_poll_at      timestamptz,               -- 下次轮询时间
  deadline_at       timestamptz,               -- 作业截止时间（超时 failed + 释放 hold）
  status            text not null default 'running'
                    check (status in ('running','succeeded','failed','canceled')),
  cost_amount       numeric(18,6) not null default 0,
  cost_credits      numeric(14,2) not null default 0,
  duration_ms       integer,
  error_code        text,                      -- transient/content/invalid/moderation_blocked
  error             text,
  request_meta      jsonb not null default '{}',  -- 本次候选的合并参数/参考图 ids/seed 摘要
  provider_raw_key  text,                      -- provider 原始报文存 MinIO 的 key（大对象不进 PG）
  started_at        timestamptz,
  finished_at       timestamptz,
  created_at        timestamptz not null default now(),
  unique (task_id, attempt_no)
);
create index generation_attempt_task_idx on erik_generation_attempt (task_id);
create index generation_attempt_poll_idx on erik_generation_attempt (next_poll_at)
  where status = 'running' and provider_job_id is not null;
create unique index generation_attempt_job_uq
  on erik_generation_attempt (provider_job_id) where provider_job_id is not null;

-- 内容审核记录：输入 + 输出 + 人工复核队列（合规留痕）
create table erik_moderation_record (
  id           uuid primary key default uuidv7(),
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  project_id   uuid references erik_project(id) on delete set null,
  target_type  text not null check (target_type in ('script','storyboard','asset_image','shot_output','render')),
  target_id    uuid not null,
  direction    text not null check (direction in ('input','output')),
  provider     text,
  policy_version text,                     -- 审核策略/模型版本；升级后旧缓存与旧结果不可直接复用
  status       text not null default 'pending'
               check (status in ('pending','passed','blocked','manual_review')),
  categories   jsonb not null default '[]',   -- [{label, score}]
  raw          jsonb not null default '{}',   -- 判定摘要；大报文存 raw_key
  raw_key      text,                          -- 原始审核报文存 MinIO 的 key
  reviewed_by  uuid references erik_app_user(id),
  review_note  text,
  created_at   timestamptz not null default now()
);
create index moderation_record_queue_idx on erik_moderation_record (tenant_id, status, created_at);
create index moderation_record_target_idx on erik_moderation_record (target_type, target_id);

create table erik_review (
  id            uuid primary key default uuidv7(),
  tenant_id     uuid not null references erik_tenant(id) on delete cascade,
  project_id    uuid not null references erik_project(id) on delete cascade,
  target_type   text not null check (target_type in ('shot','episode','render')),
  target_id     uuid not null,
  version_id    uuid,                              -- 被审的 shot_version.id / render_job.id
  stage         text not null default 'default',   -- 审批层级名（企业多级预留）
  status        text not null default 'pending'
                check (status in ('pending','approved','rejected','changes_requested')),
  reason_code   text,                              -- 驳回原因分类：consistency/quality/content/other
  reviewer_id   uuid references erik_app_user(id),
  comment       text,
  created_by    uuid references erik_app_user(id),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index review_tenant_status_idx on erik_review (tenant_id, status);
create index review_target_idx on erik_review (target_type, target_id);

create table erik_render_job (
  id           uuid primary key default uuidv7(),
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  project_id   uuid not null references erik_project(id) on delete cascade,
  episode_id   uuid not null references erik_episode(id) on delete cascade,
  params       jsonb not null default '{}',   -- {preset, resolution, subtitle, bgm, ai_label:{visible,text,metadata}}
  shot_versions jsonb not null default '[]',  -- 创建时快照：待渲染的 shot_version ids（按镜头顺序）
  render_meta  jsonb not null default '{}',   -- {ffmpeg_version, font, template_version} 可复现元数据
  status       text not null default 'queued'
               check (status in ('queued','running','succeeded','failed','canceled')),
  output_url   text,
  error        text,
  duration_ms  integer,
  created_by   uuid references erik_app_user(id),
  started_at   timestamptz,
  finished_at  timestamptz,
  created_at   timestamptz not null default now()
);
create index render_job_episode_idx on erik_render_job (episode_id, created_at desc);

-- 视频文字叠加 / ASR 字幕（手动或自动生成；PATCH 即编辑与拖拽位置）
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

-- ---------------------------------------------------------------------------
-- 4. 通知 / 计费流水 / 审计 / 模型路由
-- ---------------------------------------------------------------------------

create table erik_notification (
  id          uuid primary key default uuidv7(),
  tenant_id   uuid not null references erik_tenant(id) on delete cascade,
  user_id     uuid not null references erik_app_user(id) on delete cascade,
  kind        text not null,      -- task_failed / task_succeeded / review_pending / review_rejected / budget_alert
  payload     jsonb not null default '{}',
  read_at     timestamptz,
  created_at  timestamptz not null default now()
);
create index notification_user_idx on erik_notification (user_id, read_at, created_at desc);

create table erik_credit_ledger (
  id             bigserial primary key,
  tenant_id      uuid not null references erik_tenant(id) on delete cascade,
  project_id     uuid references erik_project(id) on delete set null,
  episode_id     uuid references erik_episode(id) on delete set null,
  shot_id        uuid references erik_shot(id) on delete set null,
  task_id        uuid references erik_generation_task(id) on delete set null,
  kind           text not null check (kind in ('grant','consume','refund','adjust')),
  amount         numeric(14,2) not null,          -- 正=入账，负=消耗
  balance_after  numeric(14,2) not null,
  note           text,
  created_at     timestamptz not null default now()
);
create index credit_ledger_tenant_idx on erik_credit_ledger (tenant_id, created_at desc);
-- 扣费幂等：一个 task 最多一条 consume
create unique index credit_ledger_task_consume_uq
  on erik_credit_ledger (task_id) where kind = 'consume' and task_id is not null;

-- 计费预扣：入队时占用可用额度（余额 − held），成功结算，失败/取消释放
create table erik_credit_hold (
  id          uuid primary key default uuidv7(),
  tenant_id   uuid not null references erik_tenant(id) on delete cascade,
  project_id  uuid references erik_project(id) on delete set null,
  episode_id  uuid references erik_episode(id) on delete set null,
  shot_id     uuid references erik_shot(id) on delete set null,
  task_id     uuid not null references erik_generation_task(id) on delete cascade,
  amount      numeric(14,2) not null check (amount > 0),
  status      text not null default 'held' check (status in ('held','settled','released')),
  created_at  timestamptz not null default now(),
  closed_at   timestamptz
);
create unique index credit_hold_task_held_uq on erik_credit_hold (task_id) where status = 'held';
create index credit_hold_tenant_idx on erik_credit_hold (tenant_id) where status = 'held';

-- 审计日志：按月 RANGE 分区（主键含分区键）；每月由迁移/维护任务建新分区
create table erik_audit_log (
  id           bigserial,
  tenant_id    uuid not null references erik_tenant(id) on delete cascade,
  actor_id     uuid references erik_app_user(id),
  action       text not null,                    -- login / auth.failed / shot.update / shot.rerun / review.approve / budget.block ...
  target_type  text not null,
  target_id    uuid,
  meta         jsonb not null default '{}',      -- diff / credits 等
  ip           inet,
  request_id   text,
  user_agent   text,
  created_at   timestamptz not null default now(),
  primary key (id, created_at)
) partition by range (created_at);
create table erik_audit_log_2026_12 partition of erik_audit_log
  for values from ('2026-12-01 00:00+00') to ('2027-01-01 00:00+00');
create table erik_audit_log_default partition of erik_audit_log default;
create index audit_log_tenant_idx on erik_audit_log (tenant_id, created_at desc);
create index audit_log_target_idx on erik_audit_log (target_type, target_id);

-- ---------------------------------------------------------------------------
-- 模型接入与配置：provider（供应商实例）→ provider_model（模型目录）→ model_route（路由/fallback）→ model_price（单价）
-- ---------------------------------------------------------------------------

-- 供应商实例：adapter 实现 + 连接配置 + 平台默认凭据引用（不存明文）
create table erik_provider (
  id              uuid primary key default uuidv7(),
  code            text not null unique,         -- 'kling' / 'jimeng' / 'deepseek' / 'volc_tts'
  name            text not null,
  adapter         text not null,                -- 代码里的 adapter key，如 'openai_compatible' / 'kling' / 'volc_tts'
  base_url        text,
  credential_ref  text,                         -- 平台默认密钥引用：env:XXX / vault:path
  config          jsonb not null default '{}',  -- 超时/轮询间隔/region/headers/proxy 等
  enabled         boolean not null default true,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

-- 模型目录：一个 provider 下多个模型，声明能力/默认参数/可覆盖参数白名单
create table erik_provider_model (
  id             uuid primary key default uuidv7(),
  provider_id    uuid not null references erik_provider(id) on delete cascade,
  model_key      text not null,                 -- 传给供应商的模型名
  display_name   text not null,
  kind           text not null check (kind in ('llm','keyframe','video','tts','moderation','asr')),
  capabilities   jsonb not null default '{}',   -- {max_duration_s, aspects, max_ref_images, webhook, structured_output}
  defaults       jsonb not null default '{}',   -- 模型默认参数（分辨率/时长等）
  params_schema  jsonb,                         -- 允许覆盖的参数（JSON Schema 白名单）
  enabled        boolean not null default true,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (provider_id, model_key)
);
create index provider_model_kind_idx on erik_provider_model (kind) where enabled;

-- 租户自带密钥（BYOK）/ 平台托管凭据：密文存储，API 只写不读
create table erik_provider_credential (
  id             uuid primary key default uuidv7(),
  tenant_id      uuid references erik_tenant(id) on delete cascade,  -- null = 平台托管
  provider_id    uuid not null references erik_provider(id) on delete cascade,
  name           text not null,
  secret_cipher  text not null,                -- KMS 信封 / AES-256-GCM 密文（密钥不入库）
  key_version    integer not null default 1,   -- KMS 主密钥版本（轮换时批量重加密）
  extra          jsonb not null default '{}',  -- 非敏感附加：region/account 等
  status         text not null default 'active' check (status in ('active','revoked')),
  last_used_at   timestamptz,
  created_by     uuid references erik_app_user(id),
  created_at     timestamptz not null default now()
);
create index provider_credential_lookup_idx on erik_provider_credential (provider_id, tenant_id) where status = 'active';

alter table erik_generation_attempt
  add constraint generation_attempt_provider_model_fk
  foreign key (provider_model_id) references erik_provider_model(id) on delete cascade;

-- 路由：按租户（可空=全局）+ kind + purpose 排优先级，形成 fallback 链
create table erik_model_route (
  id                uuid primary key default uuidv7(),
  tenant_id         uuid references erik_tenant(id) on delete cascade,  -- null = 全局默认
  kind              text not null check (kind in ('llm','keyframe','video','tts','moderation','asr')),
  purpose           text not null,   -- script_structure/storyboard/character_sheet/scene_layout/main_shot/transition/voice/moderation_text...
  provider_model_id uuid not null references erik_provider_model(id) on delete cascade,
  params            jsonb not null default '{}',   -- 路由级默认参数覆盖
  priority          integer not null default 100,  -- 越小越优先（fallback 顺序）
  enabled           boolean not null default true,
  created_at        timestamptz not null default now()
);
create index model_route_lookup_idx on erik_model_route (kind, purpose, priority) where enabled;
-- 同一 (tenant/kind/purpose/priority) 唯一性由 service 校验（tenant_id 为 null 时 PG 唯一索引不生效）

-- 模型单价：挂在 provider_model 上，按生效时间版本化；估费 / 预扣 / 对账 / 毛利共用
create table erik_model_price (
  id                uuid primary key default uuidv7(),
  provider_model_id uuid not null references erik_provider_model(id) on delete cascade,
  unit              text not null,             -- request / second / 1k_tokens / image
  unit_price        numeric(18,6) not null,    -- 供应商成本
  credit_rate       numeric(18,6) not null,    -- 1 单位成本 = 多少 credits
  currency          text not null default 'CNY',
  effective_from    timestamptz not null default now(),
  created_at        timestamptz not null default now()
);
create index model_price_lookup_idx on erik_model_price (provider_model_id, effective_from desc);

-- 业务关停开关（全局配置表，无 RLS；无记录 = 默认开启）
create table erik_feature_switch (
  key         text primary key,
  enabled     boolean not null default true,
  reason      text,
  updated_by  uuid references erik_app_user(id) on delete set null,
  updated_at  timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- 5. 最小 seed（示例值，按定价再调）
-- ---------------------------------------------------------------------------

insert into erik_plan (code, name, tenant_type, price_monthly_cents, monthly_credits, features, limits) values
('personal_free', '个人免费版', 'personal',   0,     300,   '{"quick_mode":true}', '{"seats":1,"concurrency":1,"storage_gb":5}'),
('personal_pro',  '个人专业版', 'personal',   4900,  3000,  '{"quick_mode":true,"version_history":true}', '{"seats":1,"concurrency":2,"storage_gb":50}'),
('team_studio',   '工作室版',   'team',       49900, 30000, '{"studio_mode":true,"asset_library":true,"batch_rerun":true,"cost_dashboard":true}', '{"seats":10,"concurrency":4,"storage_gb":200}'),
('enterprise',    '企业版',     'enterprise', 0,     0,     '{"studio_mode":true,"review_flow":true,"audit_export":true,"api":true,"sso":true,"byok":true,"custom_model_route":true}', '{"seats":-1,"concurrency":16,"storage_gb":-1,"api_rpm":600}');

-- 默认供应商与模型目录（示例；base_url / 密钥 / 报价上线前替换）
insert into erik_provider (code, name, adapter, base_url, credential_ref, config) values
('llm_default',   '默认文本模型', 'openai_compatible', 'https://llm.example.invalid/v1',   'env:LLM_API_KEY',   '{"timeout_s":120}'),
('image_default', '默认图像模型', 'image_default',     'https://image.example.invalid',    'env:IMAGE_API_KEY', '{"timeout_s":120}'),
('video_default', '默认视频模型', 'video_default',     'https://video.example.invalid',    'env:VIDEO_API_KEY', '{"timeout_s":60,"poll_interval_s":8,"job_timeout_s":1500}'),
('tts_default',   '默认语音模型', 'tts_default',       'https://tts.example.invalid',      'env:TTS_API_KEY',   '{"timeout_s":60}');

insert into erik_provider_model (provider_id, model_key, display_name, kind, capabilities, defaults)
select p.id, v.model_key, v.display_name, v.kind, v.capabilities, v.defaults
from (values
  ('llm_default',   'default-chat',  '默认对话模型', 'llm',      '{"structured_output":true}'::jsonb,                       '{}'::jsonb),
  ('image_default', 'default-image', '默认图像模型', 'keyframe', '{"max_ref_images":4,"aspects":["9:16","16:9","1:1"]}'::jsonb, '{"size":"1080x1920"}'::jsonb),
  ('video_default', 'default-video', '默认视频模型', 'video',    '{"webhook":false,"max_duration_s":10,"aspects":["9:16"]}'::jsonb, '{"duration":5}'::jsonb),
  ('tts_default',   'default-tts',   '默认配音模型', 'tts',      '{"max_chars":2000}'::jsonb,                               '{}'::jsonb)
) as v(pcode, model_key, display_name, kind, capabilities, defaults)
join erik_provider p on p.code = v.pcode;

insert into erik_model_route (tenant_id, kind, purpose, provider_model_id, params, priority)
select null, v.kind, v.purpose, m.id, v.params, 100
from (values
  ('llm',      'script_structure', 'llm_default',   'default-chat',  '{}'::jsonb),
  ('llm',      'storyboard',       'llm_default',   'default-chat',  '{}'::jsonb),
  ('keyframe', 'character_sheet',  'image_default', 'default-image', '{"size":"1024x1024"}'::jsonb),
  ('keyframe', 'scene_layout',     'image_default', 'default-image', '{"size":"1080x1920"}'::jsonb),
  ('keyframe', 'main_shot',        'image_default', 'default-image', '{"size":"1080x1920"}'::jsonb),
  ('video',    'main_shot',        'video_default', 'default-video', '{"duration":5}'::jsonb),
  ('tts',      'voice',            'tts_default',   'default-tts',   '{}'::jsonb)
) as v(kind, purpose, pcode, mkey, params)
join erik_provider p on p.code = v.pcode
join erik_provider_model m on m.provider_id = p.id and m.model_key = v.mkey;

-- ---------------------------------------------------------------------------
-- 6. 租户隔离：RLS 第二道防线
--    应用每个事务执行: SET LOCAL app.tenant_id = '<tenant_id>';
--    应用数据库角色必须是表 owner 之外的非特权角色（无 BYPASSRLS）。
--    若用 owner 连接，需对各表 ALTER TABLE ... FORCE ROW LEVEL SECURITY。
-- ---------------------------------------------------------------------------

create or replace function app_tenant_id() returns uuid
language sql stable
as $$ select nullif(current_setting('app.tenant_id', true), '')::uuid $$;

alter table erik_tenant_member      enable row level security;
alter table erik_tenant_invite      enable row level security;
alter table erik_subscription       enable row level security;
alter table erik_billing_account    enable row level security;
alter table erik_quota_usage        enable row level security;
alter table erik_project            enable row level security;
alter table erik_asset              enable row level security;
alter table erik_asset_version      enable row level security;
alter table erik_asset_consent      enable row level security;
alter table erik_episode            enable row level security;
alter table erik_scene              enable row level security;
alter table erik_shot               enable row level security;
alter table erik_shot_version       enable row level security;
alter table erik_shot_comment       enable row level security;
alter table erik_shot_dialogue      enable row level security;
alter table erik_upload             enable row level security;
alter table erik_generation_task    enable row level security;
alter table erik_generation_attempt enable row level security;
alter table erik_moderation_record  enable row level security;
alter table erik_review             enable row level security;
alter table erik_render_job         enable row level security;
alter table erik_video_text_overlay enable row level security;
alter table erik_video_text_overlay force row level security;
alter table erik_notification       enable row level security;
alter table erik_credit_ledger      enable row level security;
alter table erik_credit_hold        enable row level security;
alter table erik_audit_log          enable row level security;

create policy tenant_isolation on erik_tenant_member     using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_tenant_invite     using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_subscription      using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_billing_account   using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_quota_usage       using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_project           using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_asset             using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_asset_version     using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_asset_consent     using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_episode           using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_scene             using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_shot              using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_shot_version      using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_shot_comment      using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_shot_dialogue     using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_upload            using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_generation_task   using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_generation_attempt using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_moderation_record using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_review            using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_render_job        using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_video_text_overlay using (tenant_id = app_tenant_id());
grant select, insert, update, delete on table erik_video_text_overlay to app_rls;
create policy tenant_isolation on erik_notification      using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_credit_ledger     using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_credit_hold       using (tenant_id = app_tenant_id());
create policy tenant_isolation on erik_audit_log         using (tenant_id = app_tenant_id());

-- project_member 无 tenant_id，按项目归属校验
alter table erik_project_member enable row level security;
create policy tenant_isolation on erik_project_member using (
  exists (select 1 from erik_project p where p.id = erik_project_member.project_id and p.tenant_id = app_tenant_id())
);

-- model_route：全局默认（tenant_id is null）+ 租户自定义
alter table erik_model_route enable row level security;
create policy tenant_isolation on erik_model_route using (
  tenant_id is null or tenant_id = app_tenant_id()
);

-- provider_credential：平台托管（tenant_id is null）+ 租户 BYOK
alter table erik_provider_credential enable row level security;
create policy tenant_isolation on erik_provider_credential using (
  tenant_id is null or tenant_id = app_tenant_id()
);

-- feature_switch：全局配置表（无 RLS），app_rls 仅 SELECT；平台管理员经 SessionLocal 写入
grant select on table erik_feature_switch to app_rls;
