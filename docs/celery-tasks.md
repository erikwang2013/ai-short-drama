# Celery 任务拆分

## 队列与 worker

| 队列 | 进程 | 并发建议 | 任务 | 说明 |
|---|---|---|---|---|
| orchestration | worker-orch | 4 | batch_rerun、通知邮件、providers.poll_jobs(beat)、stale reaper(beat)、purge(beat)、monthly grant(beat) | 轻量编排 / 扇出 / 定时 |
| llm | worker-llm | 4 | script.structure_episode、storyboard.generate_scene | 文本模型 |
| image | worker-image | 4–8 | keyframe.generate | 同步调用（≤60s），超时 300s |
| video | worker-video | 1–4（按套餐限流） | video.submit、video.finalize | 两段式：submit 拿 provider_job_id；poll 由 beat 扫到期作业；finalize 下载/审核/写版本 |
| audio | worker-audio | 4 | tts.generate、subtitle.generate_episode、captions.transcribe | 秒级~分钟级；`captions.transcribe` 用 ffmpeg 抽取 16k 音频并调用 ASR 模型网关 |
| moderation | worker-moderation | 4 | upload.scan | 病毒扫描 / 内容审核（ClamAV + 供应商审核） |
| check | worker-check | 4 | continuity.check | 规则校验 |
| render | worker-render | 1（Compose `-c 1`） | render.episode、render.export | FFmpeg CPU 密集；`render.export` 执行视频导出流水线（租约回收 / 入队补偿 / 配额复核加固） |
| media | worker-media | 2 | media.derive | 缩略图 / poster / H.264-AAC 预览 / 参考图归一（低优先级，失败不阻塞状态机） |

Celery 全局配置：

- `acks_late=True`, `reject_on_worker_lost=True`, `task_track_started=True`, `worker_prefetch_multiplier=1`（长任务队列）
- Broker：RabbitMQ（可靠投递，避免 Redis 淘汰 / `visibility_timeout` 丢长任务）；Redis 只做缓存/限流/SSE pubsub/信号量/锁（开认证、不暴露公网）。若临时用 Redis broker 必须独立实例 + `noeviction` + AOF + `visibility_timeout` > 最长任务
- 序列化：`task_serializer='json'`, `result_serializer='json'`, `accept_content=['json']`（禁用 pickle，防 broker 污染导致 RCE）
- 输入快照：任务创建时把 prompt/负向词/参考图 `asset_version` ids/params/候选链/取定单价/`shot_rev` 写入 `generation_task.input_snapshot`；worker 只读快照，不读实时 shot/asset（排队期间换版/编辑不影响已排队任务）
- 大对象不进 PG：`generation_task.output` 只存摘要 + storage_key；provider 原始报文写 MinIO（`generation_attempt.provider_raw_key`），审核大报文写 `moderation_record.raw_key`
- 载荷卫生：`publish_event` / `notification.payload` / 审计 meta 只放实体 id 与状态，不放签名 URL / token / PII
- 单镜头单阶段单活跃任务：部分唯一索引 `generation_task_one_active_uq` 兜底，冲突返回 409 `TASK_ALREADY_ACTIVE`
- 队列级 timeout：llm 300s、image 300s、video 1800s、audio 300s、render 1800s
- 重试只针对 transient（`ProviderError.retryable`）：`retry_backoff=True, retry_backoff_max=120, max_retries=3`；**每次 provider 调用（重试/fallback 候选）落一行 `generation_attempt`**（attempt_no 递增，记 provider_model_id/provider_job_id/成本/耗时/错误/raw_key）；`generation_task.attempt` 记总调用次数，`cost_amount`/`cost_credits` 为 attempts 汇总
- 幂等：所有生成任务第一个参数是 `generation_task_id`；入口 `claim_task(task_id)` 用 CAS
  `UPDATE generation_task SET status='running', attempt=attempt+1, started_at=now() WHERE id=:id AND status='queued' RETURNING *`
  抢不到直接返回（重复投递安全）
- **租户上下文（RLS）**：每个任务入口 `with_tenant(tenant_id)` 开启事务并 `SET LOCAL app.tenant_id = :tenant_id`；`tenant_id` 从 `generation_task` 行读取，不信任 payload 里的任意值。worker 数据库角色为非 owner、无 `BYPASSRLS`
- 取消：`POST /tasks/{id}/cancel` 置 `status=canceled`；同步任务在阶段边界检查 `is_canceled`；两段式作业在下次 poll 发现 canceled → 尽力调 `adapter.cancel` + 释放 hold + 回退镜头
- 进度事件：`publish_event(project_id, {...})` → Redis pub/sub；不落库
- 通知：任务失败/成功、审片驳回、预算告警 → 写 `notification` 行 + 入队 `notifications.send_email`
- 并发配额（**DB 为真相源**）：创建任务事务内按租户 `count(generation_task where status in ('queued','running'))` + advisory lock 校验 `plan.limits.concurrency`；Redis 只做限流/缓存，不承载配额（重启/切换不丢占位）
- 护栏：入队前校验租户 queued+running 任务上限、每日消费上限、租户未冻结；超限拒绝并记审计；worker 入口复核租户冻结状态
- 计费预扣：API 入队前在同一事务内锁 `billing_account`、校验 available（余额 − 已 held − 预算已占）并写 `credit_hold`；任务成功结算（扣款 + `credit_ledger(consume)` + hold→settled），失败/取消/审核拦截/缓存命中释放（hold→released）；遗留 hold 由 reaper 释放
- 沙箱：render worker 独立容器、无网络、固定版本 FFmpeg、`-protocol_whitelist file,pipe`、CPU/内存/时间上限；图片解析库限制像素上限（防解压炸弹 / 媒体库漏洞）

## 模型路由与 fallback（worker 侧）

- 路由在**任务创建时**由服务端解析（`tenant? × kind × purpose` → 按 priority 的 `model_route` 候选链，租户路由覆盖全局），合并参数（`provider_model.defaults` ← `route.params` ← 请求参数，`params_schema` 白名单）并校验 `capabilities`；候选链、合并参数、取定单价写入 `generation_task.input_snapshot`（`provider`/`model` 列记首选）
- worker 只按任务快照构造 adapter（`ADAPTERS[provider.adapter]` + provider config + 凭据），不重新解析路由（配置变更不影响已排队/运行中任务）
- **fallback**：`transient`（超时/429/5xx）或熔断打开 → 按候选链尝试下一候选（最多 2 次，每次调用新建 `generation_attempt`）；`content` / `moderation_blocked` / `invalid` **不 fallback**（防绕过审核）；最终失败释放 hold，任务 `provider`/`model` 记最后候选，`cost_amount` 按 attempts 汇总
- 凭据：租户 active `provider_credential` 优先，否则平台 `provider.credential_ref`；解密只在内存，不落日志
- 熔断：Redis 按 `(provider, provider_model)` 计数，打开后在冷却期内跳过该候选；后台可重置；指标从 `generation_task` 按 provider/model 聚合
- `poll_jobs` / `finalize` 按 `generation_attempt.provider_model_id`（来自任务快照候选）构造 adapter，不读当前配置

## 镜头状态机

```
draft → storyboard_ready → assets_bound
  → keyframe_generating → keyframe_ready
  → video_generating → video_ready
  → continuity_checking → review_pending
  → approved → rendered
```

> 每个生成阶段的「成功」= 生成成功 **且** 输出内容审核通过。审核不通过 → 任务 `failed`、`error_code=moderation_blocked`、`moderation_record.status=blocked/manual_review`，镜头回退到该阶段前状态并留痕，不自动重跑。

| 转换 | 触发 | 失败 / 回退 |
|---|---|---|
| draft → storyboard_ready | 分镜生成 / 人工建镜头 | — |
| storyboard_ready → assets_bound | bind-assets 校验通过（含授权记录校验） | 校验失败 422，保持原状态 |
| assets_bound → keyframe_generating | 创建 keyframe 任务 | 入队前估费/预算/余额校验失败 409 |
| keyframe_generating → keyframe_ready | 生成成功 + 输出审核通过（写 shot_version，更新 current） | 生成失败：回 `assets_bound`，`failed_stage=keyframe`；审核拦截：`error_code=moderation_blocked`，回 `assets_bound`，进人工复核队列 |
| keyframe_ready → video_generating | 创建 video 任务 | — |
| video_generating → video_ready | 生成成功 + 输出审核通过（写 shot_version） | 失败同上：回 `keyframe_ready`，`failed_stage=video` |
| video_ready → continuity_checking | 触发 continuity-check | — |
| continuity_checking → review_pending | 无硬违规（软告警附在结果里） | 硬违规：按建议回退 `keyframe_ready` / `video_ready`，`failed_stage=continuity_check`，并建 review 提示人工 |
| review_pending → approved | review approve | reject / changes_requested：按 `back_to` 回退 `storyboard_ready` / `keyframe_ready` / `video_ready`；通知作者 |
| approved → rendered | render.episode 成功（含成片审核 + AI 标识） | render 失败不影响 approved，只在 render_job 记错，可重试 |

实现要点：

- 所有流转走 `transition_shot(shot_id, expect: set[str], to: str, **fields) -> bool`：
  `UPDATE shot SET status=:to, ... WHERE id=:id AND status = ANY(:expect)`，影响 0 行 = 并发冲突，重读或放弃（禁止先读后写）。
- 人工编辑结构化字段：若状态在 `approved` 及之后，自动回退到 `storyboard_ready`；下游产物保留在 shot_version 历史里，不删除。
- TTS / 字幕不占镜头状态：产物写 generation_task + shot_version.outputs；render 时取每个镜头最新成功且审核通过的 audio。
- 状态机定义与允许的回退映射集中在 `state_machine.py`，router 和 task 共用。
- 软删作用域：按 ID 读取/引用把 `deleted_at` 记录一律视为不存在（404）；任务入口校验目标 `deleted_at is null`，否则取消并记日志。仅 `/trash` 与 `restore`（需权限）例外。
- **陈旧结果**：任务快照记 `shot_rev`；写 `shot_version` 前比较当前 `shot.rev` 与快照是否一致、以及 `shot.locked`。不一致/已锁定 → 该版本 `stale=true`，**不更新 `current_version_id`、不推进状态**，仍按成功结算（已产生成本）并通知用户；一致才正常推进。

## 任务清单

### 1. `script.structure_episode(episode_id, task_id)` — llm

- 输入：`episode.script_raw`；先做输入审核（敏感词 + 供应商文本审核，`moderation_record(target=script, direction=input)`），拦截则任务 failed `moderation_blocked`。
- 分块：按段落/场次切 ≤ N 字符块，逐块抽取场景（location/time/action/dialogue/characters），再合并对齐；LLM 输出严格 JSON Schema，非法则本地修复/重试 1 次。
- 输出：`episode.structured_script`（过输出审核），`script_status=structured`；失败回 `imported`。
- 幂等：`script_status==confirmed` 或 input_hash 未变则跳过。
- 记录：写 `generation_task(kind=script_structure)`（provider/model/prompt/cost）。

### 2. `storyboard.generate_scene(scene_id, task_id)` — llm

- 输入：该场景的结构化内容 + 已确认角色列表（id/name/外观摘要）+ 风格资产 prompt；输入审核。
- 输出：多个 shot 行（景别/机位/运镜/动作/对白/情绪/时长/character_ids 建议），`status=storyboard_ready`；文本输出审核；写 `generation_task(kind=storyboard)`。
- 规范：只生成一个场景，不整集；`replace=false` 且已有镜头 → no-op；`replace=true` 先保留旧镜头版本再替换。
- 幂等：同 scene + 内容 hash 不重复生成。

### 3. `upload.scan(upload_id)` — moderation

- 校验对象存在 → 校验 magic bytes / 类型白名单 / 大小与像素上限（防解压炸弹）、拒绝 SVG/HTML。
- ClamAV 病毒扫描 → 图片重编码并去 EXIF。
- 内容审核（图片/文档）→ 写 `moderation_record(target=asset_image, direction=input)`。
- 全通过：`upload.status=ready`；否则 `rejected` + `reject_reason`；通知上传者。
- 超时（>10min 仍 scanning）由 reaper 置 `rejected`。

### 4. `keyframe.generate(shot_id, task_id)` — image

1. `claim_task` + `with_tenant`
2. 前置校验：镜头状态 `assets_bound`、`deleted_at is null`、`locked=false`、绑定的角色/服装授权均 `valid`、租户未冻结
3. 从 `input_snapshot` 组装请求（创建任务时冻结的 prompt、负向词、style、参考图 `asset_version` ids：character 的 ref_images、scene 的 layout、costume）；不读实时资产
4. 输入审核（prompt 文本）
5. 计算 `input_hash = sha256(kind + 模型 + prompt + negative + params + 参考图版本 ids)`；同租户已有 succeeded、审核 passed 且 `policy_version` 一致的 task → `cache_hit_task_id` 复用 output，不调 provider、`cost_credits=0`
6. 按任务快照候选写 `generation_attempt`（attempt_no、provider_model_id、request_meta）并构造 adapter → `generate_image`；transient 失败/熔断按候选链 fallback（每次新建 attempt）
7. 上传 MinIO → **输出审核**（供应商审核 + 规则）；不通过 → `moderation_record(blocked/manual_review)` + 任务 failed `moderation_blocked` + 回退 `assets_bound`
8. 审核通过：写 shot_version（snapshot + outputs.keyframe；若 `shot.rev` 已变或 locked → `stale=true` 不推进状态）；正常则 `keyframe_generating → keyframe_ready`；写成本（attempt 汇总）+ 结算 hold + ledger consume；入队 `media.derive`（thumb）；publish 事件

- 失败：transient 重试（attempt 递增，≤ max_attempts）；耗尽回 `assets_bound`，`failed_stage=keyframe`；content 不重试，`error_code=content`。
- 幂等：重复投递 claim 失败即返回；扣费幂等由 `credit_ledger_task_consume_uq` 唯一索引兜底（`ON CONFLICT DO NOTHING`）。

### 5. 视频两段式：`video.submit` / `providers.poll_jobs` / `video.finalize` — video / orchestration

**`video.submit(shot_id, task_id)` — video**

- `claim_task` + `with_tenant`；前置校验同 keyframe（状态 `keyframe_ready`、`locked=false`、授权、租户未冻结）
- 从 `input_snapshot` 组装请求（keyframe storage_key + 运镜/动作/情绪 prompt + duration_sec）；输入审核
- 缓存命中（同 input_hash、审核 passed、`policy_version` 一致）→ 直接复用 output 走 finalize 逻辑，不调 provider
- 按任务快照首选候选构造 adapter；写 `generation_attempt`（attempt_no = current_attempt_no + 1、provider_model_id、request_meta）；`adapter.submit_video` → 立刻拿 `provider_job_id`，写 attempt 的 `status=running`、`next_poll_at=now()+8s`、`deadline_at=now()+25min`；任务 `status=running`；**不 sleep 等结果**
- submit 失败：transient → 重试/按候选链 fallback（新 attempt）；invalid/content 不重试，回退 `keyframe_ready`

**`providers.poll_jobs()` — orchestration（beat 每 10s；Redis 锁单实例）**

- 查 `generation_attempt`：`status='running' and provider_job_id is not null and next_poll_at <= now()`，`FOR UPDATE SKIP LOCKED` 分批取（时间预算 ≤5s）；asyncio + httpx 并发池轮询（不串行）
- 按 attempt 的 provider_model_id 构造 adapter，`adapter.poll(job_id)`（超时 10s）：
  - pending → attempt `next_poll_at = now() + 8~15s`
  - succeeded → 入队 `video.finalize(task_id, attempt_id)`
  - failed → 失败分类：transient 且还有候选 → 按候选链 fallback（新 attempt）；否则 attempt failed，回退 `keyframe_ready`，释放 hold；content / moderation_blocked 不 fallback
  - `deadline_at < now()` → attempt failed(transient)，同上处理

**`video.finalize(shot_id, task_id, attempt_id)` — video**

- 按 attempt 的 provider_model_id 构造 adapter，`adapter.fetch(job_id)` → 下载 → 上传 MinIO → 输出审核
- 成功后写 shot_version（outputs.video；若 `shot.rev` 已变或 locked → `stale=true` 不更新 current / 不推进，通知）；正常则 `video_generating → video_ready`
- 结算：汇总 task 所有 attempt 成本 → settle hold + ledger consume（`credit_ledger_task_consume_uq` 防重）；入队 `media.derive`（poster + H.264/AAC 预览）；publish 事件
- 审核不通过：attempt/task failed `moderation_blocked`，回退 `keyframe_ready`，进人工复核队列，释放 hold
- 幂等：attempt 状态 CAS + `credit_ledger_task_consume_uq`，重复投递不重复结算

- 失败：回 `keyframe_ready`，`failed_stage=video`。

### 6. `tts.generate(shot_id, task_id)` — audio

- 输入：按 `shot_dialogue` 逐行（character_id / voice_id / text / emotion），无对白行时回落 `shot.dialogue`；角色音色来自 voice_id 或 character asset attributes.voice；真人克隆音色必须存在 valid `asset_consent(voice)`；逐行文本输入审核。
- 成功（输出审核通过）按行写 shot_version.outputs.audio（含时长，供 render 与时长对齐用；不推进镜头状态）；失败仅记录，不影响主状态机，可手动重跑。

### 7. `subtitle.generate_episode(episode_id, task_id)` — audio

- 输入：episode 所有镜头的 `shot_dialogue` 行 + 时长（video 实际时长优先）+ 已有音频；MVP 按镜头时长切分生成 SRT（镜头内按字数比例分配）；Phase 2 接 ASR 对齐。
- 输出：SRT 存 MinIO，写 `generation_task.output`；render 读取。

### 8. `continuity.check(shot_id, task_id)` — check

规则（MVP 全走结构化数据，不依赖视觉模型）：

- R1 资产连续：同场景相邻镜头 character_ids / costume_ids 突变检查（服装不得无故变化）
- R2 轴线：`continuity_anchor.axis/direction` 与上一镜头比较，禁止跳轴（180° 规则）
- R3 站位：同场景内角色 positions 连续；场景切换须经空镜/转场
- R4 时长：duration_sec 与对白字数匹配（每秒 ≤ 4 字）
- R5 参考图存在性：绑定资产均有 current_version 且含必需参考图（character 需 face/turnaround，scene 需 layout）

输出：`generation_task.output = {passed, issues:[{rule, severity, message, suggestion}]}`；硬违规（R1/R2/R5）→ 回退 + 需人工；其余进 review 提示。视觉校验（人脸相似度/服装色分布/首尾帧衔接）Phase 2 作为同任务扩展规则。

### 9. `render.episode(render_job_id)` — render

- 前置门禁：`render_job.shot_versions` 中的镜头均为 `status IN (approved, rendered)` 且 `deleted_at is null`；每个 version 的 video/audio 审核均 passed；否则 render_job failed `MISSING_SHOTS` / `MODERATION_REQUIRED`（API 层提前 409）。
- 输入快照：render_job 创建时服务端记录 `shot_versions[]`（按镜头顺序的当前 approved 版本）；渲染只读快照，之后编辑镜头不影响进行中的渲染。
- 输入：按快照取 `shot_version.outputs.video/audio`；字幕 SRT；bgm（可选）；`params.preset`（默认 9:16 1080×1920）。
- FFmpeg：统一分辨率/帧率 → concat → 混音（配音 + 可选 bgm，响度归一）→ 字幕烧录或软字幕 → **AI 标识**（显式水印/角标 + mp4 元数据：工具、render_job_id、内容编号）→ mp4 上传 MinIO。
- 成片输出审核通过 → render_job succeeded + output_url，镜头 `approved → rendered`；审核 blocked → render_job failed `moderation_blocked` + 人工复核队列。
- 失败：render_job failed + error；镜头状态不变。
- 幂等：同一 render_job 重跑覆盖输出（输出 key 带 render_job_id）；Redis 锁防重复执行。

### 9b. `media.derive(entity_type, entity_id, source_key, kinds)` — media

- 生成派生媒体：缩略图（分镜表/资产库）、视频 poster、浏览器可播预览（H.264/AAC mp4）、参考图按模型能力归一缩放
- 写入 `asset_version.derivatives` 或 `shot_version.outputs.{thumb,poster,preview}`；不参与 `input_hash` 缓存键
- **隐式 AI 元数据**：关键帧/视频/音频等单文件产物写 XMP / EXIF / mp4 metadata（工具、task/attempt id、内容编号）；显式水印按配置，成片仍强制显式 + 隐式标识
- 低优先级队列；失败只记录/重试，不阻塞镜头状态机；对象受生命周期清理覆盖

### 9c. `render.export(render_job_id)` — render

- API 创建 `erik_render_job` 时冻结源上传（`purpose="video"`）、settings（平台/分辨率/比例/宽高/fps/帧区间/fit/码率/AI 标识/burn_overlays）与当前文字叠加快照，入队 `render.export`（queue `render`，`worker-render -c 1`）；入队失败补偿将 queued 作业标记 failed（`enqueue_failed`）并返回 503 `RENDER_ENQUEUE_FAILED`。
- Worker 以租约认领任务（`RENDER_JOB_LEASE_S`，默认 1900s）：CAS 更新 `started_at`，超时可被回收重跑；完成后复核输出存储配额（`quota_exceeded`）与源视频最大时长（`RENDER_MAX_SOURCE_DURATION_S`，`duration_too_long`）。
- FFmpeg：`trim` 帧区间 → `fps` → `scale/crop|pad`（cover/contain）→ `drawtext`（文字叠加 + 显式 AI 标识）→ `libx264+aac`（可选码率）→ 写入 mp4 `comment` 元数据（工具、render_job_id、平台/分辨率等）→ 上传 `.../render/{job_id}/final.mp4`。
- 成功 `render_job.succeeded` + `output_url`/`render_meta`；失败记录错误并可重试，状态不变更；下载走 302 预签名 URL（600s）。

### 9d. `captions.transcribe(task_id)` — audio

- `POST /episodes/{id}/captions/transcribe`（202）校验视频上传 `status=ready` 后创建 `generation_task(kind=asr)`，入队 `captions.transcribe`（queue `audio`，`worker-audio`）；入队失败补偿标记任务失败并返回 503 `CAPTION_ENQUEUE_FAILED`。
- Worker `claim_task` + `with_tenant`，用 ffmpeg 抽取 16k 单声道音频 → 模型网关 `kind="asr"`、`purpose="captions"`（`asr_mock` 默认 seed / `asr_openai` OpenAI 兼容 `/audio/transcriptions`）→ 写 `generation_task`/`generation_attempt`，按模型单价直接扣费（`consume_direct`）。
- 输出：按片段写 `erik_video_text_overlay(source="asr")`（`start_ms/end_ms`、`text`、`confidence`、`language`、`segment_index`，归一化 `x/y` + `anchor` 默认底部居中）；`replace_existing=true` 仅替换 AI 字幕、保留手动文字；生成后可继续 CRUD/PATCH 编辑与拖动。

### 10. 批量与定时任务 — orchestration

- `batch.rerun_shots(shot_ids, stage, user_id)`：逐镜头前置校验（状态、授权、审核记录）+ 估费/预算校验，重置状态，fan-out 对应生成任务；部分成功返回逐项结果；受租户并发配额限制。
- `notifications.send_email(notification_id)`：按用户通知偏好发送，失败重试 3 次。
- 定时 `reap_stale_tasks`（每 2 分钟）：`running` 且 started_at 超过队列 timeout × 2 的任务 → failed(transient)，回退镜头状态并释放遗留 `credit_hold`；`generation_attempt.deadline_at < now()` 的异步作业 → attempt failed(transient)（有候选则 fallback，否则回退镜头并释放 hold）；`scanning` 超过 10 分钟的 upload → rejected；防止 worker 崩溃留下 generating 状态与卡死的预扣。
- 定时 `grant_monthly_credits`（每天）：active subscription 到期/滚动周期 → 按 `plan.monthly_credits` 写 ledger(grant) + billing_account；同时滚动 quota_usage 周期。
- 定时 `maintenance.purge_soft_deleted`（每天）：`deleted_at` 超过保留期（默认 30 天）的 project/episode/scene/shot/asset 物理删除（含 MinIO 对象）；写审计。

## 幂等 / 重试 / 失败分类

| 错误类型 | 例子 | 处理 |
|---|---|---|
| transient | 连接超时、429、5xx、provider 任务超时 | 重试，≤ max_attempts，指数退避；耗尽后回退阶段 + last_error |
| content | 供应商内容审核拦截 | 不重试；status failed, error_code=content；镜头回退并标 failed_stage，提示人工修改 |
| moderation_blocked | 平台/规则内容审核拦截 | 不重试；写 `moderation_record`，进人工复核队列 |
| invalid | 参数错误、参考图缺失、JSON Schema 不合法、缺授权 | 不重试；任务 failed；修正后人工重跑 |

- 扣费时机：入队已写 `credit_hold`；succeeded 时同事务结算 —— `SELECT ... FOR UPDATE` 锁 `billing_account` → 扣款 → 写 `credit_ledger(consume)`（`(task_id) where kind='consume'` 唯一索引防重复）→ hold→settled；失败/审核拦截/缓存命中 hold→released 不扣。**实际 credits > hold 时以实际为准**：差额从 available 扣，允许本任务把余额扣为负值（仅限差额部分），随后阻断该租户新任务并发告警。
- 成本对账：无论任务 succeeded / failed / canceled，只要调用了 provider 就写 `cost_amount`（实际成本），用于成本-收入毛利对账；与对用户扣费分开。
- 预算：API 创建任务前按估费 + 已耗 + 已 held 校验并阻断；成功结算时再次确认；超预算告警（80%/100%）写 notification。
- 预算校验时机：若本单完成已超预算，允许本单记账、后续任务阻断（避免「花了钱不记账」）。
- 幂等键：`generation_task` 上 `(tenant_id, idempotency_key)` 唯一；缓存键 `input_hash`。

## Celery Beat

| 任务 | 频率 | 说明 |
|---|---|---|
| providers.poll_jobs | 10 s | 扫描到期的异步 provider 作业（`generation_attempt.next_poll_at`），Redis 锁单实例 |
| workers.reap_stale_tasks | 2 min | 超时 running 任务 / scanning 上传回收，释放遗留 hold |
| billing.grant_monthly_credits | 1 day | 周期发放 credits / 滚动订阅与配额 |
| maintenance.purge_soft_deleted | 1 day | 回收站过保留期物理删除 |
| storage.lifecycle_cleanup | 1 day | 保留最近 N 版 shot_version、失败/取消产物 TTL 7 天、孤儿对象清理、旧版本归档；`prompt` / `input_snapshot` / `provider_raw_key` / `raw_key` / 派生预览按保留期清理；审计按合规期限归档；同步 `quota_usage.storage_bytes`（生成产物计入） |

## 测试门禁（CI）

- PR 必跑：角色 × 端点权限矩阵、跨租户 404、RLS 连接池上下文泄漏（复用连接 + 异常回滚后不残留 `app.tenant_id`）、限流、幂等（同 key 同/异 payload）、预扣并发（20 并发不超扣）、hold 差额结算、状态机 CAS、attempt 汇总、stale 结果规则、软删 404、载荷不含 URL/token、JWT 篡改、改邮箱双验证。
- 夜间全量：上传攻击用例（伪装图片/超大/zip bomb/SVG）、XFF 伪造、DNS rebinding / SSRF、Celery JSON-only、FFmpeg 沙箱资源上限、依赖/镜像扫描。
- 架构护栏：`import-linter` 模块边界；扫描 `pg_class`/`pg_policy` 确认每张 `tenant_id` 表有 RLS；Alembic 单头并在含 RLS 的测试库升级；OpenAPI diff 与 TS client 一致；compose `config` 无明文密钥、镜像非 root。
- 每周：备份恢复演练（PG + MinIO 恢复到新环境）。
