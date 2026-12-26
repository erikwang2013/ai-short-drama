# AI 短剧生产系统 · 功能深拆（Feature Breakdown）

> 仓库：`/home/wwwroot/open-project/ai-short-drama`（v1.2.0 已发布：`main` `22526fd` / tag `v1.2.0`；初稿核验基线 `feat/v1.2` `6940881`）
> 日期：2026-12-26 ｜ 方法：只读核查代码/迁移/测试/OpenAPI/Compose/CI/dev 分支规划文档与 SDD 台账；所有数字均可用文中给出的命令/文件复核，无法直接核实处标注「待核实」。
> 说明：本文件是只读分析的唯一产物，未修改任何代码、文档或 git 状态。
> 更新（2026-12-26，v1.2.1）：所发现的 P1 缺陷已修复、G1 计费核心已交付、全部数据库表已统一 `erik_` 前缀（迁移 `0004_prefix_erik`）；当前交付状态以 [README.md](README.md) 为准。
> 更新（2026-12-26，v1.3.1）：新增 `erik_feature_switch`（迁移 `0006_feature_switches`，逻辑表 37→38、RLS 保持 29）与 8 项平台级业务关停开关；此前更新（v1.3.0）：新增 `erik_video_text_overlay`（逻辑表 36→37，RLS 28→29）与 `asr` kind，交付视频导出（20 平台预设、1080p–8K、7 比例、fps/帧区间、文字烧录）与 ASR 字幕/拖拽编辑；详见 [features.md](features.md) §13。

---

## 1. 项目定位与当前版本状态

### 1.1 定位

- **产品定位**：AI 短剧「生产状态管理系统」——以结构化镜头（Shot）为核心聚合根，数据驱动生成（剧本结构化 → 分镜 → 关键帧/视频/配音 → 审片 → 渲染导出），资产库保障跨镜头一致性，状态机 + 任务队列保障可重跑，多租户/计费/审计支撑 MCN 与团队协作。
- **模式**：一套内核三种皮肤——`erik_tenant.type = personal | team | enterprise`，差异由 `erik_plan.features/limits` + `erik_tenant.settings` + 前端皮肤决定；不另起系统。MVP 主皮肤为 team（MCN 专业台）。
- **形态**：模块化单体后端（FastAPI / Pydantic v2 / SQLAlchemy 2 sync / psycopg3 / Alembic / PostgreSQL 18 / RabbitMQ+Celery / Redis / S3 兼容存储 / nginx 媒体网关）。**当前仓库没有前端应用代码**（`frontend/` 不存在；`docs/architecture.md §9` 标注规划中）。
- **不变原则**（dev `docs/plan.md §1`）：生成/审核/成本挂在 shot；每步输入输出落库、幂等、可单镜头重跑；人工审核点是产品能力；一致性四层（资产绑定→参考图→轴线/站位→生成后校验）；合规（审核门禁/AI 标识/授权留痕）与安全（租户隔离/最小权限/上传校验/服务端计费）为默认值。

### 1.2 版本与 git 状态（2026-12-26 实测）

| 项 | 状态 |
|---|---|
| 分支 / HEAD | `main` / `22526fd docs: add feature breakdown and detailed development task plan`（v1.2.0 已合并发布） |
| 版本口径 | README/docs 标称 **v1.2.0**；tag `v1.2.0` 已创建并推送（指向 `22526fd`），GitHub Release 已发布 |
| v1.2 提交 | `3daabc4` SVG 图 → `9b7f005` 全局 API 限流/缓存加固/安全修复 → `76f484f` 双对象存储 + post/put 预签名 → `4585d00` Anthropic/Gemini 适配器 + 预设 + 管理端密钥配置 → `28b10dc` 源码头 + 内嵌完整性标记 → `6940881` 文档更新 → `22526fd` 功能深拆与开发规划 |
| 工作区 | 仅 `.gitignore` 修改（+12 行）及工具目录未跟踪（`.agents/` `.claude-flow/` `.claude/` `.mcp.json` `.swarm/` `AGENTS.md` `CLAUDE.md` `ruvector.db`）；v1.2 业务改动均已提交 |
| 任务进度 | 67 项任务计划（12+6+7+8+10+7+7+10）中，台账 `progress.md` 记为 complete 的为 **27 项**：F1–F12、M1–M6、P1–P7、A1–A2；**剩余 40 项**：A3–A8(6)、G1–G10(10)、R1–R7(7)、O1–O7(7)、FE1–FE10(10) |
| 计划外增量 | v1.2.0 三条工作流（LLM 适配器/预设/管理端探测、全局限流+缓存加固+生产密钥校验、MinIO/oss 双存储+nginx :8090+`init_storage.py`）及 SVG 图、源码头/内嵌标记、文档同步，不计入 67 项任务 |

### 1.3 已核实数量指标

| 指标 | 数值 | 核实方式 |
|---|---|---|
| 后端源码 | 113 个 `.py`，15,068 行（含空行） | `find backend/app -name '*.py'` + `cat \| wc -l` |
| API 路径 / 操作 | 71 paths / **98 operations** | 脚本统计 `docs/openapi.json`（admin 19、auth 11、me 5、tenants 12、projects 10、trash 1、episodes+script 14、scenes 8、shots 9、uploads 3、models 1、moderation 2、invites 1、plans 1、healthz 1） |
| 数据表 | **36 逻辑表** + 2 个 audit 分区（共 38 条 `create table`） | 解析 `backend/alembic/versions/0001_baseline.py` 内嵌 `SCHEMA_SQL` |
| RLS | **28** 张表 × 28 条 `tenant_isolation` 策略；28 `ENABLE` + 28 `FORCE`；8 张表无 RLS | 同上 SQL 解析；与架构测试 `test_rls_coverage.py` 一致 |
| 索引 | 44 条 `create index`，其中 9 条唯一索引（7 条部分唯一） | 同上 |
| 迁移 | 2 个版本：`0001_baseline`、`0002_invite_lookup_fn` | `backend/alembic/versions/` |
| Celery | 9 个队列；已注册 4 个任务：`poc.process`、`script.structure_episode`、`storyboard.generate_scene`、`upload.scan` | `backend/app/workers/` |
| Compose | 12 服务、3 网络（edge/app/data）、仅 nginx 暴露 8080/8090 | `deploy/compose/docker-compose.yml` |
| CI | 4 个 job：lint / unit / integration / architecture | `.github/workflows/ci.yml` |
| 测试 | **452 条**（unit 222 / integration 199 / architecture 31） | `pytest --collect-only`（本次会话实测；单文件数 unit 17 / integration 40 / architecture 5，含 conftest 与支撑文件） |
| ORM | 36 个表模型（`app/models.py` 聚合导入） | 代码 + RLS 覆盖测试 |
| 前端 | 0 代码；静态官网仅在 `dev` 分支 `site/` | 仓库根目录 + `git ls-tree dev:` |

---

## 2. 功能全景与深拆

> 约定：每域给「业务目标 → 核心流程/规则 → 数据/API/任务 → 状态 → 缺口」。除非另注，「已交付」= 代码+迁移+集成/单元测试已在仓；「规划」= 仅在计划/DDL/表结构中存在。

### 2.1 认证与会话（F7，已交付）

- **目标**：邮箱+密码身份、多设备会话、即时失效、防爆破与防枚举。
- **核心能力/流程**：注册（自动建 `personal_free` 租户 + owner + `erik_billing_account` + 审计 + 发验证邮件）→ 登录（access 15min + refresh 30d）→ 刷新（refresh 轮换；检测到已用 refresh 重用则撤销全部会话）→ 登出/会话列表/单会话撤销。JWT 全量校验：`alg∈{HS256,EdDSA}`、`kid`、`iss`、`aud`、`exp/iat/sub/typ` 必填，access 必含 `tid/av`，refresh 必含 `sid`；`auth_version` 与 DB 比对（改密/重置/成员变更后旧 token 立即失效）。
- **核心规则与边界**：Argon2id；未知邮箱登录执行 dummy Argon2 对齐时序；登录失败限流 `login:{email}:{ip}` 5 次/15min + 渐进延迟；429 带 `Retry-After`；失败审计不含邮箱/口令。access/refresh 由 JSON 返回（裁决 2 的 HttpOnly cookie+CSRF 改造随 FE2 未实施）。
- **数据实体**：`erik_app_user`、`erik_user_session`、`erik_auth_token`（均无 RLS；按 user 维度访问，非租户表）；`erik_auth_token` 仅存 SHA-256 哈希。
- **API（11）**：`POST /auth/register|login|refresh|logout`；`GET|DELETE /auth/sessions`；`DELETE /auth/sessions/{session_id}`；`POST /auth/verify-email|verify-email/resend|forgot-password|reset-password`；另 `GET|PATCH /me`。
- **已知缺口**：并发 refresh 无 CAS（F7 遗留）；登出仅处理主租户；`mfa_enabled` 列存在但无 2FA 实现；无会话设备指纹/风控；refresh 以 JSON 返回，浏览器端安全存储待前端方案。

### 2.2 邮箱验证、找回密码、改密、改邮箱（F8，已交付）

- **目标**：账号生命周期自助闭环且可防枚举、防重放。
- **核心流程/规则**：验证邮件（24h? 以代码 30min TTL 为准，`erik_auth_token` 30min、单次、同 purpose 新 token 作废旧 token）、重发（IP 20/5min）；忘记密码（IP 20/5min，已知/未知邮箱同响应，未知亦不建 token）；重置密码（`auth_version++`、撤销全部会话、作废未用重置 token）；修改密码（需当前密码，10 次/15min 限流，撤销会话并作废重置 token）；改邮箱双验证（需当前密码 → 向新邮箱发确认 token + 向旧邮箱发通知 → confirm 时 `email_verified_at=now`、`auth_version++`、撤销会话）。
- **数据实体**：`erik_auth_token(purpose, token_hash, expires_at, used_at)`；`erik_app_user.pending_email / email_verified_at / password_changed_at / auth_version`。
- **API（7 个独立操作）**：`verify-email`、`verify-email/resend`、`forgot-password`、`reset-password`、`POST /me/password`、`POST /me/email-change`、`POST /me/email-change/confirm`。
- **当前状态**：邮件通过 `core/mail.py` 的 `ConsoleMailer` 输出到日志（测试用 `CaptureMailer`）；**无真实 SMTP 适配器、无 outbox**。
- **已知缺口/风险**：邮件在事务提交后同步发送，失败不回滚且无重试；ConsoleMailer 会把含 token 链接的 HTML 写日志（生产不可用）；忘记密码响应存在时序差异；重置密码不作废 change-email token；邀请邮件失败同属提交后发送问题。

### 2.3 租户、成员、邀请、RBAC、Entitlements（F9，已交付；v1.2 限流加固）

- **目标**：多租户边界、「一套内核三种皮肤」的配置合并与即时生效鉴权。
- **核心流程**：`POST /tenants` 创建团队（team→`team_studio`，enterprise→`enterprise`）；owner 邀请成员（7 天 TTL、单次 SHA-256 token、60/5min 限流、`ALREADY_MEMBER`）；被邀人凭 token 接受（`lookup_invite_by_hash` SECURITY DEFINER 跨租户查 token，`app_rls` 仅获 EXECUTE；错误码 404/401/409/400/403 区分 INVITE_NOT_FOUND / INVALID_TOKEN / ALREADY_ACCEPTED / EXPIRED / EMAIL_MISMATCH；CAS 接受）。成员角色变更/移除：owner 保护、禁止自我提权、`LAST_OWNER` 409、仅 owner 可管理 owner；移除/变更后 `auth_version++` 并撤销目标用户会话。
- **RBAC**：租户角色 `owner/admin/producer/editor/reviewer/viewer`；项目角色 `manager/editor/reviewer`；有效权限 = 租户角色 ∪ 项目角色（`erik_project_member`）。`require_permission(action, project_param)`：非成员/不存在统一 404；同租户非成员操作他人项目 403；支持 `X-Tenant-Id` 头切换（非成员 404）。平台管理员由 `PLATFORM_ADMIN_EMAILS` 环境变量判定（`require_platform_admin`），与租户管理员分离。
- **Entitlements**：`PlanFeatures / PlanLimits / FlowSettings / ModerationSettings / UISettings`；套餐打底 + `erik_tenant.settings` 白名单覆盖（`features/limits/flow/moderation/ui`，`build_entitlements` 校验后写入并失效缓存）。默认流程：personal `checkpoints=[final_review]` + `auto_advance=true`；team `[keyframe_review, final_review]`；enterprise 5 检查点（script_confirm/storyboard_confirm/keyframe_review/video_review/final_review）。Redis 缓存 60s（TTL 抖动、singleflight、负缓存），失效用版本键 `ent:ver:{tid}`；`tenant_api_rpm` 供全局限流中间件读取（异常回退 0）。
- **数据实体（RLS）**：`erik_tenant_member`、`erik_tenant_invite`、`erik_subscription`、`erik_billing_account`、`erik_quota_usage`；`erik_tenant`/`erik_plan` 无 RLS；`erik_project_member` RLS 通过 `exists(erik_project …)`。
- **API（租户 12 + invites 1 + plans 1）**：`POST /tenants`；`GET|PATCH /tenants/current`；`GET|POST /tenants/current/members`；`PATCH|DELETE /tenants/current/members/{user_id}`；`GET|PUT /tenants/current/model-routes`；`GET|POST /tenants/current/provider-credentials`；`DELETE /tenants/current/provider-credentials/{credential_id}`；`POST /invites/{token}/accept`；`GET /plans`。
- **当前状态**：底座交付；套餐仅 4 条 seed（`personal_free/personal_pro/team_studio/enterprise`）。
- **已知缺口/风险**：`PATCH /tenants/current` 整块覆盖 `settings`（无字段级合并/并发控制）；邀请邮件提交后发送失败会留下已提交邀请且重试产生重复 pending；成员移除后未清理 pending 邀请；订阅/席位/支付/生命周期无业务代码（`erik_subscription` 仅建表）；平台管理员无 MFA/break-glass 审计；企业 SSO 等为 Phase 3。

### 2.4 API 约定、中间件、限流与缓存（F10 + v1.2，已交付）

- **目标**：统一错误/追踪/版本/安全头语义，统一入口防刷与缓存韧性。
- **全局中间件**（`app/main.py`）：`RequestIdMiddleware`（最外层，透传白名单 `[A-Za-z0-9._-]{1,64}` 的 `X-Request-Id`，否则生成；`/api/v1*` 回写 `X-API-Version: v1`）→ `ApiRateLimitMiddleware` → `SecurityHeadersMiddleware` → `BodySizeLimitMiddleware`（默认 1 MiB，`MAX_REQUEST_BODY_BYTES`）。
- **错误体**：`{code, message, request_id, details?}`；参数校验统一 `VALIDATION_ERROR` 422 且剥离 `input/ctx`；500 仅 `INTERNAL_ERROR` 且日志与响应 request_id 一致；HTTPException 映射稳定 code。业务错误码（代码内实测）：`INVALID_TOKEN` 401、`NOT_FOUND` 404、`FORBIDDEN` 403、`CONFLICT` 409、`PRECONDITION_REQUIRED` 428、`VALIDATION_ERROR` 422、`QUOTA_EXCEEDED` 409、`CONTENT_BLOCKED` 422、`SHOT_LOCKED`/`STALE_WRITE` 409、`UPLOAD_TOO_LARGE`/`UPLOAD_NOT_FOUND` 422、`NO_ROUTE` 409、`INVALID_PARAMS` 422、`NO_PRICE` 409、`INSUFFICIENT_CREDITS` 402、`IDEMPOTENCY_CONFLICT`/`TASK_ALREADY_ACTIVE` 409、`GENERATION_FAILED` 502、`RATE_LIMITED` 429、`KMS_*`。
- **安全头**：`X-Content-Type-Options: nosniff`、`Referrer-Policy: strict-origin-when-cross-origin`、`CSP: default-src 'none'; frame-ancestors 'none'`；非 dev/test 且非本地 Host 时追加 HSTS。
- **限流**：Redis Lua 滑动窗口（`rl:*`）；全局 `/api/v1/*`（OPTIONS 豁免）：客户端 IP 默认 3000 次/60s（`API_RATE_LIMIT_PER_MINUTE`），Bearer access token 可解出 `tid` 时再按租户 `api_rpm` 限流（0 或负数=不额外限制）；超限返回统一 429 + `Retry-After` + 安全头；`RATE_LIMIT_FAIL_CLOSED` 默认 false（Redis 故障 fail-open）。IP 识别只信 `TRUSTED_PROXIES` 内的 XFF 最右非代理项（v1.2 修复）。
- **缓存**（`core/cache.py`）：cache-aside：TTL 抖动 `[0.8,1.0]×base`（最小 1s）、进程内锁 + Redis `SET NX PX 5000` singleflight、负缓存 8s（可带版本标签）、Lua compare-and-delete 释放锁、Redis 异常回退 DB。
- **已知缺口/风险**：按路由的细粒度用户/租户限流未做（仅登录/邀请/令牌等点状限流 + 全局限流）；fail-open 默认；无分布式追踪/结构化日志字段贯通；OpenAPI `info.version` 已随 v1.2.0 对齐为 `1.2.0`；部分 202 响应未写入 OpenAPI 描述；`app.add_middleware` 顺序需保持（已由单测覆盖）。

### 2.5 审计与软删（F11，已交付）

- **目标**：关键操作可追溯、审计不可夹带敏感信息、删除可恢复且不泄漏。
- **审计**：`audit(session, …)` 在**调用方事务内** `add + flush`（写失败回滚业务）；`assert_payload_clean` 拒绝敏感键（token/password/secret/authorization 等及 camelCase 变体）、含 query 的 URL、`/media/…?` 签名链接、Bearer、JWT 形态串与邮箱；因此各服务审计 meta 只放实体 id、状态、字段名列表。`erik_audit_log` 按 `created_at` 月度 RANGE 分区（基线含 `erik_audit_log_2026_12` 与 `erik_audit_log_default`），父表 RLS；`app_rls` 对分区**不授权**（防止绕开父表 RLS），但**对 `erik_audit_log` 父表授予 SELECT/INSERT/UPDATE/DELETE**（与文档「审计仅 INSERT」不一致，详见 §5）。
- **软删**：`SoftDeleteMixin.deleted_at` + `alive()` + `get_alive_or_404`；目前**仅 5 张表有 `deleted_at`**：`erik_project、erik_asset、erik_episode、erik_scene、erik_shot`。各服务显式检查父链存活（deleted 父级 → 404）；恢复时检查父级存活与 `order_no` 唯一冲突。
- **API**：无审计查询/导出端点（O1 规划）；`GET /trash`。
- **已知缺口**：审计仅追加未在 DB 权限层强制；软删为逐表 opt-in，非统一作用域；`erik_audit_log` 分区维护与保留策略无定时任务；平台管理员 break-glass 审计未实现。

### 2.6 项目、项目成员与回收站（P1/P2，已交付）

- **目标**：租户内多项目协作与误删恢复。
- **流程/规则**：项目 CRUD（可更新 `name/description/cover_url/default_style_id/budget_credits`）；列表 cursor 分页 + `q/status/limit(1–100)`；`default_style_id` 必须指向本租户存活资产（否则 422）；项目成员（manager/editor/reviewer）增删改；软删/恢复；`GET /trash` 汇总本租户已删 project/episode/scene/shot（按 `deleted_at` 倒序）。成员列表通过原始 SQL 联 `erik_tenant_member/erik_app_user`（模块边界约束）。
- **数据实体**：`erik_project`、`erik_project_member`、`erik_episode`（软删），均受 RLS。
- **API（11）**：`GET|POST /projects`；`GET|PATCH|DELETE /projects/{id}`；`POST /projects/{id}/restore`；`GET /projects/{id}/members`、`POST /projects/{id}/members`、`PATCH|DELETE /projects/{id}/members/{user_id}`；`GET /trash`。
- **后台任务**：无。
- **已知缺口/风险**：`list_trash` 无分页上限；删除/恢复权限不对称（P2）；项目软删不级联子表，仅靠父链查询过滤；`budget_credits` 仅存储未执行（G1）；无项目归档/复制/导出。

### 2.7 剧集、剧本导入、结构化与确认（P2/P5/P7，已交付）

- **目标**：把剧本原文经 LLM 结构化（场景/角色/动作/对白）并经人工确认落为场景；提供整集 Preflight 门禁框架。
- **流程**：
  1. 剧集 CRUD：`order_no` 默认 `max+1`，存活唯一（部分唯一索引 `episode_project_order_uq`，冲突 409）；`GET /projects/{id}/episodes`、`POST /projects/{id}/episodes`、`GET/PATCH/DELETE /episodes/{id}`、`POST /episodes/{id}/restore`。
  2. `POST /episodes/{id}/script` 导入：字符数受 `max_script_chars` 限制（超限 409 `QUOTA_EXCEEDED`）；重置 `structured_script`；`script_status=imported`；输入审核 `guard_text`（blocked 时提交审核记录后再 422）。
  3. `POST /episodes/{id}/script/structure`（202）：状态须 `imported|structured`；输入审核；解析 `llm/script_structure` 候选链；建 `erik_generation_task(kind=script_structure)`，`input_snapshot` 含 script_hash；置 `structuring`；审计；入队 `script.structure_episode`（llm 队列）。幂等 header `Idempotency-Key` 为未请求的可选能力，存在重放缺陷（台账 P5）。
  4. Worker `run_structure_task`：CAS `claim_task`（queued→running）→ `text_call.run_text_task`（快照候选链、transient fallback≤2、直接扣费）→ `on_output` 钩子校验 JSON 可解析为结构化输出（失败重试同候选一次后再失败 `invalid`），输出 `guard_text` 审核（blocked → `moderation_blocked`）→ 写 `structured_script` + `script_status=structured`；失败回到 `imported` 并审计。异常由 `_contain_failure` 在新事务内收敛。
  5. `PATCH /episodes/{id}/script/structured` 仅 `structured` 状态可人工编辑；`POST …/script/confirm` 要求 `structured` 且无已有场景（`SCENES_EXIST`），按 1..n 生成 `erik_scene` 并置 `confirmed`。
  6. `POST /episodes/{id}/preflight`：`validate_episode` 汇总 `blockers/warnings/estimated_credits/available_credits`；内置 blocker：`SCRIPT_NOT_CONFIRMED`、`NO_SCENES`、`NO_SHOTS`、`DELETED_PARENT_REFERENCE`；`register_check/register_estimate` 为后续模块预留钩子；action 非法 422。**当前估算默认 0、仅框架**。
- **数据实体**：`erik_episode`（`script_raw/structured_script/script_status`、RLS、软删）；`erik_generation_task`、`erik_generation_attempt`、`erik_credit_ledger`、`erik_moderation_record`；`erik_scene`。
- **API（剧本/剧集 14 + preflight 已含）**：`/projects/{id}/episodes`(2)、`/episodes/{id}`(3)、`restore`、`preflight`、`script`(2)、`script/confirm`、`script/structure`、`script/structured`、`shots/batch-update`、`storyboard/generate`。
- **后台任务**：`script.structure_episode`（llm 队列）。
- **已知缺口/风险**：`request_structure` 在服务层中途 commit（为持久化被拦审核记录）；幂等重放缺陷；重新结构化失败时保留旧 `structured_script` 而状态回 `imported`；`_task_tenant` 用 superuser `SessionLocal` 查租户（依赖运行库为高权限角色）；计划要求的「按场景分块+逐场景生成/审核」在当前实现中是否成立未核实（待核实）；preflight 估费未接入任何估算器；`Idempotency-Key` 未写入 OpenAPI。

### 2.8 场景、镜头、分镜表、对白行、分镜生成与 Preflight（P3/P4/P6/P7，已交付）

- **目标**：以场景→镜头树维护分镜表，支持多人并发编辑、锁定、复制、排序、批量更新、对白行与按场景/整集生分镜。
- **核心流程/规则**：
  - **场景**：`POST /episodes/{id}/scenes`（无此端点，场景由 confirm 生成；实际端点见下）；`order_no` 部分唯一 `scene_episode_order_uq`，冲突 409；`status∈{draft, storyboard_ready}`；`scene_asset_id` 须为本租户存活资产；`PATCH/DELETE/restore`；删除/恢复时校验父集存活与序号冲突。
  - **镜头**：可写字段白名单（`duration_sec` 默认 3、`shot_size/camera_angle/camera_move/action_desc/dialogue/emotion`、`character_ids/prop_ids/costume_ids/ref_image_ids`、`scene_asset_id`、`prompt/negative_prompt/continuity_anchor/budget_credits`）；`status` 11 状态（draft→…→approved/rendered）；资产引用存在性校验（`erik_asset` 存活、`erik_asset_version` 经 asset 存活）；`order_no` 默认 `max+1`、创建时应用层查重（**无 DB 唯一索引**）；创建/删除/恢复/复制后 `_relink_scene` 重算 `prev_shot_id/next_shot_id`。
  - **乐观锁**：`PATCH /shots/{id}` 必须带 `If-Match`（缺 428、非正整数 422）；CAS `UPDATE … WHERE rev=:rev AND locked=false AND deleted_at IS NULL`；锁住→`SHOT_LOCKED` 409；版本不匹配→`STALE_WRITE` 409；成功 `rev+1`；`approved/rendered` 被编辑时回退 `storyboard_ready` 并清错误。
  - **锁定/删除**：`lock`/`unlock`；锁定的 shot 禁编辑/删除（409）；软删/恢复检查 scene/episode/project 存活；`duplicate` 复制全部业务字段为 `storyboard_ready`、新 rev=1。
  - **排序**：`POST /scenes/{id}/shots/reorder` 要求 `shot_ids` 与存活镜头集合完全一致（否则 422）；**不检查锁定**（台账 P3）。
  - **批量更新**：`POST /episodes/{id}/shots/batch-update` 单事务；空列表/重复 `shot_id` 422；任一镜头 NOT_FOUND 404（details 带 shot_id）；锁定/陈旧 409（details 带 shot_id 与 code）；全有或全无。
  - **对白行**：`GET|PUT /shots/{id}/dialogues` 全量替换（按 `order_no` 唯一 `shot_dialogue_order_uq`）；**不递增 shot.rev**（台账 P4）。
  - **分镜生成**：`POST /scenes/{id}/storyboard/generate`（有镜头且 `replace=false` → 200 `{skipped:true}`；否则 202 + task_id）；`POST /episodes/{id}/storyboard/generate` 对每个需生成的存活场景建任务并 fan-out（返回 tasks + skipped，非 202）。请求：输入审核 → `resolve_candidates(llm, storyboard)` → `SELECT … FROM erik_episode FOR UPDATE` 串行化配额计数 → `max_shots_per_episode` 超限 409 → 建 `erik_generation_task(kind=storyboard)`（快照候选链 + `input_snapshot{scene_id,replace}`）→ `replace=true` 先软删旧镜头（不可回滚）→ 审计 → `send_task("storyboard.generate_scene", queue=llm)`。
  - **Worker**：`run_generate_scene` 按快照执行 `run_text_task`，输出解析 `StoryboardDraft`（无效重试一次后失败 `invalid`），输出审核，创建 `status=storyboard_ready` 的镜头并置 scene=`storyboard_ready`，审计 + `publish_event`（Redis pub/sub，best-effort）。
- **数据实体**：`erik_scene`、`erik_shot`、`erik_shot_dialogue`（RLS；scene/shot 软删）；`erik_shot_comment`、`erik_shot_version` 仅建表（R3/G3）。
- **API（19）**：scenes 8：`GET /episodes/{id}/scenes`、`PATCH|DELETE /scenes/{id}`、`POST /scenes/{id}/restore`、`GET|POST /scenes/{id}/shots`、`POST /scenes/{id}/shots/reorder`、`POST /scenes/{id}/storyboard/generate`；shots 9：`GET|PATCH|DELETE /shots/{id}`、`GET|PUT /shots/{id}/dialogues`、`POST /shots/{id}/duplicate|lock|unlock|restore`；另有 episodes 下的 `shots/batch-update` 与 `episodes/{id}/storyboard/generate`（已计入 §2.7 的 14）。
- **后台任务**：`storyboard.generate_scene`（llm 队列）。
- **已知缺口/风险**：`erik_shot.order_no` 无 DB 唯一索引（仅应用层）；锁定镜头仍可 reorder；dialogue PUT 不 bump rev；`character_names` 解析后未持久化（A6）；`replace=true` 并发请求可都追加；直接 create/delete/restore shot 端点绕开整集配额锁；`erik_shot_comment` 批注、`erik_shot_version` 快照、状态机推进与 stale 结果规则未交付（R3/G2/G3）；事件总线仅 pub/sub 占位、无 SSE（G8）；batch-update 不覆盖对白行；OpenAPI 未描述 202。

### 2.9 上传预签名、存储配额、`upload.scan` 与媒体审核（A1/A2，已交付；v1.2 扩展存储）

- **目标**：浏览器直传对象存储前的类型/大小/配额门禁，以及上传后不可信内容的扫描与净化。
- **流程/规则**：
  - `POST /uploads/presign`（`project:write`）：purpose 白名单 → 允许 content-type（`asset_ref` 三图格式；`license_doc` pdf/png/jpeg；`cover` 三图；`other` 三图+pdf）；大小 ≤ `min(erik_plan.max_upload_mb, MAX_UPLOAD_MB_DEFAULT=200)`（-1 表示不限取全局）；存储配额 `used + size ≤ storage_gb`（否则 409 `QUOTA_EXCEEDED`）；生成 key `tenants/{tid}/{uuid}.{ext}`；建 `erik_upload(status=pending)`；按 `S3_PRESIGN_MODE` 返回 POST policy（fields + content-length-range）或预签名 PUT（headers）；TTL 600s；审计 `upload.presign`。
  - `POST /uploads/{id}/complete`（`project:write`）：行锁；非 pending 幂等返回当前状态；`head` 对象（不存在 422 `UPLOAD_NOT_FOUND`；`NoSuchBucket` 提示运行 `init_storage.py`）；实际大小 > 声明 → 422 `UPLOAD_TOO_LARGE`；置 `scanning`；`erik_quota_usage` 累加 `storage_bytes`（周期 1970-01-01 的 upsert）；审计；提交后 `send_task("upload.scan", queue=moderation)`。
  - `GET /uploads/{id}`：任意租户成员可读状态/拒绝原因/key/purpose。
  - Worker `upload.scan`：行锁；非 `scanning|pending` 幂等；`head` 缺失→`not_found`；魔数 + purpose 白名单校验（`type_not_allowed`/`type_mismatch`，允许纠正为实际允许类型）；ClamAV TCP INSTREAM（`CLAMAV_ENABLED=false` 时跳过扫描；不可用→`scan_unavailable` fail-closed；`virus`）；图片 Pillow `verify` + 40MP 上限 + 按像素重编码去 EXIF/ICC 等元数据（`decompression_bomb`/`invalid_image`），PDF 原样；`guard_media`（优先路由 `moderation_media`，回退 `moderation_text`；无路由时本地按允许 MIME 通过/否则 blocked；原始结果写对象存储 `tenants/{tid}/moderation/*.json`）；拒绝原因：`moderation`/`moderation_failed`；通过则回写净化后的对象、按 `stored - old` 调整存储用量、更新 `content_type/size_bytes`、置 `ready`；异常由 `_contain_failure` 在新事务置 `rejected(scan_error)`；全程审计 `upload.scan`。
- **数据实体**：`erik_upload`（RLS；无软删）、`erik_quota_usage`（RLS）、`erik_moderation_record`（RLS）、`erik_asset`（仅被校验存在）；`moderation/queue` 与 `moderation/{id}/review` 提供 blocked/manual_review 人工复核（`project:review`，状态冲突 409，审计 `moderation.review`）。
- **API（3 + 审核 2）**：`POST /uploads/presign`、`GET /uploads/{id}`、`POST /uploads/{id}/complete`；`GET /moderation/queue?status=`、`POST /moderation/{id}/review`。
- **后台任务**：`upload.scan`（moderation 队列）。
- **已知缺口/风险**：配额只在 presign 检查，complete 不再复核（并发未完成上传可超 `storage_gb`）；被拒/废弃上传不回收 `storage_bytes`（代码无递减路径）；complete 在行锁期间做远程 head；broker 入队失败（提交后）会让 upload 停在 scanning（无 reaper）；`erik_quota_usage.used numeric(14,2)` 上限约 931 GiB；ClamAV 关闭即跳过扫描；`PURPOSE_MEDIA_TYPES` 与 asset presign 白名单重复维护；guard_media 调用 service 私有函数；收到/发送类型纠正后文件扩展名不更新；拒绝分支部分未单测；上游图像/视频适配器仍为占位；资产表写入与授权校验等待 A4–A6。

### 2.10 对象存储与媒体网关（A1/A2 + v1.2，已交付；A3 未交付）

- **目标**：对象存储可切换（MinIO 或 `erikwang2013/oss`），浏览器经 nginx 直传，媒体读取经 `secure_link` 网关。
- **核心实现**：
  - `core/storage.py`：boto3 S3v4 **path-style**；内部 client（`S3_ENDPOINT`）用于 head/get/put/delete（分批 1000）；公网 client（`S3_PUBLIC_ORIGIN`，默认 `http://127.0.0.1:8090`）用于 `generate_presigned_post` / `generate_presigned_url`；`PRESIGN_TTL_S=600`；`ensure_bucket(public_read=True)` 幂等建桶并 best-effort 设置匿名 `s3:GetObject`（供 nginx 代理免凭据；oss 可能拒绝该策略时仅告警）；`head` 识别 MinIO 错误头 `x-minio-error-code`，无错误头的 404 视为对象不存在；每元组配置缓存 `Storage` 实例。
  - `scripts/init_storage.py`：幂等初始化桶。
  - nginx（`deploy/nginx/nginx.conf`）：`:80` 暴露 `/healthz`；`/media/` 仅 GET，`secure_link` 校验后 rewrite 到 `/${S3_BUCKET}/$1` 并代理到 `S3_UPSTREAM`；`:8090` 为 S3 API/上传代理（保留 URI/Host，512m body，关闭缓冲）。`/upload/` 为遗留代理路径。
  - Compose：MinIO 固定镜像 `RELEASE.2025-04-22`；`S3_UPSTREAM` 可切 `oss:9000`；文档给出 `S3_PRESIGN_MODE=post|put`。
- **API**：无业务端点（媒体发链签名 API 属 A3）。
- **当前状态**：存储双后端、nginx 代理、初始化脚本已交付；**oss 未做真实环境联调**（任务报告自述）；`/media/` 的 `secure_link` 签名由 nginx 校验，但应用侧尚未交付生成签名 URL 的接口（A3）。
- **已知缺口/风险**：PUT 模式不限制 Content-Length（仅 complete 用 head 校验超发，滥用带宽风险见代码注释）；nginx 仅 HTTP（需边缘 TLS）；`MEDIA_SIGN_SECRET` 生产强度校验阈值仅 ≥8 且非占位；上传经 nginx 8090 的端到端路径在 A1/A2 阶段未真实联调（A3 待验）。

### 2.11 模型网关（M1–M6 + v1.2，已交付）

- **目标**：DB 驱动的供应商/模型/路由/计价/凭据体系，新增供应商只加适配器+配置；业务层只提交业务参数，客户端不能指定 provider/model。
- **分层与路由解析**：`erik_provider → erik_provider_model → {erik_model_price(effective_from), erik_model_route(tenant? × kind × purpose × priority)}`；`erik_provider_credential`（平台 `tenant_id is null` 或租户 BYOK）。`kind ∈ llm|keyframe|video|tts|moderation`。
  - 链选择：若租户在该 `(kind,purpose)` 有任意启用路由，**整链覆盖**全局；否则用全局链；按 priority、created_at、id 升序。
  - 逐候选评估：model/provider 启用 → 参数合并（`erik_provider_model.defaults ← route.params ← 请求参数`；请求先按 `params_schema` 校验，自动注入 `additionalProperties:false` 与空 `properties` 以拒绝未知参数，422 `INVALID_PARAMS`）→ 能力校验（`max_duration_s / aspects / max_ref_images / max_chars`；`structured_output` 在计划中但代码未校验）→ 取当前生效价（`effective_from <= now` 最新；无生效价 `NO_PRICE` 409 **会中止整链解析**）→ 取有效凭据。至少 1 个候选返回；否则首个参数错误或 `NO_ROUTE` 409。
  - 预览：`GET /admin/model-routes/preview?kind=&purpose=&tenant_id=` 返回链上每项 `candidate/skipped + skip_reason + 合并参数 + 单价 + credential_source`。
  - 缓存：仅缓存路由引用（非模型/价格/凭据），key `routes:{tenant|global}:{kind}:{purpose}`，TTL 60s + 全局/租户版本标签 `routes:ver:*`，任何 Redis 失败回退 DB；路由/租户链变更主动 `invalidate_route_cache`。
- **快照与任务原语**：`create_task` 校验 kind（7 种）→ 把候选链（provider_config、合并参数、单价/credit_rate、能力）冻结进 `input_snapshot`，`input_hash` 覆盖 snapshot；`idempotency_key` 唯一（`generation_task_idem_idx`）+ `idempotency_hash` 覆盖请求（不含候选链），同 key 同 hash 返回原任务、异 hash 409 `IDEMPOTENCY_CONFLICT`；同一 shot 同 kind 仅一个 queued/running（部分唯一 `generation_task_one_active_uq`，冲突 409 `TASK_ALREADY_ACTIVE`）。`claim_task` CAS queued→running；`start_attempt` 逐次调用记录 `erik_generation_attempt`（attempt_no 唯一）；`finish_attempt/succeed_task/fail_task` 汇总 attempts 的 `cost_amount/cost_credits`。
- **LLM 直接扣费（`text_call`）**：`call_text` 解析链→建任务→`run_text_task` 同步执行；最多尝试 3 个候选；**transient 才切换下一候选**（content/invalid 不 fallback，防绕过审核）；`on_output` 钩子可 retry 同候选或 fail；成功按 `cost_credits = round(cost_amount × credit_rate, 0.01)` 调 `consume_direct`：`erik_billing_account` 行锁 FOR UPDATE、`available = balance - SUM(held)` 校验（不足 402）、唯一消费索引保证按 task 幂等、写 `erik_credit_ledger(kind=consume, amount=-charge, balance_after, note=provider_cost)`。预检仅按 `candidates[0]` 估价（短路；真正扣费前会重锁重查）。
- **凭据与 BYOK**：`core/kms.py` 本地 `LocalKeyProvider`（仅版本 1，`CREDENTIAL_ENC_KEY` base64 32 字节）→ AES-256-GCM，密文格式 `v{ver}:{base64(nonce+cipher+tag)}`；写接口只写不读，列表/创建响应仅 `last4` 掩码；`resolve_credential_secret` 优先租户/平台 active credential（租户优先、最新优先）并更新 `last_used_at`，否则解析 `erik_provider.credential_ref` 仅支持 `env:NAME`；租户 BYOK 受 `features.byok` 开关控制（403）；平台凭据仅平台管理员可管理。
- **目录与 seed**：`GET /models/catalog?kind=`（任何登录用户；仅列启用 provider+model 且当前有生效价者，跳过 NO_PRICE）；`scripts/seed_models.py` 幂等 seed 4 个默认 provider（llm/image/video/tts）+ 模型/路由/价格（mock 适配器）。
- **API**：admin 19 个（`/admin/providers` GET/POST、`/admin/providers/{id}` PATCH、`/admin/providers/{id}/models` GET/POST、`/admin/provider-models/{id}` PATCH、`/admin/providers/{id}/test` POST、`/admin/provider-presets` GET、`/admin/credentials` GET/POST、`/admin/credentials/{id}` DELETE、`/admin/model-prices` GET/POST、`/admin/model-prices/{id}` PATCH、`/admin/model-routes` GET/POST、`/admin/model-routes/preview` GET、`/admin/model-routes/{id}` PATCH/DELETE）；租户侧 7 个（`GET|PUT /tenants/current/model-routes`、`GET|POST /tenants/current/provider-credentials`、`DELETE /tenants/current/provider-credentials/{id}`，均已计入 §2.3 的 12 个 tenants 操作）；`GET /models/catalog`。
- **已知缺口/风险**：熔断（计划 M4/W4/O1）未实现；无 `input_hash` 成功缓存复用、无 stale 结果处理（G2/G3）；`NO_PRICE` 应跳过候选而非中止解析（M4 待修）；参数 schema 仅校验原始请求参数，不校验 defaults/route 参数；估费未乘单位（`unit` 仅存储）；`build_adapter` 异常未归类；目录存在 N+1 查询；seed 缓存 TTL 说明待核实；`erik_credit_hold`/预算/每日上限/告警未交付（G1）；租户自定义路由 PUT 为删旧插新（无版本/并发保护，但 `with_tenant` 事务内）；管理端对 provider 的 `base_url` 仅由协议层强制 https+SSRF 校验，无域名白名单（计划提到平台白名单）。

### 2.12 LLM 适配器与管理端配置（M4 + v1.2，已交付）

- **目标**：多供应商文本模型接入；管理端可配置接口地址/密钥并探测连通性。
- **适配器注册表（11）**：`llm_mock`、`image_mock`、`video_mock`、`tts_mock`、`moderation_mock`、`openai_compatible`、`anthropic`、`gemini`、`image_default`、`video_default`、`tts_default`。`ProviderAdapter` 协议含 `generate_text/generate_image/generate_tts/submit_video/poll/fetch/cancel/moderate`；`ProviderResult` 带 `cost_amount/duration_ms/raw`；`ProviderError(code=transient|content|invalid)`。
- **适配器能力**：`openai_compatible`（chat completions，兼容 OpenAI/DeepSeek/Qwen/智谱/Moonshot/豆包/MiniMax/文心等）；`anthropic`（Claude Messages API）；`gemini`（Google generateContent）；均通过 `SafeHttpClient`（仅 https、解析后全部 IP 必须公网、连接固定校验 IP + 原 Host/SNI、禁重定向、禁环境代理）发起，`ping()` 用于连通性测试，错误文本脱敏（替换 secret）；三个真实适配器当前仅实现文本（llm）能力，图像/视频/TTS/审核仍由 mock/default 占位（待核实非文本方法的具体实现边界）。
- **Provider 预设**：`backend/app/providers/adapters/presets.py` 10 个预设（openai、anthropic、gemini、deepseek、qwen、zhipu、moonshot、doubao、minimax、baidu），含 adapter、base_url、示例模型、凭据引用建议；`GET /admin/provider-presets`（平台管理员）。
- **探测**：`POST /admin/providers/{id}/test`：mock 适配器直接 `{ok:true}`；真实适配器优先用已存平台凭据（`get_active_credential(session, None, provider_id)`，解密失败返回固定错误），否则用 `credential_ref`；缺 base_url/凭据返回可读错误；5s 超时调用 `ping()`（无 `ping` 则 GET base_url）；异常信息截断 500 字并替换 secret 为 `***`；结果写审计 `model.provider.test`。
- **API**：`GET /admin/provider-presets`、`POST /admin/providers/{id}/test`、`/admin/credentials*`、`/admin/providers*`（均计入 admin 19）。
- **已知缺口/风险**：真实供应商无联网集成测试（单测用 mock transport）；非文本真实适配器缺失（影响 G4–G6）；无模型列表自动发现（需手填 `erik_provider_model`）；`base_url` 域名白名单未实现；`ping` 语义依赖各适配器实现（openai-compatible 用 models 列表或轻量调用，具体待核实）；管理端探测仅用平台凭据，不使用租户 BYOK 凭据（按设计）。

### 2.13 Worker、Celery 与事件（F5 + 各模块，已交付基础）

- **目标**：API 与异步任务共享 service；队列分池、可重投、JSON-only、租户上下文一致。
- **配置**（`workers/celery_app.py`）：Broker RabbitMQ；`task_serializer=json`、`accept_content=[json]`、`acks_late`、`reject_on_worker_lost`、`worker_prefetch_multiplier=1`；9 个队列：`orchestration / llm / image / video / audio / moderation / check / render / media`；路由：`poc.process→orchestration`、`script.*→llm`、`storyboard.*→llm`、`upload.scan→moderation`；`beat_schedule={}`（占位）。
- **已注册任务（4）**：`script.structure_episode(task_id)`、`storyboard.generate_scene(task_id)`、`upload.scan(upload_id)`、`poc.process`（PoC）。真实 worker 任务先以 superuser `SessionLocal` 读 `tenant_id`，再 `with_tenant(tenant_id)` 执行；失败用 `_contain_failure` 在新事务收敛状态；均为同步阻塞调用（LLM 调用发生在 worker-llm 进程内）。
- **Compose 进程**：`api`、`worker-orch`、`worker-llm`、`worker-moderation`、`beat` 已起；image/video/audio/check/render/media 专用 worker 未部署（G4–G6/R6 未交付）。
- **事件**：`core/events.py::publish_event(project_id, event)` 向 Redis `project:{id}:events` 发布 JSON（best-effort，异常不抛出；连接 0.5s 超时）；目前仅分镜生成成功后调用；**无 SSE 端点、无 ticket 鉴权、无事件持久化/重放**（G8）。
- **已知缺口/风险**：`beat_schedule` 为空 → stale 任务回收、上传超时、软删清理、存储生命周期、审计分区维护全无；`task_acks_late` 下重复投递依赖各任务幂等（文本任务 CAS、扫描行锁设计已考虑）；无任务重试策略/死信队列；`_task_tenant` 绕过 RLS（与 §2.7 同）；轮询型两段式任务（video poll）未实现。

### 2.14 安全机制（F1–F12/M1–M3/A1–A2 + v1.2，底座已交付）

- **认证/会话**：Argon2id、JWT 全量校验、refresh 轮换 + 重用检测、`auth_version`、一次性哈希 token、改邮箱双验证、登录限流+渐进延迟+dummy hash 时序对齐、邀请/令牌/密码校验限流、全局 API 限流（IP + 租户 `api_rpm`）、限流 fail-closed 开关。
- **生产配置校验**（`Settings._validate_production_secrets`，仅非 dev/test）：`JWT_SECRET` ≥32 字节且非占位；`MEDIA_SIGN_SECRET` ≥8 且非 `change-me`；`CREDENTIAL_ENC_KEY` 合法 base64 32 字节。
- **网络/请求**：nginx 唯一入口；仅信 `TRUSTED_PROXIES` 的 XFF；1 MiB 请求体上限；安全头 + 生产 HSTS；错误体不透内部细节；审计 meta 卫生（防签名 URL/token/邮箱入库）；`request_id` 透传且 500 一致。
- **数据保护**：RLS（28 表 ENABLE+FORCE，`with_tenant` 内 `SET LOCAL ROLE app_rls` + `set_config('app.tenant_id', …, true)`）；凭据 AES-256-GCM；SSRF 安全 HTTP（https-only、全解析 IP 公网、IP 固定 + SNI/Host、禁重定向、无环境代理）；上传类型/大小/魔数/ClamAV/40MP/去 EXIF/媒体审核；对象 key 带租户前缀；`erik_provider` 等 5 张模型表无 RLS 但管理接口仅平台管理员。
- **缓存/防刷韧性**：TTL 抖动、singleflight、负缓存、版本键失效、Redis 故障回退。
- **已知缺口/风险（与 docs 自陈一致）**：运行库仍为 compose superuser `app`（RLS 靠 `SET LOCAL ROLE app_rls` 强制；应用侧大量 `SessionLocal` 用例绕过 RLS）；应用层字段级加密未做（依赖边缘 TLS，compose 仅 HTTP）；无验证码/WAF/2FA/IP 黑名单/外部 KMS 与密钥轮换/依赖与镜像扫描（CI 仅 gitleaks）；`erik_audit_log` DB 权限非仅 INSERT；限流默认 fail-open；SSRF 白名单域名未做；无安全专项 O5 的并发扣费/跨租户 IDOR 全量压测套件。

### 2.15 部署、CI 与架构护栏（F2/F12 + v1.2，已交付）

- **Compose**（`deploy/compose/docker-compose.yml`）：12 服务 `postgres:18`、`pgbouncer`、`rabbitmq:4-management`、`redis:7-alpine`（requirepass + AOF）、`minio`（固定 RELEASE.2025-04-22）、`clamav:1.4_base`、`api`、`worker-orch`、`worker-llm`、`worker-moderation`、`beat`、`nginx:1.30-alpine`；3 网络 edge/app/data（主 compose data 为 internal）；仅 nginx 发布 8080/8090；测试 override 映射到 127.0.0.1；`x-backend-env` 含 v1.2 键。`deploy/scripts/deploy.sh up|down|ps|logs|build|site`。
- **镜像**：`backend/Dockerfile`（python:3.12-slim、uv、非 root uid 1000、ffmpeg + fonts-noto-cjk、`/healthz` healthcheck）。
- **CI（4 jobs）**：
  - `lint`：`uv sync`、`uv lock --check`、ruff、mypy、gitleaks；
  - `unit`：postgres + pgbouncer + redis，`pytest tests/unit`；
  - `integration`：postgres + pgbouncer + rabbitmq + redis + minio + nginx（`--no-deps`），`pytest tests/integration`；
  - `architecture`：postgres + pgbouncer；`lint-imports`；`export_openapi.py` 后 `git diff docs/openapi.json` 必须为空；alembic 单 head 校验；`pytest tests/architecture`。
- **架构护栏**：import-linter 契约（模块模型私有 `ModuleModelsContract`； `providers` 不得导入 `app.modules`；`modules` 不得导入 `boto3/botocore`）；架构测试：RLS 覆盖（每张租户表有 RLS + ORM/DDL 表一致 36/28 + audit 分区不直接授权）、导入边界 7 项、compose 13 项、CI 9 项（含 OpenAPI 确定性、alembic 单头）。
- **已知缺口/风险**：MinIO 官方镜像可达性风险（F4 台账）；gitleaks 许可证/离线镜像待确认；integration 的 nginx `--no-deps` 假设；无前端构建/测试 job；无真实 provider 联网测试；无镜像漏洞扫描/SAST；`uv.lock` 不入库（CI 用 `uv sync` 后 `uv lock --check`，行为需留意）。

### 2.16 静态官网与发布影片（已交付）

- **静态官网**：仅 `dev` 分支 `site/`（`README.md` 自述：中英文 14 页、独立语言图片、three.js、客户端搜索、灯箱/打赏弹框、404、SEO；`deploy/site/Dockerfile` + nginx 子路径 `/ai-short-drama/` 托管；已同步 v1.2.0——**本次未逐页复核内容**）；`feat/v1.2`（以及 main）不含 `site/`。
- **发布影片**：`docs/media/cinetic/`（Cinetic Studio 方案 A：21.5s、1920×1080、30fps、代码渲染 + 原创配乐，含 `film.py/timeline.py/art.py/audio.py`、`out/` 成片与 README 重建说明）。
- **品牌资产**：`assets/pet/` 项目宠物「小剧灵」7 形态；中英文 README 互链；Apache-2.0。
- **缺口**：官网与后端功能/OpenAPI 无自动同步校验；站点仅 dev 分支无 CI 部署验证。

---

## 3. 数据模型深拆

### 3.1 36 张逻辑表分组（来源：`0001_baseline.py` SCHEMA_SQL）

| 分组 | 表 | 数量 |
|---|---|---|
| 租户/账号/计费基础 | `erik_plan`、`erik_tenant`、`erik_app_user`、`erik_user_session`、`erik_auth_token`、`erik_tenant_member`、`erik_tenant_invite`、`erik_subscription`、`erik_billing_account`、`erik_quota_usage` | 10 |
| 项目/资产/分镜结构 | `erik_project`、`erik_project_member`、`erik_asset`、`erik_asset_version`、`erik_asset_consent`、`erik_episode`、`erik_scene`、`erik_shot`、`erik_shot_version`、`erik_shot_comment`、`erik_shot_dialogue` | 11 |
| 上传/生成/审核/渲染/通知 | `erik_upload`、`erik_generation_task`、`erik_generation_attempt`、`erik_moderation_record`、`erik_review`、`erik_render_job`、`erik_notification` | 7 |
| 账本/审计 | `erik_credit_ledger`、`erik_credit_hold`、`erik_audit_log`（+ 分区 `erik_audit_log_2026_12`、`erik_audit_log_default`） | 3 (+2) |
| 模型网关 | `erik_provider`、`erik_provider_model`、`erik_provider_credential`、`erik_model_route`、`erik_model_price` | 5 |
| **合计** |  | **36 逻辑表 + 2 分区** |

### 3.2 关键关系与约束

- 主键 `uuid` 默认 `uuidv7()`（`erik_credit_ledger.id` 为 bigserial）；金额 `erik_credit_ledger.amount / balance_after` 与 `erik_generation_task.cost_credits` 为 `numeric(14,2)`，成本 `cost_amount / unit_price / credit_rate` 为 `numeric(18,6)`，`erik_quota_usage.used` 为 `numeric(14,2)`（上限约 931 GiB）。
- 关系主干：`erik_tenant 1-N`（成员/项目/资产/任务/账本…）；`erik_project → erik_episode → erik_scene → erik_shot → erik_shot_dialogue`（`erik_shot` 同时冗余 `project_id/episode_id`）；`erik_shot → erik_shot_version`（快照，未写入）；`erik_provider → erik_provider_model → erik_model_price / erik_model_route`；`erik_generation_task → erik_generation_attempt`、`erik_credit_ledger/erik_credit_hold.task_id`；`erik_moderation_record.target_type+target_id` 多态；`erik_audit_log` 月度 RANGE 分区；`erik_provider_credential.tenant_id` 可空（平台）。
- 外键策略：租户级 `ondelete CASCADE`；项目/剧集/镜头引用在账本/审核中多为 `SET NULL`；`erik_shot_dialogue`、版本等随父删除。`erik_tenant.settings`、`erik_plan.features/limits`、`erik_episode.structured_script`、`erik_shot.continuity_anchor`、`erik_generation_task.input_snapshot/params/output` 等为 JSONB。
- 9 个唯一索引（全部部分唯一除 2 个外）：`subscription_one_active_idx(tenant_id) where status in('trialing','active')`；`episode_project_order_uq(project_id,order_no) where deleted_at is null`；`scene_episode_order_uq(episode_id,order_no) where deleted_at is null`；`shot_dialogue_order_uq(shot_id,order_no)`；`generation_task_idem_idx(tenant_id,idempotency_key) where idempotency_key is not null`；`generation_task_one_active_uq(shot_id,kind) where status in('queued','running') and shot_id is not null`；`generation_attempt_job_uq(provider_job_id)`；`credit_ledger_task_consume_uq(task_id) where kind='consume'`；`credit_hold_task_held_uq(task_id) where status='held'`；另有 `erik_provider_model(provider_id,model_key)` 与 `erik_provider.code` 的 UNIQUE 约束（ORM/DDL 约束，不计入部分唯一索引）。
- **注意**：`erik_shot` 没有 `(scene_id, order_no)` 唯一索引（仅应用层查重 + `_relink_scene`）；`scene/shot` 的 `prev/next` 指针由 service 维护，无 FK 约束（由迁移中的列定义与 service 代码推知）。

### 3.3 RLS 覆盖

- **受 RLS 保护（28 表，策略名均为 `tenant_isolation`，ENABLE + FORCE）**：`erik_tenant_member、erik_tenant_invite、erik_subscription、erik_billing_account、erik_quota_usage、erik_project、erik_project_member、erik_asset、erik_asset_version、erik_asset_consent、erik_episode、erik_scene、erik_shot、erik_shot_version、erik_shot_comment、erik_shot_dialogue、erik_upload、erik_generation_task、erik_generation_attempt、erik_moderation_record、erik_review、erik_render_job、erik_notification、erik_credit_ledger、erik_credit_hold、erik_audit_log、erik_model_route、erik_provider_credential`。
  - 谓词：26 表 `tenant_id = app_tenant_id()`；`erik_project_member` 用 `exists(select 1 from erik_project p where p.id=erik_project_member.project_id and p.tenant_id=app_tenant_id())`；`erik_model_route`/`erik_provider_credential` 用 `tenant_id is null or tenant_id = app_tenant_id()`（平台共享行可见、租户行隔离）。
  - 运行时：`with_tenant(tenant_id)` 在事务内先 `SET LOCAL ROLE app_rls` 再 `set_config('app.tenant_id', tid, true)`；`app_rls` 被授予 36 张逻辑表 DML、序列 USAGE 与 `app_tenant_id()` EXECUTE；**`erik_audit_log` 分区不授权**（防绕父表 RLS）。
- **无 RLS（8 表）**：`erik_plan、erik_tenant、erik_app_user、erik_user_session、erik_auth_token、erik_provider、erik_provider_model、erik_model_price`（全局目录或按 user/租户成员关系在应用层约束）。`erik_project_member` 无 `tenant_id` 列但受 RLS。
- **风险**：`DATABASE_URL` 运行角色为 superuser `app`（绕过 RLS 的能力存在）；任一遗漏 `with_tenant` 的查询（如 worker `_task_tenant`、管理后台 `SessionLocal` 直连）不受 RLS 约束，只能依赖代码正确性。

### 3.4 软删字段

- 仅 5 表有 `deleted_at`：`erik_project、erik_asset、erik_episode、erik_scene、erik_shot`；`episode/scene` 的序号唯一索引带 `where deleted_at is null`；`erik_project_member、erik_upload、erik_moderation_record、erik_generation_task` 等无软删。
- 软删语义：查询按 id 取已删行返回 404；`/trash` 汇总 4 类（project/episode/scene/shot）；恢复需父链存活（scene 恢复还要序号空闲）。无统一自动清理任务。

### 3.5 迁移版本

| 版本 | 内容 |
|---|---|
| `0001_baseline` | 全部 36 表 + 2 个 audit 分区、44 索引（含 9 唯一）、4 条 `erik_plan` seed、`app_tenant_id()` 与 28 条 RLS 策略、`app_rls` 角色与授权（不设 DEFAULT PRIVILEGES，要求后续迁移显式 GRANT） |
| `0002_invite_lookup_fn` | `lookup_invite_by_hash(p_token_hash text)`：STABLE SECURITY DEFINER，`SET search_path=pg_catalog, public`，REVOKE PUBLIC / GRANT EXECUTE TO `app_rls`（支持接受邀请时跨 RLS 的 token 查询） |

- 后续迁移注意：新增租户表必须显式 `GRANT` 给 `app_rls` 且不得直接授权 audit 分区（基线注释明确）。

### 3.6 有业务写路径 vs 仅建表

| 类别 | 表 |
|---|---|
| **有业务写路径（26）** | `erik_tenant`、`erik_app_user`、`erik_user_session`、`erik_auth_token`、`erik_tenant_member`、`erik_tenant_invite`、`erik_billing_account`（注册创建、`consume_direct` 更新）、`erik_quota_usage`（storage_bytes upsert）、`erik_project`、`erik_project_member`、`erik_episode`、`erik_scene`、`erik_shot`、`erik_shot_dialogue`、`erik_upload`、`erik_generation_task`、`erik_generation_attempt`、`erik_moderation_record`、`erik_credit_ledger`、`erik_audit_log`、`erik_provider`、`erik_provider_model`、`erik_provider_credential`、`erik_model_route`、`erik_model_price`、`erik_plan`（仅基线 seed，无管理员写端点） |
| **仅建表/只读（10）** | `erik_subscription`（未写入）、`erik_asset`、`erik_asset_version`、`erik_asset_consent`、`erik_shot_version`、`erik_shot_comment`、`erik_review`、`erik_render_job`、`erik_notification`、`erik_credit_hold`（仅被 `available_credits` 读取，无写入路径） |

> 注：`erik_plan` 计入有写路径仅指 seed；`erik_quota_usage` 目前只写 `storage_bytes` 指标；`erik_credit_hold` 无 hold 创建路径（G1）。

---

## 4. 未交付 / 半交付功能清单与差距分析（对照 dev 规划）

> 分类：**P0** = 阻断 MVP 端到端闭环（W1–W9 验收：30 镜头单集跑通至导出）或强制合规；**P1** = MVP 上线必需的运营/安全/正确性加固或已交付能力的半成品缺陷；**P2** = Phase 2/3 规划、优化项与文档漂移。

### 4.1 P0（阻断 MVP 闭环/强制合规）

| 项 | 计划依据 | 当前差距（证据） | 影响 |
|---|---|---|---|
| 媒体网关签约 API（A3） | W3 / A3 | nginx `/media/` secure_link + `:8090` 已就绪，但应用无签发签名媒体 URL 的接口 | 媒体无法安全下发，资产/生成产物不可见 |
| 资产库与授权（A4–A6） | W3 / A4–A6 | 11 张结构表中 `erik_asset/erik_asset_version/erik_asset_consent` 仅建表；上传产物不与 asset 关联；引用保护/绑定校验/授权门禁缺失 | 一致性四层无落地，授权合规缺失 |
| 派生媒体与搜索引用（A7–A8） | W3 / A7–A8 | 无 `media.derive` 任务、无缩略图/poster/preview、无搜索/引用保护 | 预览与列表性能、删除安全无保障 |
| 计费核心（G1） | W5 / G1 | 仅 `consume_direct`；`erik_credit_hold` 无写入；无预扣/结算/释放、项目/剧集/镜头三级预算、每日上限、80%/100% 告警、估费接口 | 并发超扣/预算穿透风险，不可生产计价 |
| 任务/状态机/版本（G2–G3） | W4–W5 | 已有 task/attempt 原语、CAS claim；但 shot 状态机推进、`erik_shot_version` 写入、input_hash 成功复用、stale 结果规则未交付 | 无法安全重跑与版本追溯 |
| 图像/视频/TTS 生成（G4–G6） | W4–W5 | 仅有 mock/default 适配器占位；无 keyframe/video(submit/poll/fetch)/tts 任务、无产物入库、无审核门禁于生成链路 | 核心生成闭环缺失（M2/M3） |
| 生成端点/重跑/批量/SSE（G7–G8） | W4–W7 | 仅剧本结构与分镜两个生成入口；无单镜头生成/重跑/批量重跑端点；`publish_event` 仅 pub/sub 占位，无 SSE ticket/端点 | 无法驱动流水线与前端进度 |
| 存储生命周期与 Preflight 接入（G9–G10） | W5/W7 | 无生命周期清理/孤儿回收；preflight 估算器默认 0 且无模块注册 | 配额失真、preflight 无实际阻断价值 |
| 审片/版本/批注（R1–R3） | W6 | `erik_review/erik_shot_version/erik_shot_comment` 仅建表；无审片队列、通过/驳回/需修改（reason_code/back_to）、版本恢复与批注 API | 人工审核点（产品核心能力）缺失 |
| 连续性校验与字幕（R4–R5） | W6 | 无规则版连续性校验、无字幕生成/SRT | 一致性校验与字幕交付缺失 |
| 渲染导出与 AI 标识（R6） | W6 | 无 FFmpeg 分阶段渲染/9:16 导出/AI 显式水印+隐式元数据/成片审核 | 无成片交付；AI 标识为强制合规项 |
| 通知（R7） | W6 | `erik_notification` 仅建表；无站内/邮件通知服务；`Mailer` 仅 Console | 审片/失败/预算通知不可用 |
| 生产邮件投递（F8 补全） | F8 | 无 SMTP/第三方邮件适配器与 outbox；ConsoleMailer 记录含 token 链接的 HTML | 验证/重置/邀请在生产不可用且有日志泄密风险 |
| 前端应用（FE1–FE10） | W1–W9（MVP 专业台） | 无 `frontend/` 代码；无 TS client/认证页/分镜表/审片/后台 UI | 产品无可视化界面，MVP 不可交付 |
| 端到端验收（O7） | W9 | 无 E2E 套件 | 无法证明 30 镜头单集跑通 |

### 4.2 P1（上线必需的正确性/安全/运营加固）

| 项 | 计划依据 | 当前差距/缺陷（台账/代码） |
|---|---|---|
| 运营后台 API（O1） | W7 | 无任务重投、审核队列管理（仅最小复核）、模型路由/单价已有、缺熔断开关/审计查询/成本看板/租户用量 |
| 定时任务（O2） | W6–W7 | `beat_schedule={}`；无 stale 任务回收、上传超时回收、软删清理、存储生命周期、审计分区维护 |
| 可观测性（O3） | W9 | 无 structlog JSON/Prometheus/Sentry/OTel；仅标准 logging + request_id |
| 备份恢复（O4） | W8 | `docs/deploy/docker.md §6.6` 有备份命令；自动恢复演练/加密/校验未核实（待核实） |
| 安全专项（O5）与安全债 | W8 | 缺字段加密、2FA、WAF/验证码、IP 黑名单、密钥轮换/外部 KMS、依赖/镜像扫描、DB 非特权运行角色、audit_log 仅 INSERT 权限收口；并发扣费/IDOR 压测套件不足；refresh 并发无 CAS；含 token URL/XFF 历史缺陷已部分修复 |
| 上传半成品缺陷（A1/A2） | W3 | complete 不复核存储配额；被拒/废弃上传不回收 `storage_bytes`；入队失败后停在 scanning；ClamAV 关闭即跳过扫描；`erik_quota_usage` 精度上限；oss 未实测 |
| 分镜/项目半成品缺陷（P1–P7） | W1–W2 | `erik_shot.order_no` 无 DB 唯一；锁定镜头可 reorder；dialogue PUT 不 bump rev；`replace=true` 并发竞争；直接 shot 端点绕开整集配额锁；`list_trash` 无界；删除/恢复权限不对称；项目软删无级联；`If-Match` 非法值返回 422 而非 400/428；幂等重放缺陷；失败重结构化保留旧脚本；preflight 类型/框架未收紧 |
| 认证/租户半成品缺陷（F7–F10） | W1 | 登出只处理主租户；无邮件 outbox（邀请/验证/重置提交后发送）；忘记密码时序；重置不清 change-email token；`PATCH /tenants/current` 整块覆盖 settings；pending 邀请清理缺失；OpenAPI 202/Idempotency-Key 文档缺失 |
| 模型网关缺口 | W4–W5 | 无熔断；`NO_PRICE` 中止整链；参数 schema 不校验 defaults/route；估费忽略 `unit`；目录 N+1；`structured_output` 能力未校验；`base_url` 无域名白名单；无真实非 LLM 适配器 |
| 订阅/支付/套餐 | Phase 1/2 | `erik_subscription` 仅建表；无支付/发票/订阅状态机/credits 结转（计划明确 Phase 2 支付，但订阅生命周期属于 Phase 1 预期需核实） |
| 文档/配置漂移 | — | 表数量/OpenAPI 版本/dev `plan.md` 状态/v1.2.0 tag 已随 v1.2.0 发布修正；`.env.example` 仍缺 v1.2 新增键（`CREDENTIAL_ENC_KEY`、`API_RATE_LIMIT_*`、`CLAMAV_*`、`S3_*` 等，历史报告提到缺失/编辑受限）待补 |

### 4.3 P2（非 MVP / 优化 / 文档与后续阶段）

- **Phase 2/3 规划项（按计划明确不做于 MVP）**：模板化 motion 渲染、多候选抽卡、外部审片链接、Lip-sync、BGM 库、帧级批注、资产自动匹配、CSV/Excel 导入导出、2FA/手机号登录、运营后台完善、Webhook、项目复制/导出、SSO/OIDC/SCIM、开放 API、私有化部署包、数据保留策略、SLA 监控、支付/结算对接等（dev `docs/plan.md §9`）。
- **性能/工程优化**：模型目录 N+1 与 seed 缓存 TTL；`text_call` 预检只看首候选；`SafeHttpClient` 连接池（M1）；目录/路由缓存预热；上传 `complete` 期间远程 head 的锁持有时间。
- **文档与发布**：补建 `v1.2.0` tag；同步 dev `plan.md` 交付状态；修正表数量表述/OpenAPI 版本；静态官网与文档同步校验；发布影片维护。
- **产品化**：官网（仅 dev 分支）、宠物/品牌资产无功能影响。

---

## 5. 质量现状

### 5.1 测试分层（`pytest --collect-only` 实测 452 条）

| 层 | 数量 | 文件数 | 覆盖重点（从测试文件/任务报告核实） |
|---|---|---|---|
| Unit | 222 | 17（含 1 支撑文件） | 安全（JWT/口令/token）、KMS、SSRF/`SafeHttpClient`、存储与预签名、文件魔数/去 EXIF/ClamAV 解析、cache（抖动/singleflight/负缓存）、限流中间件（IP/租户/XFF/安全头）、生产配置校验、Entitlements、params_merge、适配器注册表、OpenAI/Anthropic/Gemini 适配器（mock transport）、API 约定、健康检查 |
| Integration | 199 | 40 | 认证/邮箱/改邮箱/会话、限流、租户/邀请/RBAC/Entitlements、项目/成员/回收站、剧集/剧本/结构化/确认、场景/镜头/乐观锁/排序/批量/对白/分镜生成/Preflight、上传预签名/完成/扫描（ClamAV/EXIF/审核）、模型管理/路由/价格/凭据/BYOK/目录/探测、审核队列、队列/事件、迁移与 RLS 行为 |
| Architecture | 31 | 4 | RLS 覆盖 + ORM/DDL 一致性（2）、导入边界/import-linter 契约（7）、Compose 结构（13）、CI 工作流与 OpenAPI 确定性/alembic 单头（9） |
| 合计 | **452** |  |  |

### 5.2 关键边界与静态检查

- **已进 CI 的静态/架构门禁**：ruff、mypy、`uv lock --check`、gitleaks、import-linter、`export_openapi.py` 后 OpenAPI 快照零 diff、alembic 单 head、架构测试 31 条（RLS 覆盖、模块边界、Compose 服务/网络/端口、CI 内容）。
- **关键边界测试**：RLS 表覆盖与 ORM/DDL 表集合一致；跨租户 404；refresh 轮换/重用撤销；auth_version 即时失效；邮箱双验证；邀请 token 哈希/一次性；乐观锁 428/409；乐观锁与锁定；批量原子性；配额（剧本字符/镜头数/上传大小/存储）；幂等 key 哈希；审计 meta 拒绝敏感内容；XFF 只信可信代理；SSRF 解析后全 IP 校验 + IP 固定；上传魔数/EXIF/ClamAV 故障 fail-closed；缓存失败回退。
- **已知告警/噪声**：`PytestAssertRewriteWarning`（`llm_adapter_test_support.py` 位于 tests/unit 并被收集）、Starlette/httpx `DeprecationWarning`（上报 F1 遗留）；v1.2 各阶段报告显示过短暂 OpenAPI 预期差异（最终由 `6940881` 同步）。

### 5.3 技术债聚合（来自 `progress.md` 与代码核查）

| 类别 | 已记录问题（摘要） |
|---|---|
| 数据库/RLS | 运行角色 superuser `app`（RLS 依赖 `SET LOCAL ROLE`）；worker `_task_tenant` 与管理后台 `SessionLocal` 绕过 RLS；未来迁移须显式 GRANT `app_rls`；audit 分区不授权但父表授权含 UPDATE/DELETE（与「仅 INSERT」不符）；`erik_quota_usage numeric(14,2)` 精度上限；软删仅 5 表 |
| 认证/邮件 | refresh 并发无 CAS；登出仅主租户；邮件提交后发送/无 outbox；ConsoleMailer 记录 token 链接；忘记密码时序差异；重置不清 change-email token；邀请邮件失败与 pending 清理；`PATCH settings` 整块覆盖 |
| 项目/分镜/剧本 | `list_trash` 无界；删/恢复权限不对称 + 无级联；`If-Match` 非法返回 422；锁定的镜头可 reorder；`erik_shot.order_no` 无唯一索引；dialogue PUT 不 bump rev；事件仅 pub/sub；`request_structure` 中途 commit；幂等重放缺陷；重结构化失败保留旧 `structured_script`；`character_names` 未持久化；`replace` 并发竞争；直接 shot 端点绕配额锁；OpenAPI 202 缺失；preflight 估算默认 0/类型松散 |
| 模型/计费 | `NO_PRICE` 中止整链；参数只校验原始请求；估费忽略 `unit`；`build_adapter` 异常未归类；并发 consume 预检与实扣竞态（实扣已重锁）；catalog N+1；seed 缓存 TTL；`structured_output` 未校验；无熔断/缓存复用/stale 处理；`text_call` 预检只看首候选 |
| 上传/存储 | 配额仅 presign 检查；complete 行锁内远程 head；入队失败停在 scanning；被拒上传不回收配额；ClamAV 关闭即跳过扫描；oss 未实测；上传经 nginx 未端到端联调；用途白名单重复维护；`PURPOSE_MEDIA_TYPES`/guard 私函数耦合 |
| 安全/运维 | 运行库 superuser、HTTP-only、字段加密/2FA/WAF/密钥轮换缺失；限流默认 fail-open；审计 DB 权限；备份恢复演练未核实；可观测性缺失；前端缺失 |
| CI/部署 | MinIO 镜像可达性；gitleaks 许可证；nginx `--no-deps` 假设；无前端 job；`uv.lock` 不入库；`.env.example` 仍缺 v1.2 新增键（待补） |

---

## 6. 深拆结论

1. **底座可信、闭环未成**：项目交付的是一套质量较高的「后端生产内核 + 单条文本链路」——认证/会话、租户/RBAC/Entitlements、RLS、审计/软删、上传扫描、模型网关与 CI 架构护栏均有代码、迁移、测试与台账支撑（27/67 任务，452 条测试，98 个 API 操作）。但按 67 项任务计划衡量，MVP 端到端（资产→关键帧→视频→TTS→审片→渲染导出→前端专业台）尚未闭环，剩余 40 项集中在 P0 生成/审片/渲染与前端；`docs/features.md` 的「已交付」仅对底座与模型网关成立，业务域多为「部分交付/规划」。
2. **架构约束是可执行、可验证的**：模块化单体 + RLS（28 表 FORCE，`with_tenant` 强制切换 `app_rls`）+ DB 驱动模型路由/快照/幂等 + 乐观锁 + 同事务审计 + 审计 meta 卫生 + CI 护栏（RLS 覆盖、导入边界、Compose、OpenAPI 零 diff、alembic 单头）形成了一套自洽的内核；这也让后续补齐 A3–A8/G1–G10/R1–R7 有稳定接口（`RouteCandidate`、`create_task`、`run_text_task`、`consume_direct`、`guard_text/media`、`register_check`、`publish_event` 等）。
3. **计费与任务最关键的「账务安全」尚缺**：当前只有 LLM 直接扣费（`consume_direct`，行锁 + 可用余额 = 余额 − held + 唯一消费索引），而 `erik_credit_hold` 预扣/结算/释放、三级预算、每日上限、告警、状态机/版本快照、`input_hash` 复用、stale 结果与 SSE 均在 G1–G8；在这些落地前，系统可以演示与压测文本链路，但不具备生产计价与并发扣费保障。
4. **真正需要优先收口的不是新功能而是边界语义债**：并发与幂等（`replace=true`、整集配额锁被直连 shot 端点绕开、refresh 并发、consume 预检）、租户上下文（worker `_task_tenant`/管理后台 `SessionLocal` 依赖 superuser 绕过 RLS）、审计只追加的 DB 授权与文档不一致、邮件无 outbox、存储配额只查 presign 且不回收、`erik_shot.order_no` 无 DB 唯一约束——这些都会在 P0 功能落地时被放大，应在 G/A/R 实施前按 P1 清理。
5. **上线视角的 P0 还包括合规与运行前置**：AI 显式水印/隐式元数据（R6）、授权校验（A5）、生产邮件投递（SMTP/outbox）、TLS 终止与非特权 DB 角色、2FA/WAF/字段加密、可观测性与备份恢复演练均未交付；当前状态适合作为「开发/验证基线（v1.2.0 已发布 tag）」，不宜直接对外作为生产服务。文档漂移（表数量表述、OpenAPI 版本、plan 状态、v1.2 tag）已随 v1.2.0 修正。

---

*核实范围说明：本拆解基于 2026-12-26 工作区快照（初稿 HEAD `6940881`，v1.2.0 发布后于 `22526fd` 校对发布状态口径）；`feature` 状态以代码+测试+迁移为准，规划文档仅用于差距对照。未逐页复核 `dev` 分支 `site/` 内容、O4 备份恢复演练、`.env.example` 当前键集合与真实供应商联网行为，相关处已标注「待核实」。*
