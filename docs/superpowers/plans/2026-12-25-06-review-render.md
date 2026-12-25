# 06 Review / Continuity / Render / Notification Implementation Plan（W6–W7）

> Executor: superpowers:executing-plans / subagent-driven-development。总纲见 `2026-12-25-ai-short-drama-mvp.md`。
> Spec: `docs/api.md` §5/§8/§9/§10、`docs/celery-tasks.md` 任务 7–9、`docs/schema.sql`（review/shot_comment/shot_version/render_job/notification）、`docs/plan.md` §4（39/47/60/70）。

### Task R1: 审片（submit / queue / approve / reject / request-changes）

**Files:**
- Create: `backend/app/modules/review/{__init__.py,_service.py,schemas.py,router.py}`, `backend/tests/integration/test_review.py`

**Interfaces:**
- Consumes: G3（`transition_shot`、`write_shot_version`/current version）、G8（`publish_event`）、G1（`notify` 最小版）、F9（权限）
- Produces:
  - `review_service.submit_review(session, tenant_id, shot_id, user_id) -> Review`：要求 shot 未删、未锁；`status == 'video_ready'` 且 `current_version_id` 非空（否则 409 `STATE_CONFLICT`）；`transition_shot(video_ready→review_pending)`；建 `review(target_type='shot', target_id=shot.id, version_id=shot.current_version_id, status='pending', created_by=user_id)`；`notify` 项目 reviewer/manager；`publish_event({"type":"review.created",...})`
  - 端点：`POST /api/v1/shots/{id}/submit-review`、`GET /api/v1/reviews?status=pending&project_id=&target_type=`（cursor）、`GET /reviews/{id}`（含批注）、`POST /reviews/{id}/approve`（要求 `project:review`；review pending → approved；`transition_shot(review_pending→approved)`；reviewer_id/updated_at）、`POST /reviews/{id}/reject {comment?, reason_code, back_to: storyboard|keyframe|video}`（`reason_code ∈ consistency|quality|content|other` 必填 422；review→rejected；`transition_shot(review_pending→{back_to 对应状态})`；通知 shot 创建者）、`POST /reviews/{id}/request-changes {comment?, reason_code, back_to}`（review→changes_requested；同回退；保留当前版本）
  - 非 pending review 再操作 → 409 `STATE_CONFLICT`；`back_to` 与 `reason_code` 校验；跨租户 404

- [ ] **Step 1: 写失败测试** `test_review.py`：submit → shot `review_pending` + review pending + 相关成员收到 notification；approve → `approved`、reviewer 记录；reject 缺 `reason_code` → 422；reject `back_to=video` → shot `video_ready`、review rejected、创建者收到通知；request-changes 同回退且版本保留；重复 approve → 409；非 reviewer 403；跨租户 404。
- [ ] **Step 2: 跑失败**：`cd backend && uv run pytest tests/integration/test_review.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_review.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: shot review workflow with approve reject and request changes"`

### Task R2: 镜头版本列表、详情与恢复

**Files:**
- Create: `backend/app/modules/review/version_router.py`, `backend/tests/integration/test_version_api.py`
- Modify: `backend/app/modules/generation/version_service.py`（新增 `restore_version`）

**Interfaces:**
- Consumes: G3（`write_shot_version`、`shot_snapshot`）、P3（`apply_shot_patch` 字段白名单）
- Produces:
  - 端点：`GET /api/v1/shots/{id}/versions`（列表中含 `version_no, stale, created_at, note, outputs` 摘要）、`GET /shots/{id}/versions/{vid}`（snapshot + outputs）、`POST /shots/{id}/versions/{vid}/restore`
  - `restore_version(session, tenant_id, shot_id, version_id, user_id) -> ShotVersion`：要求未锁；把目标 version 的 `snapshot` 字段（白名单）写回 shot、`rev+1`；用目标 outputs 调 `write_shot_version(shot_rev_at_create=新 rev)` 生成新版本（`note="restore from v{n}"`）并设为 current；若当前 status ∈ `{approved, rendered, review_pending}` → 置 `video_ready`（被审/已审版本不再成立）；写 audit

- [ ] **Step 1: 写失败测试** `test_version_api.py`：造 v1/v2 两个版本 → 列表按 version_no 倒序；详情含 snapshot/outputs；restore v1 → shot 结构化字段回到 v1、新版本 v3 为 current、`note` 含 restore、`status` 从 approved 回 `video_ready`；locked → 409 `SHOT_LOCKED`；跨租户 404。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_version_api.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_version_api.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: shot version list detail and restore"`

### Task R3: 审片批注（评论 + 时间点）

**Files:**
- Create: `backend/app/modules/review/comment_service.py`, `backend/tests/integration/test_shot_comments.py`
- Modify: `backend/app/modules/review/router.py` 或 `storyboard/router.py`（按 API：`/shots/{id}/comments`、`/comments/{id}`）

**Interfaces:**
- Consumes: F6（ShotComment）、P3（shot 存在/软删）、G8（事件）
- Produces:
  - 端点：`GET /api/v1/shots/{id}/comments`（cursor，含 resolved 过滤）、`POST /shots/{id}/comments {body, timecode_ms?}`（body 长度 1..2000；`timecode_ms >= 0`）、`PATCH /comments/{id} {body?, resolved?: bool}`（改正文仅作者；`resolved: true` 写 `resolved_at`，项目成员均可 resolve）、`DELETE /comments/{id}`（仅作者，硬删行）；写 audit `comment.*`；`publish_event({"type":"comment.created",...})`

- [ ] **Step 1: 写失败测试** `test_shot_comments.py`：新增带 timecode 评论 → 列表可见、事件发布；非作者改正文 403；resolve 后 `resolved_at` 非空；空 body/超长 422；负 timecode 422；软删 shot 下评论 404；跨租户 404。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_shot_comments.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_shot_comments.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: shot review comments with timecode"`

### Task R4: 连续性规则（R1–R5）与 `continuity.check`

**Files:**
- Create: `backend/app/modules/continuity/{__init__.py,rules.py,service.py}`, `backend/app/workers/tasks/continuity.py`, `backend/tests/unit/test_continuity_rules.py`, `backend/tests/integration/test_continuity_check.py`
- Modify: `backend/app/modules/generation/generation_router.py`（接上 rerun `continuity` 分支）、`backend/app/workers/celery_app.py`（`continuity.check` → `check`）

**Interfaces:**
- Consumes: G2/G3（task、state、current version）、A4/A5（资产版本 ref_images）、P3（shot prev/next/锚点）、R1（建 review）
- Produces:
  - `rules.py`：纯函数 `check_shot_rules(shot, prev_shot, assets_by_id) -> list[Issue(rule, severity: Literal["hard","soft"], message, suggestion, target_stage)]`：
    - R1 资产连续（hard）：同场景相邻镜头 `costume_ids` 均非空且集合不同 → hard，`target_stage='keyframe'`
    - R2 轴线（hard）：同场景相邻且两者 `continuity_anchor` 都有 `axis` 或 `direction` 且值不同 → hard，`target_stage='keyframe'`
    - R3 站位（soft）：`positions` 同角色左右侧翻转 → soft
    - R4 时长（soft）：`len(dialogue) / duration_sec > 4` → soft
    - R5 参考图（hard）：`character_ids` 中角色资产 current_version 的 ref_images 无 `face`/`turnaround`；`scene_asset_id` 无 `layout` → hard，`target_stage='bind'`（绑定阶段，回退 assets_bound）
  - 端点 `POST /api/v1/shots/{id}/continuity-check`：要求 status `video_ready`、无活跃任务；`create_task(kind='continuity_check', purpose='continuity', input_snapshot={shot_id, shot_rev})` + `transition_shot(video_ready→continuity_checking)` + 入队 `continuity.check[str(task_id)]` → 202
  - worker `continuity.check(task_id)`：`with_tenant` → `claim_task` → 取 shot/prev/资产 → `check_shot_rules` → 写 `task.output = {passed: no_hard, issues: [...]}` → 无 hard：`transition_shot(continuity_checking→review_pending)` + 自动建 pending review（version=current）+ 通知；有 hard：按最高优先级 `target_stage` 回退（`assets_bound`/`keyframe_ready`/`video_ready`）、`failed_stage='continuity_check'`、建 pending review 附 issues 摘要、通知；soft issues 附在 `task.output`，不阻断
  - rerun `continuity` 分支：允许状态 `{video_ready, review_pending? no}` → 调同一 service 建任务（进入 continuity_checking）

- [ ] **Step 1: 写失败测试**：`test_continuity_rules.py` 每条规则正/反例（含空锚点、跨场景不比较、prev 为 None）；`test_continuity_check.py`：无违规 → `review_pending` + review 自动创建；R1 服装突变 hard → 回 `keyframe_ready` + failed_stage + review 存在；R5 缺 layout → 回 `assets_bound`；R4 soft → 仍进 review_pending 且 output 含 issue；rerun continuity 建任务并进入 continuity_checking。
- [ ] **Step 2: 跑失败**：两条 FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：两条 PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: continuity rules and check task"`

### Task R5: 字幕生成（SRT）

**Files:**
- Create: `backend/app/modules/render/subtitle_service.py`, `backend/app/workers/tasks/subtitle.py`, `backend/tests/unit/test_srt.py`, `backend/tests/integration/test_subtitle.py`
- Modify: `backend/app/workers/celery_app.py`（`subtitle.generate_episode` → `audio`）

**Interfaces:**
- Consumes: P4（dialogue lines）、P3（shots 顺序/时长）、A1（Storage）
- Produces:
  - `format_srt(cues: list[Cue(start_ms, end_ms, text)]) -> str`（`HH:MM:SS,mmm --> HH:MM:SS,mmm`）
  - `build_cues(shots_with_dialogues) -> list[Cue]`：按 episode 镜头顺序；每镜头用 `shot_dialogue` 行（空则 `shot.dialogue`）；镜头内按字数比例分配 `duration_sec*1000`；跨镜头连续时间轴
  - `generate_srt(session, episode_id) -> tuple[str, str]`（返回 srt 文本 + storage_key `tenants/{tid}/projects/{pid}/episodes/{eid}/subtitles.srt`）
  - Celery task `subtitle.generate_episode(episode_id)`：`with_tenant` → 生成并上传 → 写 `generation_task(kind='subtitle', status='succeeded', output={storage_key})`；R6 渲染内部直接调 `generate_srt`（不依赖预生成）

- [ ] **Step 1: 写失败测试**：`test_srt.py` 时间格式、按字数比例切分、多镜头跨时间轴、空对白跳过；`test_subtitle.py`：生成后对象存在、内容含台词文本；任务记录存在。
- [ ] **Step 2: 跑失败**：两条 FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：两条 PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: subtitle srt generation"`

### Task R6: 渲染导出（快照 / 分阶段 FFmpeg / AI 标识 / 审核 / 下载）

**Files:**
- Create: `backend/app/modules/render/{__init__.py,presets.py,_service.py,schemas.py,router.py}`, `backend/app/modules/render/ffmpeg_pipeline.py`, `backend/app/workers/tasks/render.py`, `backend/tests/integration/test_render.py`, `backend/tests/unit/test_render_preflight.py`
- Modify: `backend/app/workers/celery_app.py`（`render.episode` → `render`）、`deploy/compose/` render worker 网络/资源（F2 已有，确认无网络 + 资源限制）、`app/modules/project/preflight.py`（注册 render checks）

**Interfaces:**
- Consumes: G1（hold/settle）、G3、R5（`generate_srt`）、P5（`guard_media`）、A7（`media.derive`）、G8（事件）
- Produces:
  - `presets.py`：`PRESETS = {"vertical_9_16": {width:1080, height:1920, fps:30, video:"libx264", audio:"aac"}, "preview_720": {720x1280, 30fps}}`；`GET /api/v1/render-presets`
  - `POST /api/v1/episodes/{id}/render {preset="vertical_9_16", subtitle=true, bgm?: {storage_key, volume?}, ai_label?: {visible=true, text="AI生成", metadata=true}, force?}`：调 `validate_episode(action="render")`（blockers → 409 `PREFLIGHT_FAILED`）；快照 `shot_versions` = 按 `order_no` 的每个 shot 的 `current_version_id`（要求全部 `approved`/`rendered` 且未删，否则 blocker `SHOT_NOT_APPROVED`；缺 `outputs.video` → `MISSING_SHOT_OUTPUT`；`moderation_record(target_type='shot_output', target_id=shot_id, direction='output', status='passed')` 不存在 → `MODERATION_REQUIRED`）；创建 `render_job(status='queued', params={...}, shot_versions=[...], render_meta={})`；`episode.status='rendering'`；入队 `render.episode(str(job_id))` → 202
  - `GET /episodes/{id}/render-jobs`、`GET /render-jobs/{id}`、`GET /render-jobs/{id}/download`（302 到 `sign_media_url(output_url)`，写 audit `render.download`）
  - `ffmpeg_pipeline.render(session, render_job_id)`（task `render.episode`）：`with_tenant` → 置 job running/started_at；逐阶段落中间产物目录 `tenants/{tid}/projects/{pid}/episodes/{eid}/render/{job_id}/`：① normalize 每个镜头（scale+pad 到 preset、fps、libx264 yuv420p、audio aac 48k）② concat demuxer ③ 字幕（`subtitle=true`：`generate_srt` + 烧录 `subtitles=...:force_style=...`，字体只用白名单 `FONT_NAME` 环境默认 `Noto Sans CJK SC`）④ 混音（视频音 + 可选 bgm `amix` + `loudnorm`）⑤ AI 标识：显式 `drawtext=<text>` 右下角（带 box），隐式 mp4 metadata `comment=ai-short-drama render={job_id} content={job_id}`（`ai_label.metadata=true`）⑥ 上传 `.../final.mp4` → `guard_media(direction='output', target_type='render', target_id=job_id)` blocked → job failed `moderation_blocked` + 人工复核队列（`moderation_record`）+ episode 回退（`in_production`）+ 通知；通过 → job succeeded（output_url, duration_ms, render_meta={ffmpeg_version, font, preset, template_version="v1"}）；`transition_shot(approved→rendered)` 对快照内 shots（已 rendered 跳过）；episode.status='rendered'；`media.derive("render", job_id)` 可选；`publish_event({"type":"render.updated",...})`；`notify` 创建者；审计
  - 失败：job failed + error，镜头状态不变；幂等：同 job 重跑覆盖输出，Redis 锁 `lock:render:{job_id}` 防并发；沙箱参数：`run_ffmpeg(..., timeout_s)`、`-protocol_whitelist file,pipe`、render worker 无网络
- [ ] **Step 1: 写失败测试**：`test_render_preflight.py` 各 blocker（未 approve、缺 video、缺 moderation pass、无镜头）；`test_render.py`（`@pytest.mark.ffmpeg`）：用 mock 视频片段（`backend/tests/fixtures/mock.mp4` 复制到 shot outputs + 写 passed moderation + approved）→ 创建 render job → 执行 service → job succeeded、final 对象存在、shoot 状态 `rendered`、episode `rendered`、`ffprobe` 校验分辨率 1080x1920 / 编码 h264+aac / metadata 含 render id；`subtitle=false` 时不烧字幕；`ai_label.visible=false` 但 metadata 仍在（不可完全关闭隐式）；快照：创建 job 后再改镜头，渲染输出不受影响；`download` 302 到 `/media/` 且写审计；输出审核 blocked → job failed `moderation_blocked`、shots 不变、episode 回 `in_production`。
- [ ] **Step 2: 跑失败**：两条 pytest FAIL。
- [ ] **Step 3: 实现**（fixture 小 mp4 用 ffmpeg 生成或提交；`drawtext` 需要 fontconfig 字体，Docker/CI 镜像装 `fonts-noto-cjk`；测试环境无字体验证可退化为 box 水印仍检查 metadata——在任务注释写明）。
- [ ] **Step 4: 跑通过**：两条 PASS。
- [ ] **Step 5: 提交**：`git add backend deploy && git commit -m "feat: staged ffmpeg render with snapshot, ai labels and moderation gate"`

### Task R7: 通知中心（站内 + 邮件任务 + 偏好）

**Files:**
- Create: `backend/app/modules/notification/{__init__.py,service.py,router.py}`, `backend/app/workers/tasks/notify.py`, `backend/alembic/versions/0002_user_notification_prefs.py`, `backend/tests/integration/test_notifications.py`
- Modify: `backend/app/core/notify.py`（改调 `notification.service.notify` 并入队邮件）、`backend/app/workers/celery_app.py`（`notifications.send_email` → `orchestration`）、`backend/app/modules/generation/keyframe_service.py` / `video_service.py` / `billing/service.py` / `review/_service.py`（失败/stale/预算/审片通知统一走 `notify`）

**Interfaces:**
- Consumes: F6（Notification/AppUser/Notification 模型）、F8（`core.mail`）、G1（`notify` 最小版）
- Produces:
  - 迁移 `0002`：`ALTER TABLE app_user ADD COLUMN notification_prefs jsonb NOT NULL DEFAULT '{"in_app": true, "email": true}'`
  - `notification/service.py`：`notify(session, tenant_id, user_ids: list[UUID] | None, kind: str, payload: dict)`（`user_ids=None` → 租户 owner/admin；`payload` 过白名单只允许 `entity_id/shot_id/episode_id/project_id/review_id/task_id/url_path/amount/percent` 等 id/数值键，禁止 URL/token/PII；插入 notification 行 + 对 `email=true` 用户入队 `notifications.send_email`）；`list_notifications` / `mark_read` / `mark_all_read` / `get_setting` / `update_setting`
  - 端点：`GET /api/v1/notifications?unread=true`（cursor）、`POST /notifications/{id}/read`、`POST /notifications/read-all`、`PATCH /me/notification-settings {in_app?, email?}`
  - Celery task `notifications.send_email(notification_id)`：读 notification + user + pref；Redis `SETNX email:sent:{id} TTL 1d`（幂等）；`get_mailer().send(...)`；失败按 transient 重试 3 次
- [ ] **Step 1: 写失败测试** `test_notifications.py`：notify 产 notification 行并入队邮件任务；`send_email` 执行一次发一封，重复执行不重发（Redis 幂等）；`email=false` 用户只落站内信不丢邮件任务；payload 含 `url/token/email` 抛 ValueError；列表 `unread=true` 过滤、read/read-all 生效、跨租户 404；`PATCH /me/notification-settings` 持久化；review reject / stale / 预算告警路径各产生对应 notification（集成断言）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_notifications.py -v` → FAIL。
- [ ] **Step 3: 实现**（`notify` 统一入口替换 G1 的最小实现；`alembic upgrade head` 通过）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_notifications.py -v` PASS；`ruff`、`mypy` 通过。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: notification center with email worker and preferences"`
