# 03 Project / Script / Storyboard Implementation Plan（W1–W2）

> Executor: superpowers:executing-plans / subagent-driven-development。总纲见 `2026-12-25-ai-short-drama-mvp.md`。
> Spec: `docs/api.md` §3–§5、`docs/schema.sql`（project/project_member/episode/scene/shot/shot_dialogue/moderation_record）、`docs/celery-tasks.md` 任务 1–2、`docs/plan.md` §4 §5。

### Task P1: Project 与 ProjectMember CRUD、回收站/恢复

**Files:**
- Create: `backend/app/modules/project/{__init__.py,_service.py,schemas.py,router.py}`, `backend/tests/integration/test_projects.py`
- Modify: `backend/app/main.py`（挂 `/api/v1`）

**Interfaces:**
- Consumes: F7（auth/deps）、F9（`require_permission`、`get_tenant_id`）、F10（errors/pagination）、F11（audit/soft_delete）、F6（Project, ProjectMember）
- Produces: `project_service.create_project/get_project/update_project/soft_delete_project/list_projects/restore_project`；端点：`GET/POST /api/v1/projects`（cursor 分页、`?q=&status=`）、`GET/PATCH/DELETE /projects/{id}`、`GET/POST /projects/{id}/members`、`PATCH/DELETE /projects/{id}/members/{user_id}`、`GET /trash?project_id=`、`POST /projects/{id}/restore`；`PATCH` 接受 `name/description/cover_url/default_style_id/budget_credits`（白名单）+ `If-Match` 可省略（project 不做 rev）；创建项目写 audit `project.create`

- [ ] **Step 1: 写失败测试** `test_projects.py`：创建/查询/分页（cursor 往返）；`budget_credits` 不能为负（422）；删除后 `GET /projects/{id}` → 404、列表不含、`/trash` 含；`POST /projects/{id}/restore` 需 `project:manage` 且父级无约束；项目成员添加/改角色（manager/editor/reviewer/viewer）与越权 403；跨租户访问 404。
- [ ] **Step 2: 跑失败**：`cd backend && uv run pytest tests/integration/test_projects.py -v` → FAIL。
- [ ] **Step 3: 实现**（`get_alive_or_404` 统一软删作用域；所有写操作同事务调 `audit`）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_projects.py -v` PASS；`ruff`、`mypy` 通过。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: project and project member crud with trash restore"`

### Task P2: Episode CRUD 与剧本导入

**Files:**
- Create: `backend/app/modules/script/{__init__.py,_service.py,schemas.py,router.py}`, `backend/tests/integration/test_episodes.py`
- Modify: `backend/app/modules/project/_service.py`（episode 归 project 模块还是 script 模块：**episode 模型/CRUD 放 project 模块**，`script` 模块只放结构化相关端点；本任务在 project 模块实现 episode 服务/路由，script 模块建骨架）

**Interfaces:**
- Consumes: P1、F9（`entitlements.limits.max_script_chars`）、M5（无）
- Produces: 端点 `GET/POST /api/v1/projects/{id}/episodes`、`GET/PATCH/DELETE /episodes/{id}`、`POST /episodes/{id}/restore`、`POST /episodes/{id}/script`（`{text}` → 校验 `len(text) <= limits.max_script_chars` 否则 409 `QUOTA_EXCEEDED`；写 `script_raw`、`script_status='imported'`）、`GET /episodes/{id}/script`（返回 `script_raw/structured_script/script_status`）；`episode.order_no` 在同 project 未删内自动递增；`PATCH` 可改 `title/summary/budget_credits/target?（不在此）`

- [ ] **Step 1: 写失败测试** `test_episodes.py`：创建两集 order_no 1/2，软删第 1 集后可新建 order 1（部分唯一索引）；导入剧本超 `max_script_chars` → 409；导入成功 `script_status=imported`；`GET /episodes/{id}/script` 返回原文；删除后 404、trash 列出、restore 成功；跨租户 404。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_episodes.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_episodes.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: episode crud and script import"`

### Task P3: Scene / Shot CRUD、rev 乐观锁、锁定、排序、复制、批量更新

**Files:**
- Create: `backend/app/modules/storyboard/{__init__.py,_service.py,schemas.py,router.py}`, `backend/tests/integration/test_storyboard.py`

**Interfaces:**
- Consumes: P2、F11（soft_delete）、F10（errors）
- Produces:
  - 端点：`GET /api/v1/episodes/{id}/scenes`、`PATCH/DELETE /scenes/{id}`、`POST /scenes/{id}/restore`、`GET /scenes/{id}/shots`、`POST /scenes/{id}/shots`、`GET/PATCH/DELETE /shots/{id}`、`POST /shots/{id}/restore`、`POST /shots/{id}/duplicate`、`POST /scenes/{id}/shots/reorder {shot_ids}`、`POST /episodes/{id}/shots/batch-update`、`POST /shots/{id}/lock`、`POST /shots/{id}/unlock`
  - `storyboard_service.create_scene(session, tenant_id, episode_id, *, order_no=None, title=None, location_desc=None, time_of_day=None, summary=None, scene_asset_id=None, status="draft") -> Scene`（P5/P6 复用）
  - `storyboard_service.create_shot(session, tenant_id, episode_id, scene_id, *, order_no, status="draft", **fields) -> Shot`（P6 复用；自动维护 prev/next）
  - Shot 可写字段白名单：`duration_sec, shot_size, camera_angle, camera_move, action_desc, dialogue, emotion, character_ids, scene_asset_id, prop_ids, costume_ids, ref_image_ids, prompt, negative_prompt, continuity_anchor, budget_credits`。**不可写**：`status, current_version_id, tenant_id, created_by, rev, locked, prev_shot_id, next_shot_id`
  - PATCH `/shots/{id}` 必带 `If-Match: <rev>`（缺失 428 `PRECONDITION_REQUIRED`；不匹配 409 `STALE_WRITE`）；成功 `rev+1`、返回新 `rev`；若当前 status ∈ (`approved`,`rendered`) → 回退 `storyboard_ready` 并清 `failed_stage/last_error`；`locked=true` 拒绝 PATCH/DELETE/duplicate 来源?（duplicate 允许）→ 409 `SHOT_LOCKED`
  - reorder：`shot_ids` 必须等于该 scene 存活镜头集合，否则 422；重写 `order_no 1..n` 与 `prev_shot_id/next_shot_id`；软删镜头不参与
  - duplicate：复制结构化字段，`order_no` 排末尾，`status='storyboard_ready'`，`rev=1`，重算 prev/next
  - batch-update：`{items:[{shot_id, rev, fields}]}`，任一失败整批回滚（409 带 shot_id）

- [ ] **Step 1: 写失败测试** `test_storyboard.py`：`test_shot_patch_requires_if_match_and_conflict`（缺 If-Match 428；旧 rev 409 `STALE_WRITE`；成功 rev 递增）；`test_shot_locked_rejects_edit`；`test_patch_structured_resets_approved_to_storyboard_ready`（直接 SQL 把 status 置 `approved` 后 patch → `storyboard_ready`）；`test_reorder_maintains_prev_next`；`test_duplicate_appends_and_links`；`test_batch_update_atomic_on_conflict`；`test_client_cannot_write_status_or_tenant`（Pydantic 忽略/422）；`test_soft_delete_scene_shot_404_and_restore`；`test_shot_fields_tenant_isolation`（引用别租户 asset → 422）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_storyboard.py -v` → FAIL。
- [ ] **Step 3: 实现**（`apply_shot_patch(session, shot, fields, rev)` 内部服务供前端/任务复用；prev/next 维护函数 `_relink_scene(session, scene_id)`）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_storyboard.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: scene shot crud with optimistic lock, reorder and duplicate"`

### Task P4: 对白行（`shot_dialogue`）

**Files:**
- Create: `backend/app/modules/storyboard/dialogue_service.py`, `backend/tests/integration/test_dialogues.py`
- Modify: `backend/app/modules/storyboard/router.py`（`GET/PUT /api/v1/shots/{id}/dialogues`）

**Interfaces:**
- Consumes: P3
- Produces: 端点 `GET/PUT /api/v1/shots/{id}/dialogues`：PUT body `{items: [{order_no?, character_id?, voice_id?, text, emotion?}]}` 整表替换（事务内删旧插新，`order_no` 递增 1..n，`unique(shot_id, order_no)`）；同步把 `shot.dialogue = "".join(text)`（展示拼接）；`character_id` 必须是同租户 `asset_type='character'` 资产，否则 422 `INVALID_CHARACTER`；返回排序后的行

- [ ] **Step 1: 写失败测试** `test_dialogues.py`：PUT 两行后 GET 顺序正确且 `shot.dialogue` 为拼接文本；重复 `order_no` 自动重排；非 character 资产 / 跨租户 character_id → 422；空 items 清空；`locked` 镜头 PUT → 409 `SHOT_LOCKED`。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_dialogues.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_dialogues.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: structured dialogue lines per shot"`

### Task P5: 审核服务、剧本结构化任务与确认

**Files:**
- Create: `backend/app/modules/moderation/{__init__.py,service.py,schemas.py,router.py}`, `backend/app/modules/script/structure_service.py`, `backend/app/workers/tasks/script.py`, `backend/tests/integration/test_script_structure.py`, `backend/tests/integration/test_moderation_queue.py`
- Modify: `backend/app/modules/script/router.py`（structure/structured/confirm 端点）、`backend/app/workers/celery_app.py`（注册 task_routes：`script.*` → `llm`）、`backend/app/providers/adapters/mock.py`（MockLLM 对 `script_structure` prompt 返回可解析 JSON）

**Interfaces:**
- Consumes: P2、P3、M4/M5（`resolve_candidates`、`create_task`、`run_text_task`、`claim_task`）、F10（`AppError`）
- Produces:
  - `moderation/service.py`：`MODERATION_POLICY_VERSION`（settings 新字段，默认 `"v1"`）；`guard_text(session, *, tenant_id, project_id, target_type, target_id, text, direction: Literal["input","output"]) -> ModerationRecord`：本地词表（env `MODERATION_BLOCKLIST`，逗号分隔）命中或（有 `kind='moderation'` 路由时）provider 判定 → `status='passed'|'blocked'`，写 `moderation_record(policy_version)`；`assert_passed(rec)`（blocked 抛 `AppError("CONTENT_BLOCKED", 422)`）；`guard_media(session, ...)` 在 G4 复用同名接口预留
  - `script/schemas.py`：`StructuredScript(scenes: list[StructuredScene])`、`StructuredScene(title, location, time_of_day, summary, characters: list[str], actions: list[str], dialogues: list[StructuredDialogue(character, text)])`
  - 端点：`POST /api/v1/episodes/{id}/script/structure`：要求 `script_status in (imported, structured)`；`guard_text(input)`；`resolve_candidates(kind='llm', purpose='script_structure')`；`create_task(kind='script_structure', purpose='script_structure', prompt=结构化提示词+script_raw, input_snapshot={script_hash, episode_id})`；`script_status='structuring'`；入队 `script.structure_episode[str(task_id)]`；返回 202 `{task_id}`
  - `POST /episodes/{id}/script/structure` 的 worker `script.structure_episode(task_id)`：`with_tenant`（从 task.tenant_id）→ `claim_task` → `run_text_task` → JSON 解析为 `StructuredScript`（非法重试 1 次，重试用尽 `fail_task` invalid 并 `script_status='imported'`）→ `guard_text(output)` → 写 `episode.structured_script`、`script_status='structured'`；blocked → task failed `moderation_blocked`、`script_status='imported'`
  - `PATCH /episodes/{id}/script/structured`：确认前可改（Pydantic 校验 `StructuredScript`）
  - `POST /episodes/{id}/script/confirm`：要求 `script_status='structured'`；按 scenes 顺序调 `storyboard_service.create_scene`（已存在则跳过/报 409？规则：若该 episode 已有未删场景 → 409 `SCENES_EXIST`）；`script_status='confirmed'`；返回 scenes
  - 审核队列：`GET /api/v1/moderation/queue?status=blocked|manual_review`、`POST /moderation/{id}/review {decision: pass|block, note}`（`require_permission("project:review")`，写审计）

- [ ] **Step 1: 写失败测试**：
  - `test_script_structure.py`：端点 202 返回 task_id、episode 状态 `structuring`；直接调用 worker service（同步执行）后 `structured_script` 合法、`script_status='structured'`、生成 `generation_task(kind=script_structure)` + 1 条 attempt；脚本含 `BLOCK` → 输入被拦（422、无 task）；mock LLM 输出含 `BLOCK` → task failed `moderation_blocked`、状态回 `imported`、`moderation_record(status=blocked)`；confirm 后生成 scenes 且状态 `confirmed`；再次 confirm → 409 `SCENES_EXIST`；`PATCH structured` 后 GET 返回修改。
  - `test_moderation_queue.py`：blocked 记录出现在 queue；reviewer 通过后记录 `passed` + audit；非 reviewer 403。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_script_structure.py tests/integration/test_moderation_queue.py -v` → FAIL。
- [ ] **Step 3: 实现**（`MockLLMAdapter` 检测 prompt 含 `structured_script` 标记时返回固定 JSON，含 `BLOCK` 时返回含 `BLOCK` 文本）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_script_structure.py tests/integration/test_moderation_queue.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: moderation service, script structuring task and confirm"`

### Task P6: 分镜生成（按场景）与整集 fan-out

**Files:**
- Create: `backend/app/modules/storyboard/storyboard_gen.py`, `backend/app/workers/tasks/storyboard.py`, `backend/tests/integration/test_storyboard_gen.py`
- Modify: `backend/app/modules/storyboard/router.py`、`backend/app/workers/celery_app.py`（`storyboard.*` → `llm`）

**Interfaces:**
- Consumes: P3、P5、M4/M5、F9（`limits.max_shots_per_episode`）
- Produces:
  - `StoryboardDraft(shots: list[DraftShot(shot_size, camera_angle, camera_move, action_desc, dialogue, emotion, duration_sec, character_names: list[str])])`
  - 端点 `POST /api/v1/scenes/{id}/storyboard/generate`：body `{replace?: bool=false}`；场景已有未删镜头且 `replace=false` → 200 `{"skipped": true}`；否则：`guard_text(input=场景内容)`；`resolve_candidates(kind='llm', purpose='storyboard')`；`create_task(kind='storyboard', purpose='storyboard', prompt=分镜提示词+场景内容+角色列表)`；`replace=true` 时**先软删**旧镜头；入队 `storyboard.generate_scene[str(task_id)]`；返回 202 `{task_id}`
  - worker `storyboard.generate_scene(task_id)`：`with_tenant` → `claim_task` → `run_text_task` → 解析 `StoryboardDraft`（非法重试 1 次）→ `guard_text(output)` → 校验 `episode 镜头总数 ≤ limits.max_shots_per_episode`（超限 `fail_task` invalid `QUOTA_EXCEEDED`）→ 逐镜头 `storyboard_service.create_shot(status='storyboard_ready', order_no 递增, prev/next 维护)` → `scene.status='storyboard_ready'` → `publish_event(scene.project_id, {"type":"scene.storyboard_ready",...})`
  - 端点 `POST /api/v1/episodes/{id}/storyboard/generate {replace?}`：对 episode 每个未删 scene 调用上述逻辑（每 scene 一个 task），返回 `{tasks: [{scene_id, task_id}], skipped: [scene_id]}`；同样校验 `max_shots_per_episode`

- [ ] **Step 1: 写失败测试** `test_storyboard_gen.py`：单场景生成 → 2 个 shots、order 1/2、prev/next 正确、`scene.status=storyboard_ready`、task succeeded；已有镜头 `replace=false` → `{"skipped": true}` 不建 task；`replace=true` → 旧镜头软删（trash 可见）+ 新镜头；整集 fan-out 为每个 scene 建 task；输出 `BLOCK` → 任务 failed 且不建镜头；超过 `max_shots_per_episode` → task failed `QUOTA_EXCEEDED`。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_storyboard_gen.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_storyboard_gen.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: scene storyboard generation and episode fan-out"`

### Task P7: Preflight 校验框架

**Files:**
- Create: `backend/app/modules/project/preflight.py`, `backend/tests/integration/test_preflight.py`
- Modify: `backend/app/modules/script/router.py` 或 `project/router.py`（`POST /api/v1/episodes/{id}/preflight`）

**Interfaces:**
- Consumes: P2/P3、`billing.service.available_credits`（M5）、F9
- Produces:
  - `Blocker(code: str, shot_id: UUID | None = None, message: str)`、`PreflightResult(blockers: list[Blocker], warnings: list[str], estimated_credits: Decimal, available_credits: Decimal)`
  - `register_check(action: Literal["generate","render"], fn: Callable[[Session, UUID, Episode], list[Blocker]])`（模块导入时注册，供 A/G/R 计划追加）
  - `validate_episode(session, tenant_id, episode_id, action) -> PreflightResult`（单一校验器：generate/render 端点与任务入口复用）
  - 内置检查：`script_status != 'confirmed'` → `SCRIPT_NOT_CONFIRMED`；无未删场景 → `NO_SCENES`；无未删镜头 → `NO_SHOTS`；存在 `deleted_at` 父级引用；`available_credits` 原样返回（`estimated_credits` 由后续已注册估算检查累加，默认 0）
  - 端点 `POST /api/v1/episodes/{id}/preflight {action: "generate"|"render"}` → `PreflightResult` JSON（纯读无副作用）

- [ ] **Step 1: 写失败测试** `test_preflight.py`：未确认 → blocker `SCRIPT_NOT_CONFIRMED`；无镜头 → `NO_SHOTS`；注册一个假 check 返回 blocker → 出现在结果；非法 action → 422；接口返回 `available_credits`。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_preflight.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_preflight.py -v` PASS；`ruff`、`mypy` 通过。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: episode preflight validation framework"`
