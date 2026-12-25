# 05 Generation / Billing / Pipeline Implementation Plan（W4–W5）

> Executor: superpowers:executing-plans / subagent-driven-development。总纲见 `2026-12-25-ai-short-drama-mvp.md`。
> Spec: `docs/api.md` §3/§7/§10、`docs/celery-tasks.md` 任务 4–6/9/10、`docs/schema.sql`（generation_task/generation_attempt/credit_hold/credit_ledger/shot_version/render 等）、`docs/model-gateway.md`、`docs/plan.md` §4。

### Task G1: 计费核心（预扣 / 结算 / 释放 / 预算 / 每日上限 / 告警）

**Files:**
- Create: `backend/app/core/notify.py`（最小版：`notify(session, tenant_id, user_ids: list[UUID] | None, kind, payload)` 写 `notification` 行）
- Modify: `backend/app/modules/billing/service.py`（扩展 M5）、`backend/app/modules/billing/router.py`（新建）、`backend/app/main.py`、`backend/tests/integration/test_billing.py`

**Interfaces:**
- Consumes: M5（`available_credits`、`consume_direct`、`effective_price`、`resolve_candidates`）、F6、F9（`resolve_entitlements`）
- Produces（`billing/service.py`）：
  - `create_hold(session, *, tenant_id, task_id, amount: Decimal, project_id=None, episode_id=None, shot_id=None, force: bool = False) -> CreditHold`：锁 `billing_account FOR UPDATE`；`tenant.status=='suspended'` → 403 `TENANT_FROZEN`；`amount <= available`（余额 − 所有 held）否则 402 `INSUFFICIENT_AVAILABLE_CREDITS`；`daily_credit_cap`（`limits.daily_credit_cap`）校验今日 consume+held+amount 否则 402 `SPEND_CAP_REACHED`；预算校验（project/episode/shot 的 `budget_credits` 非空时：该 scope 已耗+held+amount ≤ budget；超限且 `force=False` → 409 `BUDGET_EXCEEDED`；`force=True` 需调用方已验权并写 audit `budget.force`）；插入 `credit_hold(status='held')`
  - `settle_hold(session, task_id, actual_credits: Decimal) -> CreditLedger`：锁账户；hold must be `held`（幂等：已 settled 直接返回已有 consume；已 released 抛 409）；写 `credit_ledger(consume)`（`balance_after = balance - actual`，允许负数，仅差额部分）；hold→settled；调用 `_check_budget_alerts(session, hold, actual_credits)`（project/episode 预算 80%/100% 跨线时 `notify` 一次）
  - `release_hold(session, task_id) -> None`（held→released，幂等）
  - `estimate_credits(session, tenant_id, *, kind, purpose, params: dict, shot_id: UUID | None = None) -> Estimate(estimated_credits: Decimal, detail: dict)`：`resolve_candidates` 取首选候选；单位数：`request/image`=1，`second`=`params.get("duration")` 或 shot.duration_sec，`1k_tokens`=`max(1, chars/4/1000)`；`credits = unit_price * units * credit_rate`（向上取 2 位）
  - `budget_remaining(session, tenant_id, project_id, episode_id, shot_id) -> Decimal | None`（三级预算取最小剩余）
  - 端点：`GET /api/v1/billing/summary` → `{balance, held, available, period_grant, period_consumed, storage_bytes, limits_usage}`；`GET /billing/ledger`（cursor）；`GET /api/v1/pricing/estimate?shot_id=&kind=` → `{estimated_credits, budget_remaining, available_credits, allowed, reason?}`；`GET /api/v1/projects/{id}/costs?group_by=episode|shot|day&from=&to=` → `{items:[{key, credits, provider_cost, margin}], totals}`（聚合 `credit_ledger(consume)` 与 `generation_attempt.cost_amount`）；`GET /api/v1/usage` → `quota_usage` 行列表（当前周期）

- [ ] **Step 1: 写失败测试** `test_billing.py`：`test_hold_settle_ledger_and_balance`（成功结算后 balance 减少、ledger 一条、hold settled）；`test_concurrent_holds_cannot_overspend`（20 线程并发 create_hold，余额只够 5 个 → 恰 5 成功 15 个 402）；`test_over_hold_settle_allows_negative_and_blocks_next`（hold 10 实际 15 → 余额 −5、下一个任务 402）；`test_failed_task_release_restores_available`；`test_budget_80_100_alert_once`；`test_daily_cap_and_frozen_tenant`；`test_settle_idempotent_no_double_consume`；`test_estimate_matches_price_units`；`test_project_costs_group_by`（按 shot/day 聚合 credits 与 provider_cost、margin 正确）。
- [ ] **Step 2: 跑失败**：`cd backend && uv run pytest tests/integration/test_billing.py -v` → FAIL。
- [ ] **Step 3: 实现**（`SELECT … FOR UPDATE` 锁账户；并发测试用线程 + 独立连接）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_billing.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: billing holds settle budget caps and estimate"`

### Task G2: 任务编排 `prepare_task`、任务 API（列表/详情/取消）

**Files:**
- Create: `backend/app/modules/generation/orchestrator.py`, `backend/app/modules/generation/router.py`, `backend/tests/integration/test_task_api.py`

**Interfaces:**
- Consumes: M4/M5（`resolve_candidates`、`create_task`、`claim_task`）、G1（`create_hold`、`release_hold`、`estimate_credits`）、F9（`limits.concurrency`、`limits.max_queued_tasks`）
- Produces:
  - `prepare_task(session, *, tenant_id, project_id, episode_id, shot_id, kind: Literal["keyframe","video","tts","continuity"], purpose: str, request_params: dict, prompt: str | None, negative_prompt: str | None, extra_snapshot: dict, user_id: UUID | None, expect_status: set[str] | None = None, to_status: str | None = None, idempotency_key: str | None = None, force: bool = False) -> GenerationTask`：`pg_advisory_xact_lock(hash(tenant_id))`；校验 `count(queued+running) < limits.concurrency` 与 `count(queued) < limits.max_queued_tasks`（超限 409 `QUOTA_EXCEEDED`）；`resolve_candidates`；`shot_rev` 与引用 `asset_version` ids 写入 snapshot；`create_task`（快照含候选链+单价+shot_rev）；`create_hold(amount=estimate)`；若 `expect_status/to_status` 给 → `transition_shot`；返回 task
  - 端点：`GET /api/v1/tasks?project_id=&shot_id=&kind=&status=`、`GET /tasks/{id}`（含 `attempts[]`：provider/model/cost/耗时/错误/provider_job_id）、`POST /tasks/{id}/cancel`：queued → canceled + `release_hold`；running → `status='canceled'`（attempt 仍 running 的由 poll_jobs/worker 边界处理）
- [ ] **Step 1: 写失败测试** `test_task_api.py`：并发配额（`concurrency=1` 时第二个 prepare → 409 `QUOTA_EXCEEDED`）；`max_queued_tasks` 超限 409；任务详情返回 attempts 数组（含 provider/model/cost/error/provider_job_id）；cancel queued → canceled 且 hold released；取消已运行任务置 canceled；跨租户 task 404；`Idempotency-Key` 同 payload 返回同一 task；异 payload 409 `IDEMPOTENCY_CONFLICT`。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_task_api.py -v` → FAIL。
- [ ] **Step 3: 实现**（advisory lock 用 `SELECT pg_advisory_xact_lock(hashtext(:tid::text))`）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_task_api.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: task orchestration quota checks and task api"`

### Task G3: 全量镜头状态机、版本写入（行锁取号）与 stale 规则

**Files:**
- Create: `backend/app/modules/generation/version_service.py`, `backend/tests/unit/test_state_machine.py`, `backend/tests/integration/test_shot_versions.py`
- Modify: `backend/app/modules/generation/state_machine.py`（A6 已建 CAS 函数，本次补全表）

**Interfaces:**
- Consumes: A6（`transition_shot`）、F6（Shot/ShotVersion）
- Produces:
  - `state_machine.py`：`ALLOWED: dict[str, set[str]]`（`draft→{storyboard_ready}`、`storyboard_ready→{assets_bound}`、`assets_bound→{keyframe_generating}`、`keyframe_generating→{keyframe_ready,assets_bound}`、`keyframe_ready→{video_generating}`、`video_generating→{video_ready,keyframe_ready}`、`video_ready→{continuity_checking}`、`continuity_checking→{review_pending,video_ready,keyframe_ready}`、`review_pending→{approved,storyboard_ready,keyframe_ready,video_ready}`、`approved→{rendered,storyboard_ready}`、`rendered→{}`）；`can_transition(src, dst) -> bool`；`transition_shot(session, shot_id, expect, to, **fields)` 校验 `to` 合法且 CAS 0 行返回 False
  - `version_service.py`：`shot_snapshot(shot) -> dict`（结构化字段）；`write_shot_version(session, *, shot_id, snapshot: dict, outputs: dict, source_task_ids: list[UUID], shot_rev_at_create: int | None, note: str | None = None) -> tuple[ShotVersion, bool]`：对 shot 行 `SELECT … FOR UPDATE`；`stale = (shot.rev != shot_rev_at_create) or shot.locked`；`version_no = max+1` 插入 `shot_version(stale=stale, outputs)`；**非 stale** 才更新 `shot.current_version_id` 与 `rev` 不变；返回 `(version, stale)`；`update_current_version_outputs(session, shot_id, patch: dict) -> ShotVersion`（合并 outputs，用于 TTS）
- [ ] **Step 1: 写失败测试**：`test_state_machine.py` 遍历 `ALLOWED` 全表 + 非法转换拒绝 + CAS 并发；`test_shot_versions.py`：版本号连续递增（并发两个 session 串行化）；`stale`：创建时 `shot_rev_at_create` 与当前 rev 不一致 → `stale=true`、`current_version_id` 不变；`locked=true` 同理；非 stale 更新 current；`update_current_version_outputs` 合并 audio 不丢 video。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/unit/test_state_machine.py tests/integration/test_shot_versions.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：两条 PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: full shot state machine, version writer and stale rule"`

### Task G4: `keyframe.generate`（快照输入 / 审核门禁 / 缓存 / fallback / stale / 结算）

**Files:**
- Create: `backend/app/workers/tasks/keyframe.py`, `backend/app/modules/generation/keyframe_service.py`, `backend/tests/integration/test_keyframe_generation.py`
- Modify: `backend/app/workers/celery_app.py`（`keyframe.generate` → `image` 队列）、`backend/app/core/config.py`（`MODERATION_POLICY_VERSION="v1"` 已在 P5）

**Interfaces:**
- Consumes: G1（`settle_hold`、`release_hold`）、G2/G3（task、attempt、state machine、version writer）、A1/A5（Storage、consent）、P5（`guard_text`、`guard_media`）、A7（`media.derive` 入队）
- Produces:
  - `keyframe_service.build_keyframe_task(session, *, tenant_id, project_id, episode_id, shot_id, params: dict | None, user_id, idempotency_key=None, force=False) -> GenerationTask`：要求 shot `status=='assets_bound'`、未锁、未删；`require_asset_consents_for_shot`；组装 `input_snapshot`：`prompt`（`shot.prompt` 或按结构化字段拼装）+ style prompt（project.default_style 的 `attributes.prompt`）+ `refs`（character 当前版本 `ref_images`、scene `layout`、costume 的 storage_key 列表，快照 `asset_version` ids）、`shot_rev`、候选链与单价；调 `prepare_task(kind="keyframe", purpose="main_shot", expect_status={"assets_bound"}, to_status="keyframe_generating")`
  - `keyframe_service.generate_keyframe(session, task_id: UUID)`（Celery task `keyframe.generate` 调它）：
    1. 读 task → `with_tenant(task.tenant_id)` → `claim_task`（None 则返回）
    2. 读 shot：若 `deleted_at`/`status` 非预期 → `fail_task` + `release_hold`
    3. `guard_text(input=prompt)` blocked → fail `moderation_blocked` + 回退 `assets_bound` + release
    4. 计算 `input_hash = sha256(kind|model_key|prompt|negative|params|ref asset_version ids)`；同租户存在 succeeded、审核 passed、`policy_version` 一致且 `output.storage_key` 存在的 task → 复用：写 `cache_hit_task_id`、`output`、`cost_credits=0`、`release_hold`、`write_shot_version`、正常推进，返回
    5. 候选循环（≤2 fallback）：`start_attempt` → `build_adapter` → `generate_image(ImageReq(...参考图字节...))` → transient：`finish_attempt(failed)` 继续；content/invalid：`finish_attempt(failed)` 跳出 fail
    6. 成功：上传 `tenants/{tid}/projects/{pid}/shots/{sid}/keyframe/{attempt_id}.{ext}`（`add_storage_usage`）→ `guard_media(session, tenant_id=..., project_id=..., target_type='shot_output', target_id=shot_id, data=image_bytes, content_type='image/png', direction='output')` blocked → attempt failed `moderation_blocked` + 任务 failed + 回退 `assets_bound` + release
    7. `write_shot_version(shot_rev_at_create=snapshot.shot_rev, outputs={keyframe:{storage_key,width,height}}, source_task_ids=[task.id])`；若 `stale`：不推进状态，`settle_hold(actual)`、`succeed_task`、`notify` 用户（stale 通知）并返回
    8. 非 stale：`transition_shot(keyframe_generating→keyframe_ready)`；`settle_hold(actual_credits)`；`succeed_task`；`media.derive("shot_version", version.id)`；`publish_event`
    9. 全部失败：`fail_task`；释放 hold；回退 `assets_bound` + `failed_stage='keyframe'` + `last_error`；`notify` 任务失败

- [ ] **Step 1: 写失败测试** `test_keyframe_generation.py`（MockImageAdapter）：
  - `test_happy_path`：绑定镜头 → build task → 执行 → shot `keyframe_ready`、current version 有 keyframe、attempt succeeded、hold settled、ledger consume 一条、对象已上传、`media.derive` 已入队（spy）、事件已发布。
  - `test_cache_hit_reuses_output_no_charge`：同参数第二个镜头/任务命中缓存 → 无 provider 调用、`cache_hit_task_id` 写入、`cost_credits=0`、hold released。
  - `test_transient_fallback_second_candidate`：mock 首选抛 transient、次选成功 → 2 条 attempt、task 最终候选为次选、成本汇总。
  - `test_moderation_blocked_rolls_back`：输出含 `BLOCK` → task failed `moderation_blocked`、shot 回 `assets_bound`、`failed_stage=keyframe`、`moderation_record` 存在、hold released。
  - `test_stale_result_does_not_advance`：建 task 后 `PATCH` 镜头（rev+1）再执行 → 新 `shot_version.stale=true`、`current_version_id` 不变、status 不变、任务 succeeded、hold settled、通知存在。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_keyframe_generation.py -v` → FAIL。
- [ ] **Step 3: 实现**（参考图字节从 `Storage.get` 读取；mock 图片 adapter 忽略图片内容）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_keyframe_generation.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: keyframe generation with moderation, cache, fallback and stale handling"`

### Task G5: 视频两段式（`video.submit` / `providers.poll_jobs` / `video.finalize`）

**Files:**
- Create: `backend/app/workers/tasks/video.py`, `backend/app/workers/tasks/poll_jobs.py`, `backend/app/modules/generation/video_service.py`, `backend/tests/integration/test_video_generation.py`
- Modify: `backend/app/workers/celery_app.py`（`video.submit`/`video.finalize` → `video`；`providers.poll_jobs` → `orchestration`，beat 每 10s；app 配置 `worker-orch` 等已在 F2 compose）

**Interfaces:**
- Consumes: G1–G4（task/attempt/hold/state/version/notify/events）、M4/M5（`build_adapter`、`start_attempt`、`finish_attempt`）
- Produces:
  - `video_service.build_video_task(...)`：要求 shot `keyframe_ready`；snapshot 含 `keyframe storage_key`、运镜/动作/情绪 prompt、`duration_sec`、候选链、`shot_rev`；`prepare_task(kind="video", purpose="main_shot", expect_status={"keyframe_ready"}, to_status="video_generating")`
  - `video_service.submit_video(session, task_id)`（task `video.submit`）：claim；前置校验（deleted/locked/status）；`guard_text(input)`；缓存命中 → 复用 output 走 finalize 逻辑（cost 0）；`start_attempt` → `adapter.submit_video(VideoReq(...))` → 写 `provider_job_id`、`next_poll_at=now()+8s`、`deadline_at=now()+25min`；submit 失败按 transient fallback/content fail 处理
  - `video_service.poll_due_attempts()`（task `providers.poll_jobs`）：Redis `SET lock:poll_jobs NX EX 30` 单实例；`SELECT a.id FROM generation_attempt a JOIN generation_task t ON t.id=a.task_id WHERE a.status='running' AND a.provider_job_id IS NOT NULL AND a.next_poll_at <= now() AND t.status='running' ORDER BY a.next_poll_at LIMIT 50 FOR UPDATE SKIP LOCKED`；`ThreadPoolExecutor(8)` 并发 `adapter.poll(job_id)`（每个 poll 用独立 `with_tenant` session；整体时间预算 5s，未完成的留待下轮）；pending → `next_poll_at = now() + 8..15s`；succeeded → 入队 `video.finalize(task_id, attempt_id)`；failed/`deadline_at<now()` → transient 且有下一候选 → 新 `start_attempt` + `submit_video`；否则 attempt failed + task failed + 回退 `keyframe_ready` + release hold + notify；content → 同失败不 fallback；task 已被取消 → `adapter.cancel(job_id)` + attempt canceled + release + 回退
  - `video_service.finalize_video(session, task_id, attempt_id)`（task `video.finalize`）：`adapter.fetch(job_id)` → 上传 MinIO（`add_storage_usage`）→ `guard_media(direction='output')` blocked → fail/rollback/release；通过 → `write_shot_version`（stale 检查；stale 时不推进、settle+succeed+notify）→ 非 stale：`transition_shot(video_generating→video_ready)` → `settle_hold(actual)` → `succeed_task` → `media.derive("shot_version")`（poster/preview）→ `publish_event`
- [ ] **Step 1: 写失败测试** `test_video_generation.py`（MockVideoAdapter：submit 返回 job id；poll 第一次 pending、第二次 succeeded；fetch 返回 mock mp4）：`test_submit_then_poll_then_finalize`（手动调 submit → poll → finalize；断言 status `video_ready`、version outputs.video、attempt 记录 provider_job_id/next_poll_at/deadline_at、settle、media.derive 入队、事件）；`test_poll_marks_pending_then_succeeded`；`test_deadline_exceeded_fails_and_releases`；`test_transient_poll_fallback_creates_second_attempt`；`test_cancel_running_attempt_cancels_provider_and_releases`；`test_poll_jobs_lock_prevents_double_run`（第二进程 `SET NX` 失败返回）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_video_generation.py -v` → FAIL。
- [ ] **Step 3: 实现**（`poll_jobs` 测试直接调 `poll_due_attempts()`，不依赖 beat 调度）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_video_generation.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: two-phase video generation with polling, fallback and cancellation"`

### Task G6: `tts.generate`（按对白行 / 授权校验 / 不占状态机）

**Files:**
- Create: `backend/app/workers/tasks/tts.py`, `backend/app/modules/generation/tts_service.py`, `backend/tests/integration/test_tts_generation.py`
- Modify: `backend/app/workers/celery_app.py`（`tts.generate` → `audio`）

**Interfaces:**
- Consumes: P4（`shot_dialogue`）、A5（`require_valid_consent`）、G1/G2/G3、M4/M5、P5（`guard_text`/`guard_media`）
- Produces:
  - `tts_service.build_tts_task(session, *, shot_id, user_id, params=None, idempotency_key=None) -> GenerationTask`：读 `shot_dialogue` 行（为空则回退 `[DialogueLine(character_id=None, voice_id=None, text=shot.dialogue, emotion=shot.emotion)]`，`shot.dialogue` 为空 → 422 `NO_DIALOGUE`）；对每行 character（若 `attributes.get("real_person")` 或行带 `voice_id` 且 settings `VOICE_CLONE_REQUIRES_CONSENT` 默认 true 且 character 标记 `cloned_voice`）→ `require_valid_consent(..., 'voice')`；snapshot 含 lines（text/voice_id/character_id/emotion）；`prepare_task(kind="tts", purpose="voice", expect_status=None, to_status=None)`（不改镜头状态）
  - `tts_service.generate_tts(session, task_id)`：claim；`guard_text` 逐行输入；逐行（每个 line 一个 attempt 或一个 attempt 内多次？**按行一个 task 一次尝试循环**：每条 line 调 adapter.generate_tts，记录 attempt per line？attempt_no 递增，同一候选；简化：每行一次 attempt）→ 上传音频 `tenants/{tid}/projects/{pid}/shots/{sid}/audio/{attempt_id}.mp3` → `guard_media` 输出审核（audio）→ 行结果 `{order_no, dialogue_id, character_id, storage_key, duration_ms}`；全部成功 → `update_current_version_outputs(shot_id, {"audio": lines})`（无 current version 则 `write_shot_version(outputs={"audio": lines})` 非 stale 规则不推进状态）；`settle_hold`；`succeed_task`；`publish_event`；任一行 blocked/failed → 整任务失败，其余已上传行回滚清理（保留对象可清理）并 release hold
- [ ] **Step 1: 写失败测试** `test_tts_generation.py`（MockTtsAdapter）：两行不同 `voice_id`/`character_id` → 2 条 attempt、outputs.audio 2 条、状态不变、settle；无对话行回退 `shot.dialogue`；`shot.dialogue` 为空 → 422 `NO_DIALOGUE`；real_person 角色缺 voice consent → 422 `CONSENT_REQUIRED`；输出 `BLOCK` → task failed `moderation_blocked`、hold released、shot 状态不变。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_tts_generation.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_tts_generation.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: per-line tts generation with consent and moderation"`

### Task G7: 生成端点、单镜头重跑、批量重跑、整集 fan-out

**Files:**
- Create: `backend/app/modules/generation/generation_router.py`, `backend/app/workers/tasks/batch.py`, `backend/tests/integration/test_generation_endpoints.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Consumes: G2/G4/G5/G6 builders、G3、P3、P7
- Produces:
  - 端点：`POST /api/v1/shots/{id}/keyframe/generate`、`POST /shots/{id}/video/generate`、`POST /shots/{id}/tts/generate`（支持 `Idempotency-Key` 头，body `{params?, prompt?, force?}` → 202 `{task_id}`）；`POST /shots/{id}/rerun {stage: keyframe|video|tts|continuity}`；`POST /shots/batch-rerun {shot_ids, stage}` → `{tasks, errors}`；`POST /episodes/{id}/generate {stages: [keyframe|video|tts]}` → 先 `validate_episode(action="generate")`（blockers → 409 `PREFLIGHT_FAILED` 带 blockers），再对每个镜头按当前状态可推进的 stage `build_*_task` fan-out，返回 `{tasks, skipped}`
  - rerun 规则：`keyframe`：要求无活跃任务；状态 ∈ `{keyframe_ready, video_ready, review_pending, approved, rendered}` → 先 `transition_shot(... to='assets_bound')` 再 build keyframe；`video`：状态 ∈ `{video_ready, review_pending, approved, rendered, video_generating? no}` → 回 `keyframe_ready` 再 build；`tts`：直接 build（不改状态）；`continuity`：回 `video_ready` 并入队 `continuity.check`（R4 实现后接上，本任务先返回 409 `NOT_AVAILABLE` 直到 R4 — 在 R4 修改此分支）；locked shot → 409 `SHOT_LOCKED`
  - `workers/tasks/batch.py`：`batch.rerun_shots(shot_ids, stage, user_id)`（调同一 service，供大批量/运营重投）

- [ ] **Step 1: 写失败测试** `test_generation_endpoints.py`：keyframe 端点 202 + shot 状态 `keyframe_generating` + 任务存在 + hold 存在；状态不对（`draft`）→ 409 `STATE_CONFLICT`；locked → 409 `SHOT_LOCKED`；rerun keyframe 从 `keyframe_ready` → 新任务且状态回 `keyframe_generating`；rerun video 从 `video_ready`；batch-rerun 部分成功部分错误（未绑定镜头）；episode generate 先 preflight（未确认 → 409 `PREFLIGHT_FAILED`）；fan-out 只创建当前可推进的 stage；`Idempotency-Key` 重放返回同一 task。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_generation_endpoints.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_generation_endpoints.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: generation endpoints, rerun, batch rerun and episode fan-out"`

### Task G8: SSE 事件流与一次性 ticket

**Files:**
- Create: `backend/app/core/events.py`, `backend/app/modules/project/events_router.py`, `backend/tests/integration/test_sse_events.py`
- Modify: `backend/app/main.py`、`backend/app/workers/celery_app.py`（publish 使用同步 redis）

**Interfaces:**
- Consumes: F1（REDIS_URL）、F10、F9（project 成员校验）
- Produces:
  - `publish_event(project_id, event: dict)`：强制白名单键 `{type, project_id, entity_id, status, error, ts}`，出现 `url/token/storage_key/secret/email` 等键直接 `ValueError`（载荷卫生）；`redis.publish(f"project:{project_id}:events", json)`
  - `issue_sse_ticket(user_id, tenant_id, project_id) -> tuple[str, datetime]`：随机 32 字节 token，Redis `SETEX sse:ticket:{sha256(token)} 30 {json}`；`consume_sse_ticket(ticket) -> SSETicket`（`GETDEL` 单次；过期/不存在 → 401 `INVALID_TICKET`）
  - 端点：`POST /api/v1/projects/{id}/events/ticket`（需项目成员）→ `{ticket, expires_at}`；`GET /api/v1/projects/{id}/events?ticket=`（StreamingResponse `text/event-stream`）：校验 ticket 的 project 匹配；`redis.pubsub().subscribe(f"project:{id}:events")`；`data: <json>\n\n`；每 15s `: ping\n\n`；客户端断开清理订阅
- [ ] **Step 1: 写失败测试** `test_sse_events.py`：ticket 单次使用（第二次 401）、过期 401、跨项目 ticket 403；发布事件后 SSE 流收到该 event 且字段只在白名单；`publish_event` 传入含 `storage_key/url/token` 的 payload 抛 `ValueError`；跨租户用户拿 ticket → 404。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_sse_events.py -v` → FAIL。
- [ ] **Step 3: 实现**（SSE 端点用测试客户端异步读取 1 条事件即可，不阻塞测试）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_sse_events.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: sse event stream with one-time tickets and payload hygiene"`

### Task G9: 存储生命周期清理、对账与保留期

**Files:**
- Create: `backend/app/workers/tasks/storage_lifecycle.py`, `backend/app/modules/generation/storage_service.py`, `backend/tests/integration/test_storage_lifecycle.py`
- Modify: `backend/app/workers/celery_app.py`（beat：`storage.lifecycle_cleanup` 每天、`storage.reconcile` 按需）、`backend/app/core/config.py`（`KEEP_SHOT_VERSIONS=20`, `FAILED_OUTPUT_TTL_DAYS=7`, `TASK_PAYLOAD_RETENTION_DAYS=30`）

**Interfaces:**
- Consumes: A1（Storage、`add_storage_usage`）、G3（ShotVersion）、M5（GenerationTask/Attempt）、F6（Upload/ModerationRecord）
- Produces:
  - `cleanup_tenant(session, tenant_id) -> dict`（返回统计）：
    1. 每个 shot 仅保留最近 `KEEP_SHOT_VERSIONS` 个 `shot_version`（current 永远保留），更老的版本：删除 outputs/thumb/poster/preview 对象、置空其 outputs/derivatives、delete 行；扣减 storage_bytes
    2. `generation_task` failed/canceled 且 `finished_at < now()-7d` 的 `output` 对象、`generation_attempt.provider_raw_key`、`moderation_record.raw_key` 清理（置空 + 删对象 + 扣配额）
    3. 已完成（succeeded/failed/canceled）且 `finished_at < now()-30d` 的 task：`prompt=None`、`input_snapshot=None`（保留结构统计）
    4. 孤儿对象：列出 bucket 中 `tenants/` 下未被任何 DB 列引用的对象且 `LastModified < now()-24h` → 删除
  - `reconcile() -> dict`：返回 `{missing_objects: [...], orphan_objects: [...]}`（恢复后对账用，不改数据）
  - Celery tasks：`storage.lifecycle_cleanup`（按租户循环）、`storage.reconcile`（运维手动触发，输出写日志/审计）

- [ ] **Step 1: 写失败测试** `test_storage_lifecycle.py`：造 25 个 shot_version（含 current 最老也保留）→ 清理后剩 20 个、旧对象被删、storage_bytes 减少；failed task 8 天前产物被清、2 天前保留；31 天前成功 task 的 prompt/input_snapshot 置空；孤儿对象（直接在 MinIO 放一个 25h 前对象）被删、新对象不动；`reconcile` 报告 missing/orphan 正确。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_storage_lifecycle.py -v` → FAIL。
- [ ] **Step 3: 实现**（MinIO `LastModified` 通过 list_objects_v2 过滤；测试可通过直接改对象 metadata 或注入时钟函数 `now_fn` 控制时间）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_storage_lifecycle.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: storage lifecycle cleanup, retention and reconcile"`

### Task G10: Preflight 接入（生成侧：授权 / 预算 / 估算 / 活跃任务）

**Files:**
- Create: `backend/app/modules/generation/preflight_checks.py`, `backend/tests/integration/test_preflight_generation.py`
- Modify: `backend/app/modules/project/preflight.py`（若需暴露 `PreflightResult` import；无需改签名）

**Interfaces:**
- Consumes: P7（`register_check`、`validate_episode`）、A5/A6、G1（`estimate_credits`、`available_credits`、`budget_remaining`）、G2（`GenerationTask`）
- Produces: 模块导入时 `register_check("generate", check_bind)`（A6 已注册，保持）/`check_consents`（复用 `require_asset_consents_for_shot`，捕获 → `CONSENT_REQUIRED`）/`check_active_tasks`（同镜头存在 queued/running → `TASK_ACTIVE`）/`check_credits`（对每个待生成镜头按 `estimate_credits` 求和 → 填 `estimated_credits`；`estimated_credits > available_credits` → `INSUFFICIENT_AVAILABLE_CREDITS`；超预算 → `BUDGET_EXCEEDED`）

- [ ] **Step 1: 写失败测试** `test_preflight_generation.py`：已确认+绑定+有余额 → `blockers=[]` 且 `estimated_credits>0`；缺证件 → `CONSENT_REQUIRED`；有活跃任务 → `TASK_ACTIVE`；余额不足 → `INSUFFICIENT_AVAILABLE_CREDITS`；预算不足 → `BUDGET_EXCEEDED`。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_preflight_generation.py -v` → FAIL。
- [ ] **Step 3: 实现**（在 `app/main.py` import 该模块确保注册）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_preflight_generation.py -v` PASS；`ruff`、`mypy` 通过。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: generation preflight checks for consent, budget and active tasks"`
