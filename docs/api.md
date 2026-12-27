# API 清单（/api/v1）

## 版本策略

- **所有业务接口挂在 `/api/v1` 前缀下**（主版本在 URL 路径中）；破坏性变更必须新开 `/api/v2`，`v1` 至少保留一个发布周期并在响应头返回 `Deprecation` / `Sunset`。
- `v1` 内只做向后兼容的增量（新增可选字段/端点），不删除字段、不改字段类型；所有响应头带 `X-API-Version: v1`。
- 内部运维端点 `/healthz`、`/readyz`、`/metrics` 不带版本前缀，不对公网暴露。
- OpenAPI 文档按版本导出（`docs/openapi.json`，v1.3.3 共 90 条路径），前端 TS client 由 OpenAPI 生成并锁定版本。
- 媒体网关 `/media/{key}` 与上传代理为资源路径，不属于版本化 API。

约定：

- 认证：`Authorization: Bearer <access_token>`（15 min）；refresh token 只存哈希、轮换 + 重用检测；租户上下文来自 token 内的当前租户，`X-Tenant-Id` 必须校验成员关系。
- 授权：所有 `{id}` 端点做对象级授权（项目成员/角色）；跨租户资源一律返回 404。
- 分页：`?limit=&cursor=`（limit 上限 100）；响应 `{items, next_cursor}`。
- 错误：`{code, message, request_id, details?}` + 合适 HTTP 状态；生产环境不返回堆栈。
- 限流：全局按 IP，登录/生成接口按用户/租户更严；超限 `429 RATE_LIMITED` + `Retry-After`；请求体有大小上限。
- 所有写操作落 `audit_log`（括号内为 action 建议值）；审计只追加、无删除 API。
- 生成类 POST 支持 `Idempotency-Key` 头（按租户隔离）；同 key 同 payload 返回同一个 task，同 key 不同 payload 返回 409 `IDEMPOTENCY_CONFLICT`（保存请求体 hash）。
- 异步接口返回 `202 {task_id}`；进度走 SSE。
- 删除均为软删（`deleted_at`），进回收站；列表默认过滤。
- 不可由客户端写：`status`、`current_version_id`、`tenant_id`、`created_by`、`id`（Pydantic 白名单）。
- 敏感操作（改密/改邮箱/删租户/转移 owner）需在请求体附带当前密码或二次验证码。
- token 生命周期：重置/验证/邀请 token 只存哈希、单次、短 TTL；ticket / invite / share token ≥256-bit 随机、只存哈希、按 IP 限流；改密/禁用/重置后 `auth_version` 自增，旧 access token 立即 401；成员移除/降权/租户冻结同样自增目标用户 `auth_version`，refresh 时重新校验成员关系与角色；找回密码统一响应，不泄露邮箱是否存在；登录失败渐进延迟 + 验证码（避免恶意锁号）。
- 配额与护栏：presign 校验存储配额，创建任务校验租户 queued+running 上限与每日消费上限，导入剧本/生成分镜校验字符数与镜头数上限；超限 409 `QUOTA_EXCEEDED` / `SPEND_CAP_REACHED`；租户冻结 403 `TENANT_FROZEN`。
- 平台管理员与租户管理员分离：`/admin/*` 仅平台角色；平台人员查看租户数据需 break-glass 临时授权并写独立审计。
- 媒体访问：所有媒体 URL 统一为 `GET /media/{key}?t=...`（媒体网关 nginx `secure_link` 无状态 HMAC token，绑定 key + 过期 + 方法，TTL ≤10min，支持 Range；MinIO 只在内网，不对浏览器暴露）；上传也经网关同域代理；派生媒体（`thumb` / `poster` / `preview`）同样走 `/media`。
- 软删作用域：按 ID 读取/引用软删资源一律视为不存在（404）；仅 `/trash` 列表与 `restore` 可见（restore 需权限，校验父级未删/配额/重名）。
- 载荷卫生：SSE 事件、`notification.payload`、`audit_log.meta` 只放实体 id 与状态，不放签名 URL / token / PII。
- 真实 IP：限流与审计只信任可信代理（nginx）转发的 `X-Forwarded-For`；app 端口不对公网。
- 单镜头单阶段同时只允许一个活跃任务（DB 唯一约束兜底）；重复发起返回 409 `TASK_ALREADY_ACTIVE`。
- 大对象不进 PG：任务 `output` 只存摘要 + storage_key；provider 原始报文/审核大报文存对象存储。

## 1. Auth / Me

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 注册；建 personal 租户 + owner 成员 + billing_account；发验证邮件（`auth.register`） |
| POST | `/auth/login` | 返回 access + refresh；失败限流/锁定；写 `auth.login` / `auth.failed` |
| POST | `/auth/refresh` | refresh 轮换；检测到重用 → 吊销整族会话并 401 |
| POST | `/auth/logout` | 吊销当前会话 |
| POST | `/auth/verify-email` | `{token}` 邮箱验证 |
| POST | `/auth/verify-email/resend` | 重发验证邮件（限流） |
| POST | `/auth/forgot-password` | 发一次性重置 token（短 TTL，限流，不回显是否注册） |
| POST | `/auth/reset-password` | `{token, new_password}`；成功后吊销全部会话 |
| GET | `/auth/sessions` | 当前用户设备/会话列表 |
| DELETE | `/auth/sessions/{id}` | 踢下线单个设备 |
| DELETE | `/auth/sessions` | 登出全部设备 |
| GET | `/me` | 当前用户 + 所属租户列表 + 角色 |
| PATCH | `/me` | 改昵称/头像 |
| PATCH | `/me/password` | `{current_password, new_password}`；成功后通知用户并吊销其他会话 |
| POST | `/me/email-change` | 校验当前密码 → 生成 `change_email` token（发新邮箱）+ 通知旧邮箱；新邮箱暂存 `pending_email` |
| POST | `/me/email-change/confirm` | `{token}` 完成新邮箱验证 → 更新 `email`、清空 `pending_email`、自增 `auth_version` |
| POST | `/me/data-export` | P1：重新认证后创建导出任务（后台生成） |
| GET | `/me/data-export/{id}/download` | P1：一次性短 TTL 签名下载，记审计，过期清理 |

> 2FA（管理员必开）与手机号/微信登录在 P1 加；接口预留 `/auth/2fa/*`。验证/重置/邀请 token 只存哈希、单次使用；改密/禁用/重置后 `auth_version` 自增使旧 access token 立即失效。JWT 校验 `alg` 白名单（禁 `none`）、`iss`、`aud`、`exp`、`kid`；改密 / 改邮箱 / 新设备登录发通知邮件。

## 2. Tenant / 成员 / 套餐 / 通知设置

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/tenants` | 新建 team / enterprise 租户（当前用户为 owner） |
| GET | `/tenants/current` | 当前租户（含 plan、features、limits、settings） |
| PATCH | `/tenants/current` | 改名称 / settings（admin；二次验证） |
| GET | `/tenants/current/members` | 成员列表 |
| POST | `/tenants/current/members` | 邀请 `{email, role}` → 生成 `tenant_invite`（只存哈希、有过期时间、发邮件） |
| POST | `/invites/{token}/accept` | 接受邀请：校验邮箱/过期/未使用 → 加入租户 |
| PATCH | `/tenants/current/members/{user_id}` | 改角色（禁止自我提权；不可移除最后一个 owner） |
| DELETE | `/tenants/current/members/{user_id}` | 移除成员 |
| GET | `/plans` | 套餐列表（公开） |
| GET | `/billing/summary` | `balance / held / available`（available = balance − held；允许因 hold 差额结算短暂为负，此时新任务阻断）、本期 grant/consume、配额使用 |
| GET | `/billing/ledger` | credit 流水（分页） |
| PATCH | `/me/notification-settings` | 通知渠道偏好（站内/邮件；失败/待审/驳回/预算告警） |
| GET | `/models/catalog?kind=` | 当前租户可用模型目录（provider/model/能力/预估单价） |
| GET/POST | `/tenants/current/provider-credentials` | BYOK 凭据列表 / 新增 `{provider_id, name, secret, extra?}`（secret 只写不读，返回掩码）；需 feature `byok` |
| DELETE | `/tenants/current/provider-credentials/{id}` | 吊销凭据 |
| GET/PUT | `/tenants/current/model-routes` | 租户自定义路由链（kind×purpose×priority → provider_model_id + params）；需 feature `custom_model_route` |

## 3. Project / 成员 / 预算 / 成本

- `GET/POST /projects`；`GET/PATCH/DELETE /projects/{id}`（DELETE = 软删）
- `GET/POST /projects/{id}/members`；`PATCH/DELETE /projects/{id}/members/{user_id}`
- 预算字段：`PATCH /projects/{id}`、`/episodes/{id}`、`/shots/{id}` 里的 `budget_credits`
- 成本看板：`GET /projects/{id}/costs?group_by=episode|shot|day&from=&to=`
  → 聚合 `credit_ledger` + `generation_task`（含待花预估）
- 估费：`GET /pricing/estimate?shot_id=&kind=keyframe|video|tts|render`
  → `{estimated_credits, budget_remaining, available_credits, allowed, reason?}`（不扣费；单价取 `model_price` 当前生效版本；`budget_remaining` 已扣除 held）
- 回收站：`GET /trash?project_id=`（混合列出已软删的资源）；`POST /{resource}/{id}/restore`
  （`projects` / `episodes` / `scenes` / `shots` / `assets`）

## 4. Episode / 剧本结构化

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST | `/projects/{id}/episodes` | 列表 / 新建 |
| GET/PATCH/DELETE | `/episodes/{id}` | 详情 / 改标题、预算 / 软删 |
| POST | `/episodes/{id}/script` | 导入原始剧本 `{text}` → 文本审核（input）→ `script_status=imported` |
| POST | `/episodes/{id}/script/structure` | 异步 LLM 结构化（按场景分块）→ 202 `task_id`；状态 `structuring` |
| GET | `/episodes/{id}/script` | 原始 + `structured_script` 草稿 + status |
| PATCH | `/episodes/{id}/script/structured` | 人工修改结构化草稿（确认前） |
| POST | `/episodes/{id}/script/confirm` | 确认 → 生成 `scene` 行；`script_status=confirmed`；返回 scenes |
| POST | `/episodes/{id}/preflight` | `{action: generate\|render}` → `{blockers:[{code, shot_id, message}], warnings, estimated_credits, available_credits}`；纯读无副作用（缺资产/授权/审核/预算提前暴露） |

## 5. Scene / 分镜（Storyboard）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/episodes/{id}/scenes` | 场景列表（含镜头数/状态汇总） |
| PATCH/DELETE | `/scenes/{id}` | 改场景信息 / 软删 |
| POST | `/scenes/{id}/storyboard/generate` | 异步按场景生成分镜（LLM）→ 202；已有镜头需 `{replace:true}` |
| POST | `/episodes/{id}/storyboard/generate` | 整集 fan-out（每场景一个任务） |
| GET | `/scenes/{id}/shots` | 镜头列表（按 order_no） |
| POST | `/scenes/{id}/shots` | 手工新增镜头 |
| GET/PATCH/DELETE | `/shots/{id}` | 镜头详情 / 改结构化字段 / 软删；PATCH 必须带 `If-Match: <rev>`，冲突 409 `STALE_WRITE`，成功返回新 rev |
| GET/PUT | `/shots/{id}/dialogues` | 对白行（`[{order_no, character_id, voice_id?, text, emotion?}]`）；`shot.dialogue` 为展示拼接；TTS/字幕按行消费 |
| POST | `/shots/{id}/lock` / `/shots/{id}/unlock` | 锁定/解锁：锁定后拒绝 PATCH、重跑与批量替换（需先解锁） |
| POST | `/shots/{id}/duplicate` | 复制镜头 |
| POST | `/scenes/{id}/shots/reorder` | `{shot_ids:[...]}` 重排并维护 prev/next |
| POST | `/shots/{id}/bind-assets` | 绑定资产（校验租户/类型/授权记录）→ `assets_bound` |
| POST | `/episodes/{id}/shots/batch-update` | 批量改字段（景别/运镜等） |
| GET/POST | `/shots/{id}/comments` | 批注列表 / 新增 `{body, timecode_ms?}` |
| PATCH/DELETE | `/comments/{id}` | 改批注（作者）/ 软删；`{resolved: true}` 标记已解决 |

说明：

- `PATCH /shots/{id}` 改任何结构化字段会重置下游状态（如 `approved` → `storyboard_ready`），并产生新 `shot_version` 快照。
- 镜头状态只能由服务端状态机流转，客户端不能直接 PATCH `status`。

## 6. 资产库 / 上传 / 授权

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/assets?type=&project_id=&tag=&q=` | 资产列表（租户共享 + 项目内） |
| POST | `/assets` | 新建 `{asset_type, name, description, attributes, tags?}` |
| GET/PATCH/DELETE | `/assets/{id}` | 详情（含引用数）/ 改（含 tags）/ 软删（被引用时 409 `ASSET_IN_USE`） |
| GET | `/assets/{id}/references` | 引用该资产的镜头列表/计数 |
| GET | `/assets/{id}/versions` | 版本列表 |
| POST | `/assets/{id}/versions` | 新建版本 `{description, attributes, ref_images:[{storage_key, role}]}`（storage_key 必须 `upload.status=ready`）；返回含异步 `derivatives`（thumb/normalized） |
| POST | `/assets/{id}/versions/{vid}/activate` | 设为 current_version；返回 `{affected_shots:[...]}`（受影响镜头提示） |
| GET/POST | `/assets/{id}/consents` | 授权记录列表 / 新增 `{consent_type, subject_name, document_storage_key?, expires_at?, note?}` |
| PATCH | `/assets/{id}/consents/{cid}` | 更新状态（valid/expired/revoked） |
| POST | `/uploads/presign` | POST policy：`{filename, content_type, size, purpose}` → `{upload_id, upload_url, fields, storage_key, expires_at}`；`purpose` 取 `asset_ref|license_doc|cover|other|video`（`video` 用于 `video/mp4`、`video/quicktime`、`video/webm` 源视频）；限制类型白名单、最大 size，key 服务端生成；`upload_url` 走媒体网关对外域名（MinIO 仅内网） |
| POST | `/uploads/{id}/complete` | 客户端上传后确认 → 校验对象存在 → 入 `scanning`，异步 `upload.scan` |
| GET | `/uploads/{id}` | 状态 `pending|scanning|ready|rejected` + reason |

说明：角色/声音克隆类资产在绑定或生成前必须存在 `valid` 的对应 `asset_consent`，否则 422 `CONSENT_REQUIRED`；上传文件只有 `ready` 才能被引用；presign 时校验存储配额与单文件上限（超限 409 `QUOTA_EXCEEDED`）；生成产物（关键帧/视频/音频/版本文件）同样计入 `storage_bytes` 配额，按保留策略清理过期版本。

## 7. 生成（关键帧 / 视频 / 配音 / 连续性）与审核队列

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/shots/{id}/keyframe/generate` | 创建 keyframe 任务；要求状态 ≥ `assets_bound`（否则 409）；预算/余额校验 → `keyframe_generating` |
| POST | `/shots/{id}/video/generate` | 要求 `keyframe_ready` → `video_generating` |
| POST | `/shots/{id}/tts/generate` | 对白配音 `{voice?, text?}`；不占镜头状态机；需有效 voice 授权 |
| POST | `/shots/{id}/continuity-check` | 规则校验；结果写 `generation_task.output`；硬违规回退阶段 |
| POST | `/shots/{id}/rerun` | `{stage: keyframe|video|tts|continuity}` 单镜头重跑 |
| POST | `/shots/batch-rerun` | `{shot_ids[], stage}` → `{tasks[]}`（受并发配额限制） |
| POST | `/episodes/{id}/generate` | `{stages: [...]}` 整集按顺序推进可推进镜头（fan-out） |
| GET | `/tasks?project_id=&shot_id=&kind=&status=` | 任务列表 |
| GET | `/tasks/{id}` | 任务详情（provider/model/prompt/seed/耗时/汇总费用/错误/审核结果/`attempts[]`：每次重试或 fallback 的 provider/model、成本、耗时、错误、provider_job_id） |
| POST | `/tasks/{id}/cancel` | 取消排队/运行中的任务（含取消当前 attempt、尽力调 provider cancel、释放 hold） |
| GET | `/moderation/queue?status=blocked&manual_review` | 人工复核队列（审核阻断/待人工） |
| POST | `/moderation/{id}/review` | `{decision: pass|block, note}` → 写 `moderation_record` + 审计；pass 后由运营/制作人重跑对应阶段 |

说明：

- 输入快照：创建任务时服务端写 `generation_task.input_snapshot`（冻结 prompt、负向词、参考图 `asset_version` ids、params、候选链、取定单价、`shot_rev`），worker 只读快照；排队后改资产版本/镜头/模型配置不影响已排队任务。
- 调用记账：每次重试/fallback 的 provider 调用落 `generation_attempt`；任务 `provider`/`model` 为最终候选，`cost_amount`/`cost_credits` 为 attempts 汇总，`/tasks/{id}` 返回 `attempts[]`。
- 陈旧结果：完成写 `shot_version` 时若 `shot.rev` 已变或 `shot.locked` → 版本标 `stale=true`，不更新 `current_version_id`、不推进状态，按成功结算并通知用户；否则正常推进。
- 计费差额：实际 credits > hold 时以实际为准，差额从 available 扣；允许余额为负（仅差额），随后阻断新任务并告警。
- 并发配额以 DB 为准：创建任务事务内按租户 count(queued+running) + advisory lock 校验 `limits.concurrency`（Redis 只做限流/缓存）。
- 派生媒体：图片/视频完成后异步生成 `thumb` / `poster` / `preview`（H.264/AAC 可播预览），失败不阻塞主状态机。
- 独立产物（关键帧/视频/音频）写隐式 AI 元数据（XMP / EXIF / mp4 metadata：工具、task/attempt id、内容编号）；显式水印按配置，成片仍强制显式 + 隐式标识。
- 模型路由服务端解析：按 tenant（租户路由覆盖全局）× kind × purpose 取 `model_route` 候选链，合并参数（`model.defaults` ← `route.params` ← 请求参数，`params_schema` 白名单，未知参数 422）、校验 `capabilities`；客户端不能指定 provider/model。
- fallback：`transient` 失败或熔断打开 → 按 priority 依次尝试下一候选（最多 2 次）；`content` / `moderation_blocked` / `invalid` 不 fallback（防绕过审核）。
- 凭据：租户 active `provider_credential` 优先，否则平台 `provider.credential_ref`；BYOK 需 feature `byok`，自定义路由需 `custom_model_route`。
- 视频为两段式：`POST /shots/{id}/video/generate` 返回 task_id；后台 `video.submit` 向 provider 提交拿 `provider_job_id`（记在 `generation_attempt`），`providers.poll_jobs` 轮询到期 attempt，完成后 `video.finalize` 下载/审核/写版本；轮询不占用 worker 并发槽。`/tasks/{id}` 可看阶段与 `attempts[]`。
- 护栏：创建任务校验租户 queued+running 上限、每日消费上限、available（余额 − held）与预算（已耗 + 已 held）；超限 409 `QUOTA_EXCEEDED` / `SPEND_CAP_REACHED` / `BUDGET_EXCEEDED` / `INSUFFICIENT_AVAILABLE_CREDITS`；租户冻结 403 `TENANT_FROZEN`。
- 计费预扣：创建任务时在同一事务内写 `credit_hold` 占用估算 credits；任务成功结算扣款、失败/取消/审核拦截/缓存命中释放；超时任务由 reaper 释放遗留 hold。`Idempotency-Key` 同 key 不同 payload → 409 `IDEMPOTENCY_CONFLICT`。
- 缓存命中必须校验源任务审核 `passed` 且 `policy_version` 一致（审核策略升级后旧缓存失效）。
- TTS 按 `shot_dialogue` 逐行生成（无对白行时回落 `shot.dialogue`），产物按行写入 shot_version.outputs.audio。
- 输出（关键帧/视频/配音/成片）审核不通过时，任务 `failed`、`error_code=moderation_blocked`，镜头回退并留痕；不自动重跑。

## 8. 审片 / 版本

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/shots/{id}/submit-review` | 创建 review（version_id=当前 shot_version），shot → `review_pending`；通知审批人 |
| GET | `/reviews?status=pending&project_id=&target_type=` | 审片队列 |
| GET | `/reviews/{id}` | 详情（含批注） |
| POST | `/reviews/{id}/approve` | 通过 → shot `approved` |
| POST | `/reviews/{id}/reject` | `{comment, reason_code, back_to: storyboard|keyframe|video}`；reason_code 必填；通知作者 |
| POST | `/reviews/{id}/request-changes` | 需修改（同 reject，但保留当前版本） |
| GET | `/shots/{id}/versions` | 镜头版本列表 |
| GET | `/shots/{id}/versions/{vid}` | 版本详情（snapshot + outputs） |
| POST | `/shots/{id}/versions/{vid}/restore` | 恢复该版本为当前（产生新版本记录） |

## 9. 视频导出与语音字幕（Render / Captions / Overlays）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/render/platforms?region=&category=` | 20 个国内外平台预设（抖音/快手/微信视频号/小红书/B站/西瓜/优酷/腾讯视频/爱奇艺/芒果TV；YouTube、YouTube Shorts、TikTok、Instagram Reels/Feed、Facebook、X/Twitter、Vimeo、LinkedIn、Pinterest），返回推荐分辨率/比例/帧率/码率/容器/说明 |
| GET | `/render/presets` | 分辨率（1080p/2k/4k/5k/8k）、比例（9:16/16:9/1:1/4:5/4:3/21:9/16:10）、fps 选项、fit 模式、平台列表、文字叠加默认样式与帧区间说明 |
| POST | `/episodes/{id}/exports` | 创建视频导出任务（202，`Idempotency-Key` 可选）：`{source_upload_id, platform?, resolution?, aspect_ratio?, fps?, start_frame?, end_frame?, fit?, video_bitrate_kbps?, burn_overlays?, include_ai_label?, ai_label_text?}`；未显式指定字段按平台预设补齐；冻结源上传、settings 与当前文字叠加快照；入队失败 503 `RENDER_ENQUEUE_FAILED` |
| GET | `/episodes/{id}/export-jobs` | 该剧集导出历史 |
| GET | `/render-jobs/{id}` | 导出任务状态 / 错误 / 耗时 / `params`（冻结设置）/ `render_meta`（output_key、字体、平台等） |
| GET | `/render-jobs/{id}/download` | 302 到预签名对象 URL（600s，记审计）；未完成返回 409 `RENDER_NOT_READY` |
| GET | `/episodes/{id}/text-overlays` | 该剧集文字叠加列表（手动 + ASR） |
| POST | `/episodes/{id}/text-overlays` | 新增文字叠加 `{text, start_ms, end_ms, x?, y?, anchor?, font_size?, font_color?, background_color?, background_opacity?, language?}` |
| PATCH | `/text-overlays/{id}` | 修改文字/起止时间/样式与归一化 `x/y`（0–1）+ 9 种 `anchor` 拖拽定位（0.5/0.88 为底部居中默认） |
| DELETE | `/text-overlays/{id}` | 删除文字叠加 |
| POST | `/episodes/{id}/captions/transcribe` | 对已就绪视频上传创建异步 ASR 任务（202）：`{upload_id, language?, replace_existing?}`（默认 `true` 仅替换 AI 字幕、保留手动文字）；入队失败 503 `CAPTION_ENQUEUE_FAILED` |
| GET | `/episodes/{id}/captions/jobs` | 该剧集字幕转写任务列表 |
| GET | `/captions/jobs/{task_id}` | 单个字幕转写任务状态 / 错误 / 输出摘要 |

说明：

- 导出文件必须带 AI 生成标识 —— 显式（片头/角标水印，`include_ai_label` 默认开启）+ 隐式（mp4 元数据：工具、render_job_id、平台/分辨率信息，始终写入）；标识参数不可完全关闭（合规默认开启）。
- 导出流水线（`render.export` → `worker-render -c 1`）：帧区间裁剪 → fps（1–120）→ `cover`（等比铺满裁剪）或 `contain`（等比缩放黑边）→ `drawtext` 文字叠加烧录（`burn_overlays`）→ H.264/AAC → 输出 `tenants/{tid}/projects/{pid}/episodes/{eid}/render/{job_id}/final.mp4`。
- 源视频时长超过 `RENDER_MAX_SOURCE_DURATION_S` 时作业失败并记 `duration_too_long`；输出存储配额不足作业失败并记 `quota_exceeded`；导出任务以租约（`RENDER_JOB_LEASE_S`）防重复执行并支持超时回收。
- ASR 通过模型网关 `kind="asr"`、`purpose="captions"` 路由：`asr_mock`（默认 seed 免费 mock）或 `asr_openai`（OpenAI 兼容 `/audio/transcriptions`，如 Whisper）；任务落 `generation_task(kind=asr)`，worker 用 ffmpeg 抽取 16k 单声道音频后调用，生成 `source="asr"` 的文字叠加（`confidence`/`language`/`segment_index`）。
- 当前导出以单个已就绪源视频为输入；镜头合成（`render.episode` / `POST /episodes/{id}/render`）仍按 R 任务规划推进。

## 10. 通知 / 事件（SSE）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/notifications?unread=true` | 站内通知列表 |
| POST | `/notifications/{id}/read` | 标记已读 |
| POST | `/notifications/read-all` | 全部已读 |

`POST /projects/{id}/events/ticket` → `{ticket, expires_at}`（一次性、短 TTL）
`GET /projects/{id}/events?ticket=...`（SSE；access token 不放 URL，避免进访问日志/Referer）

- 事件类型：`shot.status_changed`、`task.updated`、`render.updated`、`review.created`、`moderation.updated`、`comment.created`
- 负载：`{type, project_id, entity_id, status, error?, ts}`（不含签名 URL / token / PII；媒体链接由客户端按需换新）
- 实现：Redis pub/sub channel `project:{id}:events`；断线重连后客户端用 REST 拉最新状态

## 11. 审计 / 运营后台（平台角色 + 2FA）

- `GET /audit-logs?action=&target_type=&target_id=&from=&to=`（只读）
- `GET /admin/tenants`、`GET /admin/tenants/{id}/usage`
- `POST /admin/tenants/{id}/break-glass` | `{reason, ttl_minutes}`：平台人员临时访问租户数据，写独立审计
- `POST /admin/tenants/{id}/freeze` / `unfreeze`：冻结/恢复租户任务与消费（写审计）
- `GET /admin/tasks?status=failed`、`POST /admin/tasks/{id}/redispatch`、`POST /admin/tasks/{id}/cancel`
- `GET/POST /admin/providers`、`PATCH /admin/providers/{id}`、`POST /admin/providers/{id}/test`（连通性测试）
- `GET/POST /admin/providers/{id}/models`、`PATCH /admin/provider-models/{id}`（模型目录：能力/默认参数/params_schema）
- `GET/POST /admin/model-routes`、`PATCH/DELETE /admin/model-routes/{id}`、`GET /admin/model-routes/preview?kind=&purpose=&tenant_id=`（解析候选链与跳过原因）
- `GET/POST /admin/model-prices`、`PATCH /admin/model-prices/{id}`（按 effective_from 版本化）
- `POST /admin/circuit-breakers/{provider}/{state}`（熔断/恢复，写审计）
- `GET /admin/switches`、`PATCH /admin/switches/{key}`（业务关停开关，见 §13；写审计 `system.switch.update`）
- `GET /admin/costs`：成本（provider 实际成本）- 收入（credits）毛利看板
- `GET /usage`（租户配额用量）

> `/admin/*` 仅平台角色可访问；`audit_log` 对应用 DB 角色只授 INSERT（无 UPDATE/DELETE）。

## 12. 快速创作（P1，同一内核的向导封装）

- `GET /quick/templates`
- `POST /quick/projects {template_id, premise}` → 内部创建 project + episode + 分镜 + 默认资产并自动推进到 `review_pending`
- `POST /quick/projects/{id}/swap {shot_id, character_id|voice_id}` → 底层调 rerun
- 不新增表，纯编排层（审核门禁与 AI 标识同样生效，不可绕过）。

## 13. 业务关停开关（v1.3.1）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin/switches` | 平台管理员：返回 8 项开关定义与当前状态（`key`、`name`、`name_en`、`category`、`description`、`default_enabled`、`enabled`、`reason`、`updated_by`、`updated_at`） |
| PATCH | `/admin/switches/{key}` | 平台管理员：`{enabled: bool, reason?: string}` 运行时开关（`enabled` 必填；`reason` ≤ 200 字）；写审计 `system.switch.update`（`meta: {key, enabled}`）；未知 key 返回 404 `SWITCH_NOT_FOUND` |
| GET | `/system/switches` | 任意租户成员：返回 `{switches: {key: bool}}`，供前端隐藏被关闭功能 |

开关清单（8 项，默认全部开启；`erik_feature_switch` 无记录即启用）：

| key | 业务 | 关闭范围 |
|---|---|---|
| `registration` | 新用户注册 | `POST /api/v1/auth/register` |
| `tenant_creation` | 创建团队/企业租户 | `POST /api/v1/tenants` |
| `member_invite` | 成员邀请 | 邀请创建（`invite_member`） |
| `file_upload` | 文件上传 | 上传预签名与完成确认 |
| `llm_generation` | LLM 剧本/分镜生成 | 剧本结构化、分镜生成请求与 `run_text_task` worker |
| `asr_captions` | 语音识别字幕 | `POST /episodes/{id}/captions/transcribe` 与字幕 worker |
| `video_export` | 视频导出渲染 | `POST /episodes/{id}/exports` 与 `render.export` worker（已完成任务仍可下载） |
| `billing_hold` | 计费预扣 | `create_hold`（`settle_hold`/`release_hold`/`consume_direct` 不受限） |

- **禁用语义**：关闭时接口统一返回 HTTP 503，错误体 `code="FEATURE_DISABLED"`、`details={"switch": key}`；队列中/运行中的生成、字幕、导出任务在 worker 侧被拒绝并落失败态（`feature_disabled`），不调用外部 Provider/FFmpeg。
- **不可关闭**：内容审核、审计日志、登录认证与只读查询接口不可关闭；租户冻结（`TENANT_FROZEN`）与 Provider/Model/Route 的 `enabled` 字段继续作为独立控制。

## 状态码速查

- 401 `UNAUTHENTICATED` / `TOKEN_REUSED`；403 `FORBIDDEN`（角色/项目权限）/ `TENANT_FROZEN`；跨租户 404
- 409 `STATE_CONFLICT`：镜头当前状态不允许该操作；`STALE_WRITE`（乐观锁冲突）；`ASSET_IN_USE`（资产被引用）；`QUOTA_EXCEEDED`；`IDEMPOTENCY_CONFLICT`（同 key 不同 payload）；`TASK_ALREADY_ACTIVE`（同镜头同阶段已有活跃任务）
- 402 / 409 `INSUFFICIENT_CREDITS` / `INSUFFICIENT_AVAILABLE_CREDITS` / `BUDGET_EXCEEDED` / `SPEND_CAP_REACHED`：余额、可用额度（余额 − held）、预算或每日上限不足（超预算阻断；`force=true` 需 producer+ 权限并写审计）
- 422 `VALIDATION_ERROR` / `CONSENT_REQUIRED`；413 `PAYLOAD_TOO_LARGE`；429 `RATE_LIMITED`；503 `FEATURE_DISABLED`（`details.switch`，对应平台业务关停开关已关闭）
