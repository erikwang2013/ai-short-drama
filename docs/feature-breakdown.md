# AI 短剧生产系统 · 功能深拆（Feature Breakdown）

> 仓库：`/home/wwwroot/open-project/ai-short-drama`（当前发布基线：`main` / tag `v1.3.7`，2026-12-28；后端业务代码在 v1.3.1 功能基线 `5b62f08` 上叠加 v1.3.4 安全与就绪加固、v1.3.5 账号恢复 / SMTP / 可复现构建加固、v1.3.6 大数据分析链路规划（文档发布）与 v1.3.7 安全 / 计费 / 可靠性 / 运维加固，v1.3.2 为一键安装与文档 / 静态站点更新，v1.3.3 为安装链路与 CI 修复）
> 编制日期：2026-12-28 ｜ 方法：只读核查代码/迁移/测试/OpenAPI/Compose/CI/dev 分支规划文档；所有数字均给出核查口径。
> 说明：本文件随 v1.3.7 同步更新（后端代码与数据指标沿用 v1.3.1 核对结果）；开发任务规划见 [development-plan.md](development-plan.md)（125 项任务，v1.4–v1.6；v1.6 主线 102 项 + 23 项 Phase 2/3 backlog；候选池已冻结）。
> 更新（2026-12-28，v1.3.7）：安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变。
> 更新（2026-12-28，v1.3.6）：文档 / 规划发布——新增大数据分析链路实施计划（Flink 直写 Doris `doris_direct` / Flink + Paimon + Doris `lakehouse`，三层默认关闭，13 项 / ≈14.5 人日，P2 backlog，扩展 T9；见 [实施计划](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)），同步架构 §10/§12、开发规划 T9、README/docs 与静态站点；无后端代码 / 迁移 / API 契约 / Compose 变更，OpenAPI 仅 `info.version` 更新为 1.3.6（91 paths / 120 operations 不变）；测试口径沿用 v1.3.5。
> 更新（2026-12-27，v1.3.5）：已有未验证管理员验证恢复接口（`POST /api/v1/auth/verify-email/bootstrap`、`X-Admin-Bootstrap-Token`、`auth.admin_bootstrap_verified` 审计）、可选 `SMTP_*` 邮件适配器、`/readyz` 失败日志与数据库 3 秒连接超时、`backend/uv.lock` 入库与 `uv sync --frozen`、Dockerfile/Compose 健康检查口径与引导令牌作用域修正、静态站点 CSP / ARIA / 背景 inert / 53 项 `check_ui.py`；OpenAPI 91 paths / 120 operations；单元 + 架构测试 448 passed、集成 353 passed。
> 更新（2026-12-27，v1.3.4）：安全与就绪加固（管理员注册令牌与邮箱验证、`TRUSTED_PROXIES` 默认、nginx `X-Forwarded-For` 覆写、`/readyz` DB 就绪检查与健康检查联动）、CI 集成任务启动顺序、文档修正与静态站点 axe-core WCAG A/AA 审计 / `check_ui.py` 检查；单元 + 架构测试 445 passed、集成 352 passed。
> 更新（2026-12-27，v1.3.3）：修复一键安装运行链路（ClamAV 加入 `app` 网络更新病毒库并修正健康检查路径、PgBouncer `LISTEN_PORT=6432`、nginx `/api/` 反向代理）、CI 改为仅手动触发并新增架构回归测试；真实一键安装验证通过（14 服务健康、迁移 0006、存储桶与模型种子、注册 / 登录 / 管理端接口）。
> 更新（2026-12-27，v1.3.2）：新增一键安装脚本 `deploy/scripts/install.sh`（随机密钥 `.env`、14 服务 Compose、健康检查、迁移、存储初始化与模型种子）、安装教程与文档 / 静态站点同步；静态站点移除开发规划内容，中英文 12 页聚焦已发布能力与版本记录。
> 更新（2026-12-26，v1.3.1）：新增 `erik_feature_switch`（迁移 `0006_feature_switches`，逻辑表 37→38、RLS 保持 29）与 8 项平台级业务关停开关；此前 v1.3.0 新增单源视频导出（20 平台预设、1080p–8K、7 比例、fps/帧区间、文字烧录）与 ASR 字幕/文字叠加（`erik_video_text_overlay`）；v1.2.1 修复全部 P1 缺陷、统一 `erik_` 表前缀并交付 G1 计费核心。

---

## 1. 项目定位与当前版本状态

### 1.1 定位

- **产品定位**：AI 短剧「生产状态管理系统」——以结构化镜头（Shot）为核心聚合根，数据驱动生成（剧本结构化 → 分镜 → 关键帧/视频/配音 → 审片 → 渲染导出），资产库保障跨镜头一致性，状态机 + 任务队列保障可重跑，多租户/计费/审计支撑 MCN 与团队协作。
- **模式**：一套内核三种皮肤——`erik_tenant.type = personal | team | enterprise`，差异由 `erik_plan.features/limits` + `erik_tenant.settings` + 前端皮肤决定；不另起系统。MVP 主皮肤为 team（MCN 专业台）。
- **形态**：模块化单体后端（FastAPI / Pydantic v2 / SQLAlchemy 2 sync / psycopg3 / Alembic / PostgreSQL 18 / RabbitMQ+Celery / Redis / S3 兼容存储 / nginx 媒体网关）。**当前仓库仍没有前端应用代码**（`frontend/` 不存在；`docs/architecture.md §9` 标注规划中）。
- **不变原则**：生成/审核/成本挂在 shot；每步输入输出落库、幂等、可单镜头重跑；人工审核点是产品能力；一致性四层（资产绑定→参考图→轴线/站位→生成后校验）；合规（审核门禁/AI 标识/授权留痕）与安全（租户隔离/最小权限/上传校验/服务端计费）为默认值。

### 1.2 版本与 git 状态（2026-12-27 实测）

| 项 | 状态 |
|---|---|
| 分支 / HEAD | `main` / tag `v1.3.7`（v1.3.1 功能基线 `5b62f08` + v1.3.4 安全与就绪加固 + v1.3.5 账号恢复 / SMTP / 可复现构建 + v1.3.6 大数据分析链路规划文档 + v1.3.7 安全 / 计费 / 可靠性 / 运维加固）；`dev` 同步文档与静态站点 |
| 版本口径 | README/docs/OpenAPI 标称 **v1.3.7**；tag `v1.3.7` 已推送，GitHub Release 已发布 |
| 已发布版本 | v1.1.0（后端内核 F1–F12/M1–M6/P1–P7/A1–A2）→ v1.2.0（安全/缓存/双存储/LLM 适配/SVG）→ v1.2.1（P1 修复/`erik_` 前缀/G1 计费核心）→ v1.3.0（视频导出/语音字幕）→ v1.3.1（业务关停开关）→ v1.3.2（一键安装、文档与静态站点更新）→ v1.3.3（安装链路与 CI 修复）→ v1.3.4（安全、就绪检查与站点无障碍）→ v1.3.5（账号恢复、SMTP 与可复现构建）→ v1.3.6（大数据分析链路规划，默认关闭，文档发布）→ v1.3.7（安全 / 计费 / 可靠性 / 运维加固） |
| 工作区 | 仅 `.gitignore` 修改及工具目录未跟踪（`.agents/` `.claude-flow/` `.claude/` `.mcp.json` `.swarm/` `AGENTS.md` `CLAUDE.md` `backend/.claude-flow/` `ruvector.db`）；业务改动均已提交 |
| 任务进度 | 原 67 项已交付 F1–F12(12)、M1–M6(6)、P1–P7(7)、A1–A2(2)、G1(1)、R5a 与 S5 基本完成（v1.3.0/v1.3.1 计划外增量另计）；当前剩余计划 **125 项**（第一轮 10 + 第二轮 11 + 第三轮 14 + 第四轮 8 + 第五轮 10 + 第六轮 X3，另有 R14 前移；其中 23 项 P2 为 Phase 2/3 backlog，见 development-plan.md §3；候选池冻结） |
| 规划外增量 | v1.2.x 加固/双存储/LLM 适配、v1.3.0 单源视频导出与 ASR 字幕/文字叠加、v1.3.1 8 项关停开关、v1.3.2 一键安装与站点更新、v1.3.3 安装链路与 CI 修复、v1.3.4 安全 / 就绪 / 站点无障碍加固、v1.3.5 账号恢复 / SMTP / 可复现构建加固、v1.3.6 大数据分析链路规划（文档发布）、v1.3.7 安全 / 计费 / 可靠性 / 运维加固 |

### 1.3 已核实数量指标

| 指标 | 数值 | 核实方式 |
|---|---|---|
| 后端源码 | 139 个 `.py`，21,432 行（含空行） | `find backend/app -name '*.py'` + `cat \| wc -l` |
| API 路径 / 操作 | 91 paths / **120 operations** | `docs/openapi.json`（info.version `1.3.7`） |
| 数据表 | **38 逻辑表** + 2 个 audit 分区（共 40 条 `create table`） | 迁移 0001–0006 与 `docs/schema.sql` |
| RLS | **29** 张表 × 29 条 `tenant_isolation` 策略（ENABLE + FORCE） | 架构测试 `test_rls_coverage.py` |
| 迁移 | 6 个版本：`0001_baseline` → `0002_invite_lookup_fn` → `0003_fix_hardening` → `0004_prefix_erik` → `0005_video_export_captions` → `0006_feature_switches` | `backend/alembic/versions/` |
| Celery | 9 个队列；7 个任务模块（`poc`/`script`/`storyboard`/`upload_scan`/`upload_cleanup`/`captions`/`render`）；`beat_schedule` 含 `upload-cleanup-pending`（1800s） | `app/workers/celery_app.py` |
| Compose | 14 服务（含 `worker-audio`、`worker-render -c 1`）；3 网络（edge/app/data） | `deploy/compose/docker-compose.yml` |
| CI | 5 个 job：lint / unit / integration / architecture / site（push / PR / workflow_dispatch） | `.github/workflows/ci.yml` |
| 测试 | 收集 **827** 条；v1.3.7 发布时 unit+architecture 464 passed、integration 363 passed（v1.3.5 发布时 448 + 353；v1.3.4 发布时 445 + 352；v1.3.1 发布时 440 + 350） | `pytest --collect-only`；发布记录 |
| 前端 | 0 代码；静态官网位于 `site/`（12 页中英文，聚焦已发布能力与版本记录，已同步 v1.3.7） | 仓库根目录 `site/` |
| 软删表 | 5 张：`erik_project`、`erik_asset`、`erik_episode`、`erik_scene`、`erik_shot` | 迁移与 ORM |

---

## 2. 功能全景与深拆

> 约定：每域给「交付状态 → 核心能力 → 数据/API/任务 → 缺口」。除非另注，「已交付」= 代码+迁移+集成/单元测试已在仓；缺口对应 [development-plan.md](development-plan.md) 任务编号。

### 2.1 认证、账号与会话（F7/F8，已交付；v1.2.1 修复）

- **能力**：邮箱+密码注册/登录/刷新/登出/会话列表与撤销；邮箱验证、重发验证、找回/重置密码、改密、改邮箱双验证；Argon2id、未知邮箱 dummy 校验对齐时序、登录失败限流与渐进延迟；JWT access 15min + refresh 30d 轮换与重用检测；改密/重置/成员变更后 `auth_version` 即时失效；refresh 并发 CAS、跨租户登出、重置作废 change-email token、ConsoleMailer body 脱敏已在 v1.2.1 修复；管理员白名单邮箱注册/恢复支持 `X-Admin-Bootstrap-Token` 且管理端要求邮箱已验证。
- **数据/API**：`erik_app_user`、`erik_user_session`、`erik_auth_token`（无 RLS，按 user 维度）；11 个 auth 操作 + `/me`。
- **缺口**：**已提供可选 `SMTP_*` 适配器与 `ConsoleMailer` 兜底，但无 outbox/失败重试与真实邮件通道验证**（S4 剩余）；无 2FA（S3）、无验证码/IP 风控（S2）、无字段级加密/KMS 轮换（S1）；`/me` 未返回 `is_platform_admin`（FE10b）；无设备指纹/风控（Phase 2）。refresh Cookie+CSRF 改造随 FE2。

### 2.2 租户、成员、邀请、RBAC、Entitlements（F9，已交付；v1.2.1 修复）

- **能力**：多租户；`personal/team/enterprise` 类型；owner/admin/producer/editor/reviewer/viewer 角色 + 项目角色；Entitlements（plan + tenant.settings 白名单覆盖，Redis 60s 缓存 + TTL 抖动/singleflight/负缓存 + 版本键失效）；邀请 7 天 TTL、单次哈希、限流、supersede 旧邀请、发送失败补偿删除；成员移除失效 pending invite；settings 深合并（v1.2.1）；平台管理员由 `PLATFORM_ADMIN_EMAILS` 判定。
- **API**：租户/成员/邀请/路由/凭据/plans 等；`GET /api/v1/system/switches`（v1.3.1）。
- **缺口**：`erik_subscription` 无写入、`erik_plan` 仅 4 条 seed、无套餐 CRUD/周期滚动/月度 credits 发放（B1）；无支付/发票（B2）；无 SSO/SCIM（Phase 3）、无企业多级审批；平台管理员 2FA/break-glass 审计（S3/O1a）。

### 2.3 项目、剧集、剧本、分镜（P1–P7，已交付；v1.2.1 修复）

- **能力**：项目/成员/预算/回收站恢复；剧集 CRUD 与 `order_no` 唯一；剧本导入字符上限与审核；LLM 结构化（`script.structure_episode`）与人工编辑/确认生成场景；场景/镜头 CRUD、乐观锁 `If-Match`（v1.2.1 非法返回 400）、锁定/复制/排序/批量更新、锁定不可重排、对白行 PUT bump rev、`order_no` 唯一索引、`replace` 并发保护、直连镜头配额锁；分镜生成（场景/整集 fan-out、`replace`、审核门禁）与 Preflight 框架。
- **数据/API**：`erik_project/episode/scene/shot/shot_dialogue`（软删 + RLS）；`erik_shot_comment/shot_version/review` 仅建表（R3/G3/R1）。
- **缺口**：**资产绑定 A6 未做**（`status` 无法推进到 `assets_bound`）；无状态机/版本/stale（G3）；无关键帧/视频/配音生成（G4–G6）；无生成端点/重跑/批量（G7）；preflight 无检查与估费注册（G10）；无连续性规则（R4）；无审片/版本/批注（R1–R3）；**前端全部缺失**（FE1–FE11）。

### 2.4 上传、对象存储与媒体网关（A1–A2 + v1.2/v1.3.0，已交付；A3/A4–A8 未交付）

- **能力**：`POST /uploads/presign`（类型/大小/存储配额、POST policy 或 PUT）；`POST /uploads/{id}/complete`（行锁、head 大小校验、v1.2.1 配额复核/拒绝回收/入队补偿/类型纠正重命名）；`upload.scan`（魔数、ClamAV 可配、40MP、去 EXIF、媒体审核、拒绝原因）；`purpose` 支持 `asset_ref/license_doc/cover/other/video`（v1.3.0）；MinIO 或 `erikwang2013/oss` 双存储（path-style SigV4）；nginx `:8080` `/media/` secure_link 媒体网关 + `:8090` S3 上传代理；`init_storage.py`。
- **数据/API**：`erik_upload`、`erik_quota_usage`、`erik_moderation_record`；3 个 uploads 端点 + 审核队列/复核。
- **缺口**：**无 A3 媒体签名 API**（导出下载目前 302 到 S3 预签名，未走 `/media/` 网关）；无 A4 资产 CRUD/版本/引用保护、A5 授权记录、A7 派生媒体（`media.derive` 未实现）、A8 资产搜索；`erik_asset/asset_version/asset_consent` 仅建表；无存储生命周期清理/对账（G9）；oss 实机未验证（T2）；D3 媒体遗留（bucket policy 脚本、nginx bucket 配置、ClamAV 实机、PDF 清洗）。

### 2.5 模型网关（M1–M6 + v1.2 + v1.2.1，已交付；L1–L8 未交付）

- **能力**：DB 驱动 `erik_provider → erik_provider_model → erik_model_route → erik_model_price`；平台/租户 BYOK 凭据 AES-256-GCM（只写不读、last4 掩码）；路由解析/租户覆盖/priority fallback/参数合并白名单/能力校验；`NO_PRICE` 跳过（v1.2.1）；`input_snapshot` 快照；`erik_generation_task`/`attempt` 原语、幂等 key、活跃任务唯一约束、CAS claim；`text_call` 直接扣费（transient fallback ≤2）；管理端 provider/model/price/route/credential API 与 `/preview`、`/test` 探测、`/admin/provider-presets`（10 家国内外预设）；`GET /models/catalog`（N+1 修复）；v1.2.0 接入 OpenAI 兼容/Anthropic/Gemini 文本适配器；**v1.3.0 新增 `asr` kind、`asr_mock`/`asr_openai` 适配器与默认 seed**；v1.3.1 `llm_generation`/`asr_captions` 关停开关守卫。
- **数据/API**：5 张模型表（`erik_provider/provider_model/provider_credential/model_route/model_price`）；admin 19 + 租户路由/凭据端点。
- **缺口**：**真实图像/视频/TTS 适配器只有 mock/default**（L2/L3/L4）；LLM/ASR 无契约 fixture（L1/L5）；无熔断器（O1b）；无成功结果缓存复用/`input_hash` 复用；`base_url` 白名单可选但默认无强制（已实现可配 `PROVIDER_BASE_URL_ALLOWLIST`）；无真实供应商联网验证。

### 2.6 计费与成本（G1，已交付 v1.2.1；接线未完成）

- **能力**：`erik_billing_account` 行锁、`available = balance − held`；`erik_credit_ledger` 只追加 + 唯一消费索引；G1 服务 `create_hold/settle_hold/release_hold`、三级预算（project/episode/shot）、每日上限、80%/100% 告警、`estimate_credits` 单位估费、`budget_remaining`；端点 `GET /billing/summary`、`GET /billing/ledger`、`GET /pricing/estimate`、`GET /projects/{id}/costs`、`GET /usage`；`billing_hold` 关停开关守卫。
- **缺口**：**`create_hold` 无生产调用方（仅测试）**——现有文本生成用 `consume_direct`，v1.3.0 导出/ASR 未接入 hold（G2、G11）；月度 credits 发放、套餐/订阅周期未实现（B1）；支付/发票（B2）；成本看板 UI（FE9）与运营成本 API（O1a）；无扣费对账脚本/并发安全套件（O5a、Px5）。

### 2.7 视频导出、字幕与文字叠加（v1.3.0，已交付单源链路）

- **能力**：源视频上传（`purpose="video"`，mp4/mov/webm）；`GET /render/platforms` 20 个国内外平台预设（国内 10 + 国际 10）；`GET /render/presets` 分辨率（1080p/2k/4k/5k/8k）、7 比例、fps 1–120、`cover/contain`、码率、AI 标识默认；`POST /episodes/{id}/exports`（202）→ `render.export`/`worker-render`（`-c 1`）FFmpeg trim/fps/scale/drawtext/encode/元数据 `comment` → `GET /episodes/{id}/export-jobs`、`GET /render-jobs/{id}`、`GET /render-jobs/{id}/download`（302 预签名）；租约回收、入队补偿、输出存储配额、源时长上限 7200s、`video_export` 开关；`erik_video_text_overlay` CRUD/PATCH（归一化 x/y + 9 anchor 拖拽）；`POST /episodes/{id}/captions/transcribe`（202）→ `captions.transcribe`/`worker-audio`（ffmpeg 抽音频 + ASR）→ 自动生成 `source=asr` overlay；`GET /episodes/{id}/captions/jobs`、`GET /captions/jobs/{task_id}`；`asr_mock`/`asr_openai`；`asr_captions` 开关。
- **数据/API**：`erik_video_text_overlay`（RLS 第 29 表）、`erik_render_job`（复用）；export/captions/overlay 端点。
- **缺口**：**仅单源视频加工，无按分镜 `shot_versions` 合成渲染**（R6a/R6b）；无 SRT 文件导出/导入与字幕轨（R5b）；无 BGM/多轨混音/片头模板（R8）；无平台 OAuth 直传（R9）；导出/ASR 未接入计费（G11）；导出下载未走 `/media/` 网关（A3）；**无前端拖拽编辑器**（FE11）；ASR 多供应商/多语言（L5）。

### 2.8 业务关停开关（v1.3.1，已交付）

- **能力**：`erik_feature_switch` 全局表（无 RLS，`app_rls` 仅 SELECT）；8 键：`registration`、`tenant_creation`、`member_invite`、`file_upload`、`llm_generation`、`asr_captions`、`video_export`、`billing_hold`；`GET/PATCH /api/v1/admin/switches[/{key}]`（平台管理员、审计 `system.switch.update`、未知 key 404）、`GET /api/v1/system/switches`（租户成员布尔状态）；关闭 503 `FEATURE_DISABLED`（`details.switch`）；worker 落 `feature_disabled`；审核/审计/登录/读取不可关闭；租户冻结与 Provider/Model/Route `enabled` 独立。
- **缺口**：无前端管理/提示 UI（FE10c、FE1）；仅平台级全局开关，无按租户开关（后续评估）；开关变更审计可查（O1a）。

### 2.9 生成流水线、审片与渲染（G2–G10、R1–R4、R6–R7，未交付；框架/表已备）

- **现状**：仅剧本结构/分镜两个 LLM 文本任务；关键帧/视频/配音/连续性/审片/版本/通知/多镜头合成均未实现；`erik_shot_version`/`erik_shot_comment`/`erik_review` 仅建表；`core/notify.py` 最小写入；`core/events.py` 仅 Redis pub/sub 占位；Preflight 仅框架；`beat_schedule={}`；`worker-image`/`worker-video`/`worker-check`/`worker-media` 未部署；`create_hold` 未接线。
- **对应任务**：G2–G12、R1–R4、R5b、R6a/R6b、R7、G8、G9、G10、T1、L1–L7。

### 2.10 运营后台、运维与安全（O1–O14、S1–S11、T1–T8，未交付/部分）

- **已交付基础**：4 个 CI job（lint/unit/integration/architecture，含 ruff/mypy/lint-imports/gitleaks/OpenAPI 确定性/alembic 单 head）；Compose 14 服务；nginx 媒体网关与上传代理；RLS + `with_tenant`；审计只追加且 v1.2.1 回收 `app_rls` UPDATE/DELETE；全局限流（IP + 租户 `api_rpm`）、登录/邀请/密码限流；缓存 TTL 抖动/singleflight/负缓存；SSRF 安全 HTTP；凭据加密；生产密钥/`MEDIA_SIGN_SECRET`/ClamAV 校验（启动校验）；8 项关停开关；`/healthz`。
- **缺口**：无运营后台 API/UI（O1a/O1b、FE10a/b/c）；无任务重投/取消/熔断；无定时任务/生命周期/分区维护（O2、G9、O9）；无 `/metrics`、结构化日志、trace、Sentry/OTel（O3；`/readyz` 已提供 DB 检查）；无告警规则/值班/事件响应（O10）；无备份/恢复脚本与演练（O4/T5）；无 HA/DR（T6）；无测试安全套件/E2E（O5a/O5b/O7）；无数据/审计导出（O8）；无 2FA/验证码/字段加密/KMS 轮换/outbox/供应链扫描/渗透预演（S1–S8、S9 服务账号/出站 Webhook）；生产库角色仍 superuser `app`（T4）；Redis 单点（T3）；oss/ClamAV 实机未验（T2）；无性能/SLO 基准（Px5）；无产品分析埋点/模板库（Px8、O11）；`.env.example` 缺 v1.2+ 新键（D5）；前端 0 代码（FE1–FE11、Px7）。

---

## 3. 数据模型（38 逻辑表 + 2 审计分区，29 RLS）

### 3.1 表分组

| 分组 | 表 | 数量 |
|---|---|---|
| 租户/账号/计费基础 | `erik_plan`、`erik_tenant`、`erik_app_user`、`erik_user_session`、`erik_auth_token`、`erik_tenant_member`、`erik_tenant_invite`、`erik_subscription`、`erik_billing_account`、`erik_quota_usage` | 10 |
| 项目/资产/分镜结构 | `erik_project`、`erik_project_member`、`erik_asset`、`erik_asset_version`、`erik_asset_consent`、`erik_episode`、`erik_scene`、`erik_shot`、`erik_shot_version`、`erik_shot_comment`、`erik_shot_dialogue` | 11 |
| 上传/生成/审核/渲染/通知 | `erik_upload`、`erik_generation_task`、`erik_generation_attempt`、`erik_moderation_record`、`erik_review`、`erik_render_job`、`erik_notification`、`erik_video_text_overlay` | 8 |
| 账本/审计 | `erik_credit_ledger`、`erik_credit_hold`、`erik_audit_log`（+ 分区 `erik_audit_log_2026_12`、`erik_audit_log_default`） | 3 (+2) |
| 模型网关 | `erik_provider`、`erik_provider_model`、`erik_provider_credential`、`erik_model_route`、`erik_model_price` | 5 |
| 系统配置 | `erik_feature_switch` | 1 |
| **合计** |  | **38 逻辑表 + 2 分区** |

### 3.2 RLS 覆盖（29 表，策略名均为 `tenant_isolation`，ENABLE + FORCE）

`erik_tenant_member`、`erik_tenant_invite`、`erik_subscription`、`erik_billing_account`、`erik_quota_usage`、`erik_project`、`erik_project_member`、`erik_asset`、`erik_asset_version`、`erik_asset_consent`、`erik_episode`、`erik_scene`、`erik_shot`、`erik_shot_version`、`erik_shot_comment`、`erik_shot_dialogue`、`erik_upload`、`erik_generation_task`、`erik_generation_attempt`、`erik_moderation_record`、`erik_review`、`erik_render_job`、`erik_video_text_overlay`、`erik_notification`、`erik_credit_ledger`、`erik_credit_hold`、`erik_audit_log`、`erik_model_route`、`erik_provider_credential`。

- 无 RLS（9 表）：`erik_plan`、`erik_tenant`、`erik_app_user`、`erik_user_session`、`erik_auth_token`、`erik_provider`、`erik_provider_model`、`erik_model_price`、`erik_feature_switch`（全局配置，`app_rls` 仅 SELECT，平台管理员经 `SessionLocal` 写入）。
- 运行时：`with_tenant(tenant_id)` 在事务内先 `SET LOCAL ROLE app_rls` 再 `set_config('app.tenant_id', tid, true)`；运行库仍为 superuser `app`（T4 待收权）。

### 3.3 迁移链

| 版本 | 内容 |
|---|---|
| `0001_baseline` | 36 表 + 2 audit 分区、索引、4 条 plan seed、`app_tenant_id()`、28 条 RLS 策略、`app_rls` 授权 |
| `0002_invite_lookup_fn` | `lookup_invite_by_hash` SECURITY DEFINER |
| `0003_fix_hardening` | 镜头排序唯一索引、配额精度、审计授权收口（回收 `app_rls` UPDATE/DELETE） |
| `0004_prefix_erik` | 全部表统一 `erik_` 前缀并同步函数/SQL |
| `0005_video_export_captions` | `erik_video_text_overlay`（RLS）、kind 约束加 `asr` |
| `0006_feature_switches` | `erik_feature_switch` 全局配置表（app_rls SELECT） |

### 3.4 写入现状（v1.3.1）

- **有生产写路径**：租户/账号/会员/邀请/账本/项目/剧集/场景/镜头/对白/上传/任务/attempt/审核记录/审计/模型配置/凭据/路由/价格/`erik_quota_usage`（存储）/`erik_render_job`（导出）/`erik_video_text_overlay`/`erik_notification`（G1 最小写入）/`erik_feature_switch`。
- **仍无生产写路径**：`erik_asset`、`erik_asset_version`、`erik_asset_consent`（A4/A5）、`erik_subscription`（B1）、`erik_shot_version`/`erik_shot_comment`（G3/R3）、`erik_review`（R1）、`erik_credit_hold` 仅测试调用（G2/G11 接线）。`erik_plan` 仅 seed（B1 提供 CRUD）。

---

## 4. 未交付 / 半交付功能清单与差距分析

### 4.1 P0（阻断 MVP/可交付闭环）

| 缺口 | 任务 | 现状 |
|---|---|---|
| 媒体网关签约 API 与统一媒体访问 | A3 | `/media/` 网关已有，应用无签发接口；导出下载直达 S3 预签名 |
| 资产库与授权绑定 | A4–A6 | 三表仅建表；无 CRUD/版本/授权/绑定/`transition_shot` |
| 派生媒体/搜索引用 | A7–A8 | 无 `media.derive`、无资产搜索/引用统计 |
| 任务编排/状态机/版本/stale | G2–G3 | 无 orchestrator、任务 API、版本写入、stale 规则；`create_hold` 无调用 |
| 关键帧/视频/配音生成 | G4–G7 | 仅 mock 适配器；无 image/video service、worker、生成端点/重跑/批量 |
| SSE 实时事件 | G8 | 仅 Redis pub/sub 占位 |
| Preflight 实际检查/估算 | G10 | 仅框架，无检查/估算注册 |
| 审片/版本/批注/连续性 | R1–R4 | 表/模块未实现 |
| 多镜头合成渲染 | R6a–R6b | 只有单源视频导出；无分镜合成/混音/成片审核 |
| 通知中心 | R7 | 仅 `core/notify.py` 最小写入，无 API/偏好/邮件 |
| 前端工作台（含导出/字幕编辑器） | FE1–FE11 | `frontend/` 不存在 |
| 运营后台 API/UI | O1a/O1b、FE10a/b/c | 无租户/用量/冻结/break-glass/审计/成本/重投/熔断/开关 UI |
| 安全回归与 E2E | O5a/O5b/O7 | 无 `tests/security`、`tests/e2e` |
| 真实图像/视频适配器 | L2–L3 | 仅 mock/default |
| 真实内容审核适配器 | L6 | 仅 `moderation_mock`，无真实文本/图像/视频审核 provider |
| 大文件分片/断点续传 | A9 | 上传默认 200MB、nginx 512m 上限；8K/长源视频无法上传 |
| Provider 异步回调/Webhook | G12 | 仅 10s 轮询，无验签/去重/回调入口 |
| 前端交付与 CI/CD 基座 | Px7 | 无前端静态托管/CI job/staging/部署回滚/迁移门禁 |
| 数据生命周期/租户退出 | O9 | 高增长表无分区/归档执行；无租户注销/删除/匿名化/审计 WORM |
| 媒体播放与分发 | T7 | 仅 MP4 下载，无 HLS/DASH 转码、CDN、播放签名/防盗链 |
| 多租户公平调度 | T8 | 只有租户任务配额，无加权队列/背压/噪声邻居防护 |
| AI 合规与备案 | S10 | 缺 C2PA/国内标识校验、算法备案/安全评估、供应商数据条款、Prompt Injection 基线 |
| UX 设计系统/可访问性 | Px9 | 前端 0 代码且缺设计 tokens/线框/WCAG/a11y/UAT 规范 |
| 法务与数据保护治理 | Px10 | 缺隐私政策/条款/DPA/RoPA/同意/泄露通知/许可登记/security.txt |
| 试点运营包 | O14 | 缺试点 onboarding/UAT/支持值班/状态页/公告/验收签收 SOP |
| 企业 SSO/SCIM/KMS/数据驻留 | S11 | 仅密码/JWT 登录；无企业 IdP、租户密钥、数据驻留 |
| 渐进发布/质量与发布工程 | D7、D8、D9 | 无 Canary/租户灰度；缺持续性能/模糊/混沌/覆盖率门禁与零停机/迁移演练 |
| 全局搜索与模型生命周期 | A11、L8 | 无全局全文/语义搜索；无模型下线/价格变更/供应商数据条款治理 |
| 技术验证/交付治理前置 | X1、X2、X3 | 无 Walking Skeleton/8K/SSE/Celery 实测基线；未冻结 v1.6 范围/FTE/预算/owner/外部依赖/KPI/试点客户；未做客户访谈/单分钟成本/定价毛利验证 |
| 多语言/导入/协作/白标/审批流/开发者门户/财务BI | Px11–Px13、A12、R15、O15、B5、T9 | 均为 Phase 2/3 backlog：I18N、迁移导入、实时协作、白标域、审批流配置、开发者门户、财务自动化、数据仓库/BI |

### 4.2 P1（试点/上线必需）

| 缺口 | 任务 |
|---|---|
| 导出/ASR 计费接入与对账 | G11 |
| 存储生命周期清理与对账 | G9 |
| 字幕 SRT 文件/字幕轨 | R5b |
| 定时任务（stale 回收/purge/分区维护） | O2 |
| 可观测性（结构化日志/指标/trace/Sentry/`/readyz`/`/metrics`） | O3 |
| 告警规则、值班与事件响应 | O10 |
| 数据生命周期治理（分区归档/租户退出/留存/审计 WORM） | O9 |
| 计费运营完善（信用包/优惠券/阶梯计费/税票/催收/对账/成本异常） | B3 |
| 高可用与容灾（PG HA/读副本、RabbitMQ HA、对象存储跨区） | T6（P2） |
| 备份恢复脚本/镜像/Runbook | O4、T5 |
| 租户数据导出/审计导出 | O8 |
| 2FA、验证码/风控、SMTP+outbox、字段加密/KMS、缓存/限流韧性、供应链安全、渗透预演 | S1–S4、S6–S8 |
| 套餐/订阅/月度 credits 发放 | B1 |
| 真实 TTS 适配器、LLM 契约测试 | L4、L1 |
| 基础设施：worker-image/video/check/media + render 隔离、oss 实机、Redis HA、非特权 DB 角色 | T1–T4 |
| 文档/契约/站点自动化、SLO 基准 | Px1–Px3、Px5 |
| 媒体/上传遗留收口、环境变量样例 | D3、D5 |
| 前端通知/成本/回收站 | FE9 |
| 前端交付与 CI/CD 基座 | Px7（P0） |
| 法务合规文档与数据保护治理 | Px10（P1，v1.6） |
| 试点运营包（UAT/支持值班/状态页/验收） | O14（P1，v1.6） |
| 通知渠道扩展（至少 1–2 家 IM/短信） | R14（P1，前移） |
| AI 生成内容合规与备案（C2PA/备案/供应商条款/Prompt Injection） | S10（P1） |
| 媒体播放与分发（HLS/DASH、CDN、播放鉴权） | T7（P1） |
| 多租户公平调度与资源隔离 | T8（P1） |
| UX 设计系统、可访问性与试点 UAT | Px9（P1） |

### 4.3 P2（Phase 2/3 与可选增强）

- Phase 2/3 backlog（共 23 项 P2）：视觉一致性校验（R10）、多候选抽卡与对比（R11）、时间线/多轨编辑与 Lip-sync/多语言配音（R12）、协作增强（R13）、客户成功与运营支持（O13）、资产/模板批量导入导出与版权库（A10）、商业运营扩展（B4）、通用幂等中间件与事务 outbox（D6）、模型质量评估基准（L7）、企业 SSO/SCIM/租户 KMS/数据驻留（S11）、渐进发布/Canary（D7）、质量工程门禁（D8）、发布工程/零停机（D9）、模型生命周期治理（L8）、全局搜索与语义检索（A11）、多语言与本地化（Px11）、内容/项目导入迁移（A12）、实时协作（R15）、白标/自定义域/品牌（Px12）、租户自定义审批流（O15）、开发者门户/SDK/沙箱（Px13）、财务自动化（B5）、数据仓库/BI/成本预测（T9，详细计划：[大数据分析链路 Flink 直写 Doris / Flink + Paimon + Doris，默认关闭](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)，13 项 / ≈14.5 人日）；以及 R8/R9、L5、B2、O6、Px4/Px6、D1/D2/D4、模板化 motion 渲染、外部审片链接、C 端向导、多级审批、开放 API/Webhook（Phase 2/3）。

---

## 5. 质量现状

### 5.1 测试与静态检查

- **测试总量**：`pytest --collect-only` 791 条；v1.3.1 发布时 unit+architecture 440 passed（+1 deselected 预提交 OpenAPI 确定性）+ integration 350 passed，架构提交后 31 passed；ruff / mypy（138 files）/ lint-imports（3/3）通过。
- **重点覆盖**：认证/会话/邮箱/限流；租户/邀请/RBAC/Entitlements；项目/剧集/剧本/分镜/乐观锁/批量/对白/分镜生成/preflight 框架；上传预签名/扫描/EXIF/配额；模型管理/路由/凭据/目录/探测/文本调用；G1 计费预扣/结算/释放/预算/告警/估费；v1.3.0 导出预设/FFmpeg 流水线/探测/导出声明的 API/任务/ASR/overlay/视频上传/硬化；v1.3.1 开关注册表/API/8 类守卫与 worker 拒绝；架构（RLS 覆盖、ORM/DDL、import 边界、compose、CI/OpenAPI/alembic 单头）。
- **测试文件 >500 行**：`test_tenant_rbac.py`(973)、`test_credentials.py`(814)、`test_models_catalog_seed.py`(761)、`test_auth_email_flows.py`(738)、`test_model_admin.py`(718)、`test_auth.py`(506) → D1。
- **缺口**：无前端测试（无前端）、无 `tests/security`/`tests/e2e`/`tests/contracts`/`tests/perf`；真实供应商、oss、ClamAV 实机未验证。

### 5.2 技术债聚合

| 类别 | 已记录问题（摘要） | 任务 |
|---|---|---|
| 数据库/RLS | 运行库 superuser `app`；`SessionLocal` 旁路；新迁移需显式 GRANT；`erik_audit_log` 分区维护无定时任务 | T4、O2、D4 |
| 认证/邮件 | 基础 SMTP 适配器已提供，但无 outbox/失败重试；无 2FA/验证码/字段加密/轮换 | S1–S4 |
| 项目/分镜/生成 | 无资产绑定/状态机/版本/stale/生成流水线；preflight 空转；SSE 占位；beat 为空；`create_hold` 未接线；`erik_shot_version`/`shot_comment`/`review` 无写入；无 Provider 回调/Webhook | A4–A6、A9、G2–G12、R1–R4、R7 |
| 模型/计费 | 图像/视频/TTS/审核仅 mock（审核仅 moderation_mock）；ASR 仅 OpenAI 兼容；无熔断；导出/ASR 无计费；订阅/月度发放/支付/计费运营缺失；无模型质量评估基准 | L1–L7、O1b、G11、B1–B4 |
| 导出/媒体 | 导出仅单源视频，无分镜合成/SRT 文件/BGM；下载未走 `/media/` 网关；无 HLS/CDN 播放；无存储生命周期；8K/长源视频上传受 200MB/nginx 512m 上限；无 Provider 回调 | R5b、R6a/b、R8、R9、A3、G9、A9、G12、T7 |
| 安全/运维 | 无运营后台/可观测性/告警值班/备份/安全套件/E2E/数据生命周期与租户退出/AI 合规备案/法务治理/试点运营包；Redis 单点、无 PG/RabbitMQ/对象存储跨区容灾；无多租户公平调度；无企业 SSO/SCIM/租户 KMS；依赖/镜像扫描缺失；限流默认 fail-open；无产品分析埋点与模板库/客户成功工具 | O1–O14、S6–S11、T2–T8、Px5/Px8/Px10 |
| 前端 | 0 代码（含导出/字幕拖拽编辑器、开关/套餐 UI）；无前端静态托管/CI/staging/设计系统/a11y 规范 | FE1–FE11、Px7、Px9 |
| 配置/文档 | `.env.example` 缺 v1.2+ 新键（权限受限未改）；文档/站点/OpenAPI 人工同步；无通用幂等中间件/事务 outbox；缺法务文档/DPA/RoPA/许可登记；无质量/发布工程门禁与渐进发布 | D5、D6、Px1–Px3、Px10、D7–D9 |

---

## 6. 深拆结论

1. **底座可信、产品闭环仍缺**：v1.3.1 已具备认证/租户/RLS、项目/分镜、上传扫描、模型网关（文本+ASR）、计费原语（G1）、视频导出（单源）与字幕/文字叠加、8 项关停开关、安全加固与 CI 架构护栏；但按生产闭环衡量，资产库、生成流水线、状态机/版本/stale、审片、多镜头合成渲染、通知、前端工作台与真实多模态适配器仍是空白，当前剩余 **125 项任务**（约 295.0 人日；v1.6 主线 102 项/约 238.5 人日 + 23 项 P2 Phase 2/3 backlog/约 56.5 人日；第六轮新增 X3 客户验证与成本/定价模型（P0，Iter 0），并冻结候选池；**X2 需将主线削减至 ≤210 人日**）。
2. **v1.3.x 增量能力带来配套缺口**：导出/ASR 计费接入、SRT 字幕文件、多镜头合成、前端拖拽编辑器、开关/套餐运营 UI、BGM/多轨、平台直传、ASR 多供应商与订阅/支付已全部纳入开发任务（G11、R5b、R6a/b、R8、R9、FE10c、FE11、L5、B1、B2）。
3. **生产化与合规仍需补齐**：邮件 outbox/失败重试与真实 SMTP 通道验证（基础 `SMTP_*` 适配器已提供）、可观测性/告警值班、备份/恢复与 HA/DR 演练、非特权 DB 角色、2FA/验证码/字段加密/KMS、真实内容审核、安全回归/E2E、数据与审计导出、数据生命周期/租户退出、节流韧性、Redis HA、oss/ClamAV 实机、前端 staging/CI/CD 是试点前硬门槛，归入 O/S/T/D/Px/L 轨。
4. **建议执行顺序**：Iter 1 先做资产库 A3–A8 + 任务编排/状态机 G2–G3 + 前端地基 FE1–FE3 + Px7 前端交付基座；Iter 2 完成生成流水线 G4–G8/G10/G11 + 真实适配器契约 L2–L3/L6 + A9 大文件 + FE4–FE6 → **v1.4.0**；随后审片/多镜头渲染/通知/G12（Iter 3–4）→ **v1.5.0**；生产加固、告警/数据生命周期/计费运营/真实适配器与 HA-DR 演练（Iter 5–6）→ **v1.6.0**。

---

*核实范围说明：本拆解基于 2026-12-28 `main`（v1.3.7 发布基线；v1.3.1 功能基线 `5b62f08` 叠加 v1.3.4 安全与就绪加固、v1.3.5 账号恢复 / SMTP / 可复现构建加固、v1.3.6 大数据分析链路规划文档与 v1.3.7 安全 / 计费 / 可靠性 / 运维加固）工作树快照；`.env.example` 因权限设置未读取/修改（缺键结论沿用历史报告与部署文档）；真实供应商外呼、oss 与 ClamAV 实机未验证；未逐页复核 `dev` 分支 `site/` 内容。*
