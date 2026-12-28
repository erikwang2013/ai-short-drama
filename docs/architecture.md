# 架构与技术文档

> 状态：v1.3.7（2026-12-28）。v1.3.7 安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变。。v1.3.6 大数据分析链路规划（文档发布，无运行时变更）：新增 [大数据分析链路实施计划](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)（13 项 / ≈14.5 人日，P2 backlog 扩展 T9）——支持 Flink 直写 Doris（`doris_direct`）与 Flink + Paimon + Doris（`lakehouse`）两种模式，三层默认关闭（`ANALYTICS_MODE=off`、平台开关 `analytics_warehouse` `default_enabled=False`、独立 `docker-compose.analytics.yml` + `profiles: ["analytics"]`），Doris 只读账号 `erik_ro`、租户隔离、导出审计、不落 PII；启用阈值见 §12。v1.3.5 账号恢复、SMTP 与可复现构建加固：新增 `POST /api/v1/auth/verify-email/bootstrap`（已有未验证管理员恢复路径，`X-Admin-Bootstrap-Token` + `auth.admin_bootstrap_verified` 审计）与可选 `SMTP_*` 邮件投递适配器（未配置时 `ConsoleMailer` 仅记录主题），`/readyz` 增加失败日志且数据库连接增加 3 秒超时，`backend/uv.lock` 纳入仓库并使用 `uv sync --frozen`，Dockerfile `/healthz` 存活检查与 Compose `api` `/readyz` 就绪检查口径对齐且管理员引导令牌仅注入 `api`；静态站点补充 CSP / HSTS 等安全头与 53 项无障碍交互检查。v1.3.4 安全与就绪加固：平台管理员注册需 `X-Admin-Bootstrap-Token` 且管理端仅接受已验证邮箱账号，`TRUSTED_PROXIES` 默认 Docker 宿主机网段、nginx 覆写 `X-Forwarded-For` 并安全解析代理链，新增 `/readyz` 数据库就绪检查并接入 api / nginx 健康检查与安装脚本；CI 集成任务先启动 api；静态站点新增 axe-core WCAG A/AA 审计与 `check_ui.py` 交互检查并修复可访问性问题。v1.3.3 修复一键安装链路（ClamAV 病毒库网络与健康检查、PgBouncer `LISTEN_PORT=6432`、nginx `/api/` 反向代理）并将 CI 调整为手动触发。v1.3.2 新增一键安装脚本 `deploy/scripts/install.sh`（生成随机密钥 `.env`、构建并启动 14 服务 Compose 栈、健康检查、数据库迁移、对象存储初始化与默认模型种子），并同步文档、OpenAPI 与静态站点。规划与架构已冻结并合入基线（架构决策记录见 [dev 分支 docs/adr/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/adr)）；后端生产内核第一阶段 F1–F12 / M1–M6 / P1–P7 / A1–A2 已交付，v1.2.0 增补安全加固/缓存防护、MinIO 与 erikwang2013/oss 双存储、主流大模型适配与管理端配置、SVG 图示与 README 文档更新，v1.2.1 修复 P1 缺陷、统一 `erik_` 表前缀并交付 G1 计费核心；2026-12-26 增量新增视频导出（20 个国内外平台预设、1080p/2K/4K/5K/8K、7 种比例、帧率/帧区间、文字烧录与 AI 标识）与语音字幕（ASR 适配器/任务、`erik_video_text_overlay` 拖拽编辑），v1.3.1 新增平台级业务关停开关（`erik_feature_switch`、`/admin/switches`、`/system/switches`、8 项业务守卫）；其余模块（A3–A12、G2–G12、R1–R15、O1–O15、FE1–FE11、S1–S11、L1–L8、T1–T9、Px1–Px13、D1–D9、B1–B5、X1–X3）按 [development-plan.md](development-plan.md) 的 125 项任务（v1.4–v1.6；23 项 P2 为 Phase 2/3 backlog）继续实施。
> 相关文档：[features.md](features.md)（功能）、[deploy/docker.md](deploy/docker.md)（部署）、[media/cinetic/README.md](media/cinetic/README.md)（发布影片）；规划与数据/接口文档在 dev 分支：[plan.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/plan.md)（规划与排期）、[api.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/api.md)（接口）、[schema.sql](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/schema.sql)（DDL）、[celery-tasks.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/celery-tasks.md)（异步任务）、[model-gateway.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/model-gateway.md)（模型网关）。

![系统架构图](assets/zh/architecture.svg)

## 1. 架构总览

- **形态**：模块化单体（Monorepo：`backend/` + `frontend/` + `deploy/` + `site/` + `docs/`），API 与 Celery worker 共用同一套 service 层与 ORM。
- **核心思路**：结构化镜头（Shot）驱动生成；状态机与任务队列保证幂等/可重跑；资产库与版本保障一致性；多租户、计费、审核、审计是内核的一等公民；供应商模型通过 ProviderAdapter 隔离。
- **三条主链路**：
  1. 生产链路：剧本 → 结构化 → 分镜 → 资产绑定 → 关键帧/视频/配音 → 连续性/审片 → FFmpeg 合成导出（见 [pipeline.svg](assets/zh/pipeline.svg)）。
  2. 调度链路：Celery + RabbitMQ 队列，两段式视频任务（submit → poll → finalize），每次调用落 `erik_generation_attempt`。
  3. 配置链路：`erik_plan + erik_tenant.settings`（权益/流程/模式）与模型网关（provider/model/route/price）全部 DB 驱动、可热更新。

设计原则：

- **不追求一键全自动**：人工审核点是可配置的产品能力（流程检查点）。
- **一切可重跑**：任务只传 id、从快照读取输入；失败回退到对应阶段，支持单镜头/批量重跑。
- **不可变输入**：`erik_generation_task.input_snapshot` 与 `erik_render_job.shot_versions` 冻结输入；配置/资产/镜头变更不影响已排队任务。
- **安全与合规默认开启**：RLS 第二道防线、双向审核门禁、AI 标识、授权留痕、计费预扣、审计只追加，不可由租户关闭。
- **大对象不进 PG**：DB 只存摘要与 storage_key；媒体、provider 原始报文、派生文件在对象存储。

## 2. 模块与代码结构

```
backend/
├── app/
│   ├── main.py                 # FastAPI 入口（/healthz、/readyz；业务路由挂 /api/v1）
│   ├── core/                   # 配置、DB/RLS 上下文、安全、限流、中间件、存储、事件、审计、软删
│   ├── modules/v1/<module>/    # API v1 业务模块：router.py / service.py / models.py / schemas.py
│   ├── providers/              # ProviderAdapter 协议、注册表、SSRF 安全 HTTP、Mock 与占位适配器
│   └── workers/                # celery_app.py + tasks/（薄封装：只校验参数、with_tenant、调 service）
├── tests/{unit,integration,architecture}   # 另有安全/E2E 测试随 O5/O7 落地
├── alembic/                    # 数据库迁移（0001 基线 → 0006 业务关停开关与表前缀）
├── pyproject.toml              # 依赖与工具配置（uv / ruff / mypy / pytest）
└── Dockerfile                  # 非 root（uid 1000）、ffmpeg + 中文字体、/healthz 健康检查
```

模块清单（`app/modules/v1/`，含规划状态）：

| 模块 | 职责 | 关键表 | 状态 |
|---|---|---|---|
| auth | 注册登录、JWT 会话、邮箱验证、找回密码、邀请/重置 token、限流 | erik_app_user, erik_user_session, erik_auth_token, erik_tenant_invite | ✅ 已交付 |
| tenant | 租户、成员、角色、套餐权益 | erik_tenant, erik_tenant_member, erik_plan, erik_subscription, erik_quota_usage | ✅ 底座已交付（套餐/订阅 B1） |
| project | 项目、剧集、项目成员、预算 | erik_project, erik_episode, erik_project_member | ✅ 已交付 |
| script | 剧本导入、结构化、确认 | erik_episode.script_raw / structured_script | ✅ 已交付 |
| storyboard | 场景、镜头、分镜表、排序复制、资产绑定、批注、对白行 | erik_scene, erik_shot, erik_shot_comment, erik_shot_dialogue | 🟡 编辑已交付；绑定 A6/批注 R3 规划 |
| asset | 资产库、版本、参考图、标签、引用保护、授权记录、上传（presign + 扫描） | erik_asset, erik_asset_version, erik_asset_consent, erik_upload | 🟡 上传/扫描已交付；资产库/授权 A4–A6 规划 |
| moderation | 内容安全审核门禁、人工复核队列 | erik_moderation_record | ✅ 已交付 |
| generation | 模型网关、任务/调用记账、状态机、缓存复用、生成流水线 | erik_generation_task, erik_generation_attempt, erik_provider, erik_provider_model, erik_provider_credential, erik_model_route, erik_model_price | 🟡 网关/文本/ASR 已交付；状态机/生成 G2–G12 规划 |
| continuity | 连续性与轴线校验 | erik_generation_task(kind=continuity_check) | ⏳ 规划（R4） |
| review | 审片队列、审批、镜头版本、批注 | erik_review, erik_shot_version, erik_shot_comment | ⏳ 仅 models（R1–R3） |
| render | 视频导出、平台预设、文字叠加/ASR 字幕、多重镜头合成、AI 标识 | erik_render_job, erik_video_text_overlay | 🟡 单源导出/字幕已交付；多镜头合成 R6 规划 |
| billing | credits 账本、预扣、预算、估费、配额 | erik_billing_account, erik_credit_ledger, erik_credit_hold | 🟡 G1 核心已交付；文本/ASR 预扣结算已接入；导出计费/订阅 G11、订阅 B1 规划 |
| notification | 站内通知、邮件偏好 | erik_notification | 🟡 最小写入已交付；通知中心 R7 规划 |
| audit | 审计日志（只追加、按月分区） | erik_audit_log | ✅ 已交付 |
| system | 业务关停开关（全局配置、管理端/租户状态 API） | erik_feature_switch | ✅ 已交付（v1.3.1） |

约束：模块间只通过 service 调用、不跨模块直接写表；外部模型调用只在 `providers/`；Celery task 只调 service；import-linter 在 CI 中强制边界。

## 3. 数据架构（PostgreSQL 18）

- **基础设施**：PostgreSQL 18（`uuidv7()` 主键）、PgBouncer 事务级连接池（psycopg3 `prepare_threshold=None` 关闭服务端预处理语句）、Redis（缓存/限流/SSE pubsub/锁）、MinIO 或 S3 兼容对象存储、RabbitMQ。
- **多租户**：所有业务表带 `tenant_id`；应用层统一过滤 + PostgreSQL RLS（29 条 policy，`SET LOCAL app.tenant_id`）；应用/worker 使用非 owner、`NOBYPASSRLS` 角色，平台管理员独立角色 + break-glass 审计。
- **软删除**：project/episode/scene/shot/asset 使用 `deleted_at`；按 ID/引用一律视为不存在（404）；保留期（默认 30 天）后物理清理。
- **审计**：`erik_audit_log` 只追加、按月 RANGE 分区（主键含 `created_at`）。
- **领域对象层级**：Project → Episode → Scene → Shot（聚合根）→ ShotVersion；资产 `Asset → AssetVersion`（角色/场景/道具/服装/风格）；生成 `GenerationTask → GenerationAttempt`；计费 `CreditHold / CreditLedger`。
- **一致性快照**：`erik_generation_task.input_snapshot`（prompt/参考图版本/候选链/取定单价/shot_rev）、`erik_render_job.shot_versions[]`（待渲染版本）、`render_meta`（ffmpeg/字体/模板版本）。
- **关键约束**：`generation_task_one_active_uq (shot_id, kind) WHERE status IN ('queued','running')`（同镜头同阶段单活跃任务）；`erik_credit_ledger (task_id) WHERE kind='consume'` 唯一（扣费幂等）；数组列 GIN 索引（资产引用查询）。
- **表命名**：所有数据库表统一使用 `erik_` 前缀（38 张逻辑表 + 2 个审计分区，如 `erik_tenant`、`erik_project`、`erik_shot`、`erik_audit_log`、`erik_video_text_overlay`、`erik_feature_switch`）；迁移 `0004_prefix_erik` 重命名存量表并同步 `lookup_invite_by_hash`，迁移 `0005_video_export_captions` 新增 `erik_video_text_overlay`（RLS 租户隔离）并把 `asr` 加入 `erik_generation_task`/`erik_provider_model`/`erik_model_route` 的 kind 约束，迁移 `0006_feature_switches` 新增全局配置表 `erik_feature_switch`（无 RLS，`app_rls` 仅 `SELECT`，平台管理员经 `SessionLocal` 写入）。
- 完整 DDL、RLS 策略、seed 见 [dev 分支 schema.sql](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/schema.sql)。

## 4. 异步任务架构

- **Broker**：RabbitMQ（可靠投递、`acks_late=True`、`reject_on_worker_lost=True`）；序列化仅 JSON（禁用 pickle）；Redis 只做缓存/限流/SSE pubsub/信号量/锁。
- **队列**：`orchestration / llm / image / video / audio / moderation / check / render / media`（按队列分 worker 容器，资源限额）。
- **两段式视频**：`video.submit` 取 `provider_job_id` 即返回（写 `next_poll_at`/`deadline_at`）→ `providers.poll_jobs`（beat 每 10s，`FOR UPDATE SKIP LOCKED` 并发轮询）→ `video.finalize`；worker 不 sleep 等长任务。
- **调用记账**：每次重试/fallback 落 `erik_generation_attempt`（provider_model、provider_job_id、成本、耗时、错误、raw_key）；`erik_generation_task` 只留逻辑作业与汇总。
- **幂等与重试**：任务入口 `with_tenant` + `claim_task` CAS；`Idempotency-Key` + 请求体 hash（同 key 异 payload → 409）；失败分类 `transient`（重试）/`content`/`moderation_blocked`/`invalid`（不重试）。
- **状态机**：`transition_shot(shot_id, expect, to, **fields)` CAS 更新；失败回退对应阶段（`failed_stage`/`last_error`）；陈旧结果 `stale=true` 不覆盖 current_version；fallback 仅 transient ≤2 次。
- **计费**：入队前 `erik_credit_hold` 预扣（校验 available = balance − held − 预算已占）→ 成功事务内结算（`erik_credit_ledger(consume)`）→ 失败/取消/审核拦截释放；三级预算（项目/剧集/镜头）+ 每日上限 + 80%/100% 告警。G1 已落地服务原语（`create_hold/settle_hold/release_hold/estimate_credits/budget_remaining`）与端点 `/billing/summary`、`/billing/ledger`、`/pricing/estimate`、`/projects/{id}/costs`、`/usage`。
- 任务细节、状态机转换表与测试门禁见 [dev 分支 celery-tasks.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/celery-tasks.md)。

## 5. 模型网关（多供应商接入）

- **配置模型**：`erik_provider`（adapter/base_url/credential_ref/config）→ `erik_provider_model`（kind/capabilities/defaults/params_schema）→ `erik_model_route`（tenant? × kind × purpose × priority，形成 fallback 链）→ `erik_model_price`（按 `effective_from` 版本化）；租户 BYOK 存 `erik_provider_credential`（密文、只写不读）。`kind` 支持 `llm / keyframe / video / tts / moderation / asr`（`asr` 用于语音识别字幕，`purpose="captions"`）。
- **路由解析**：服务端在任务创建时解析候选链；参数合并 `model.defaults ← route.params ← 请求参数`（JSON Schema 白名单）+ 能力校验；候选链/合并参数/取定单价写入任务快照；客户端不能指定 provider/model。
- **ProviderAdapter 协议**：`generate_text / generate_image / generate_tts / submit_video / poll / fetch / cancel / moderate` + `capabilities`；同步类（图/文/TTS）直接返回，异步类（视频）两段式。
- **已接入大模型适配器（v1.2.0）**：`openai_compatible`（OpenAI / DeepSeek / 通义千问 Qwen / 智谱 GLM / Moonshot Kimi / 字节豆包 / MiniMax / 百度文心等 OpenAI 兼容接口）、`anthropic`（Claude Messages API，`x-api-key` + `anthropic-version`）、`gemini`（Google Gemini `generateContent`，`x-goog-api-key`）；三者均支持 `generate_text` 与轻量 `ping()` 连通性探测。
- **管理端配置**：`GET /api/v1/admin/provider-presets` 提供国内外主流供应商预设；管理员可通过 `/admin/providers`（`base_url`/`adapter`/`credential_ref`/`config`）与 `/admin/credentials`（密钥 AES-256-GCM 加密、只写不读、掩码 `last4`）配置接口地址与密钥，`POST /admin/providers/{id}/test` 使用已保存平台凭据或环境变量引用探测连通性；租户 BYOK 走 `/tenants/current/provider-credentials`。
- **安全**：`base_url` 仅 https + 白名单，解析后校验所有 IP 并固定连接 IP（防 DNS rebinding）、禁重定向；API Key 存 env/KMS；prompt 不含密钥、用户文本与指令分离、输出 Schema 校验；探测错误不回显密钥。
- 详见 [dev 分支 model-gateway.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/model-gateway.md)。

![模型网关](assets/zh/model-gateway.svg)

## 6. 媒体与渲染链路

- **对象存储（v1.2.0）**：S3 兼容协议，默认 MinIO，可切自研 [erikwang2013/oss](https://github.com/erikwang2013/oss)（`S3_ENDPOINT` / `S3_UPSTREAM` 切换，path-style SigV4）；仅内网可达。`scripts/init_storage.py` 幂等创建桶并设置匿名 `GetObject` 桶策略（供内部媒体网关代理）。
- **浏览器上传（v1.2.0）**：nginx `:8090` 专用 S3 上传代理（`S3_PUBLIC_ORIGIN=http://localhost:8090`，`S3_UPSTREAM=minio:9000` 或 `oss:9000`，保留 URI 与 Host 以通过 SigV4）；`S3_PRESIGN_MODE=post`（预签名 POST policy，MinIO 默认）或 `put`（预签名 PUT，oss 等推荐）；完成确认时校验实际对象大小 ≤ 声明大小；扫描流程继续走 `upload.scan`。
- **媒体网关**：对外统一 `/media/{key}?t=...`（nginx `secure_link` HMAC，绑定 key + 过期 + 方法，TTL ≤ 600s，支持 Range）；S3 上游仅内网；桶名通过 `S3_BUCKET` 注入 nginx 配置。
- **上传管线**：presign（类型/大小/存储配额）→ complete → `upload.scan`（magic bytes、ClamAV、像素上限/拒 SVG/HTML、图片重编码去 EXIF、内容审核）→ `ready` 才可被引用。
- **派生媒体**：`media.derive` 异步产出 `thumb` / `poster` / `preview`（H.264/AAC 可播预览）；单独产物写隐式 AI 元数据（XMP/EXIF/mp4 metadata）；不阻塞状态机。
- **渲染导出（R6 规划）**：`render.episode` 分阶段（normalize → concat → mix_audio(loudnorm) → subtitles → label 显式水印+隐式元数据 → upload），`erik_render_job` 快照 `shot_versions` + `render_meta`；成片输出审核门禁；FFmpeg 沙箱（无网络、`-protocol_whitelist file,pipe`、资源上限、固定版本）。
- **视频导出与语音字幕（2026-12-26 增量）**：
  - 上传：新增 `purpose="video"`（`video/mp4`、`video/quicktime`、`video/webm`），仍走 presign → complete → `upload.scan`（ClamAV、媒体审核）→ `ready`。
  - 导出：`render/presets.py` 定义 20 个国内外平台预设、分辨率短边映射（1080p/2k/4k/5k/8k → 1080/1440/2160/2880/4320）、7 种比例与偶数宽高计算、fps 与源帧区间裁剪；`export_router.py`/`export_service.py` 创建 `erik_render_job`（冻结源上传、settings、当前文字叠加快照），入队 `render.export`（`worker-render`，queue `render`），`ffmpeg_pipeline.py` 执行 trim/fps/scale-crop|pad/drawtext（文字叠加 + AI 显式标识）/libx264+aac/元数据 `comment`，输出 `.../render/{job_id}/final.mp4`，下载接口 302 到 `Storage.presign_get` 预签名 URL；`storage.py` 新增 `presign_get`/`download_file`/`upload_file`。
  - 文字叠加与 ASR：`erik_video_text_overlay` 保存手动/ASR 文字（`start_ms/end_ms`、归一化 `x/y`、`anchor`、字体/背景样式；PATCH 即拖拽位置与编辑）；`overlay_router.py`/`overlay_service.py` 提供 CRUD 与 `POST /episodes/{id}/captions/transcribe`（202，创建 `generation_task(kind=asr)` 并入队 `captions.transcribe` 到 `worker-audio`/queue `audio`）；`workers/tasks/captions.py` 用 ffmpeg 抽取 16k 单声道音频 → 模型网关 `kind=asr`（`asr_mock`/`asr_openai` 适配器）→ 写 `erik_video_text_overlay(source=asr)`（可选保留手动文字）；`seed_models.py` 增加 `asr_default` mock provider/model/route；`main.py` 注册 overlay/export 路由；Compose 新增 `worker-audio`、`worker-render`（共 14 个服务）。
- **合规**：输入/输出双向内容审核写 `erik_moderation_record`；blocked → 任务 failed `moderation_blocked` + 人工复核队列；AI 标识不可关闭。

## 7. 安全架构

- **认证**：Argon2id；JWT access 15min + refresh 轮换/重用检测（`erik_user_session`）；`auth_version` 在改密/禁用/成员变更时自增即时失效；reset/verify/invite token 只存哈希、单次、短 TTL；改邮箱双验证；登录渐进延迟 + 限流；管理员 2FA（规划）。
- **授权**：`tenant_id` 只来自认证上下文；对象级授权；RBAC 权限矩阵；跨租户 404；平台管理员与租户管理员分离 + break-glass 审计。
- **网络与上传**：nginx 唯一入口，app/worker/PG/Redis/RabbitMQ/MinIO 不暴露公网；`forwarded-allow-ips` 只信可信代理 XFF；presign POST policy / PUT、病毒扫描、去 EXIF、SSRF 防护。
- **运行期**：Celery JSON-only；FFmpeg 沙箱；SSE 用一次性 ticket（access token 不放 URL）；SSE/通知/审计 payload 只放实体 id 与状态；日志脱敏。
- **数据与运维**：DB/对象存储静态加密、TLS、备份加密 + 恢复演练、`storage.reconcile`；密钥加密与 `key_version` 轮换；审计表 `app_rls` 仅保留 SELECT/INSERT（迁移 0003 回收 UPDATE/DELETE）；CI 安全门禁（权限矩阵、跨租户 404、RLS 连接池泄漏、预扣并发、上传攻击、依赖/密钥扫描）。
- **业务关停开关（v1.3.1）**：`core/switches.py` 维护 8 项业务开关定义并读取 `erik_feature_switch`；管理端 `/api/v1/admin/switches` GET/PATCH（平台管理员，写审计 `system.switch.update`），租户成员 `/api/v1/system/switches` 查询状态；守卫覆盖注册、租户创建、成员邀请、上传预签名/完成、剧本结构化/分镜生成请求与 `run_text_task`、ASR 请求与字幕 worker、导出创建与渲染 worker、`create_hold`；关闭返回 503 `FEATURE_DISABLED`（`details.switch`）。审核/审计/登录/只读接口不可关闭；租户冻结与 Provider/Model/Route `enabled` 独立保留。
- **v1.1.0 / v1.2.0 已落地的实现**：
  - 认证/会话：Argon2id 密码哈希（未知邮箱登录执行 dummy Argon2 校验以对齐时序）；JWT access 15min + refresh 轮换/重用检测；`auth_version` 即时失效；邮箱验证/找回密码/改邮箱双验证；reset/verify/invite token 只存 SHA-256 哈希、单次、30min TTL；登录失败按「邮箱 + 客户端 IP」5 次/15min 滑动窗口 + 渐进延迟（429 + `Retry-After`）；token 流程按 IP 20 次/5min 限流；`/me/password` 与 `/me/email-change` 当前密码校验 10 次/15min 限流；邀请创建/接受 60 次/5min 限流；`TRUSTED_PROXIES` 可信代理才采信 `X-Forwarded-For` 最右非代理项（畸形项停止回退、支持 IPv4-mapped IPv6）；生产环境启动校验 `JWT_SECRET`（≥32 字节且非占位）、`CREDENTIAL_ENC_KEY`（base64 32 字节）、`MEDIA_SIGN_SECRET`（≥32 字符、仅 `[A-Za-z0-9._~-]` 且非占位）、`CLAMAV_ENABLED=true`；`PROVIDER_BASE_URL_ALLOWLIST` 可选配置管理端 Provider 接口地址主机白名单。
  - 全局 API 防护（v1.2.0）：`ApiRateLimitMiddleware` 对 `/api/v1/*` 执行客户端 IP 限流（默认 3000 次/60s，`API_RATE_LIMIT_PER_MINUTE` 可配）及租户 `api_rpm` 配额（有效鉴权 token 的 `tid`，`resolve_entitlements` 获取；为 0 不额外限制）；超限返回统一 429 体 + `Retry-After` + `X-Request-Id` + `X-API-Version` + 安全头；`RATE_LIMIT_FAIL_CLOSED` 可控制 Redis 不可用时限流 fail-closed/fail-open（默认 fail-open）。
  - 接口防护：统一错误体（不透出内部细节，422 剥离 `input/ctx`）、`X-Request-Id` 白名单透传（500 日志与响应一致）、安全响应头（nosniff/Referrer-Policy/CSP/生产 HSTS）、请求体大小上限（默认 1 MiB）、`X-API-Version: v1`。
  - 数据保护：provider 凭据 AES-256-GCM 加密（`CREDENTIAL_ENC_KEY`，`v{ver}:{cipher}` 格式，密文只写不读，列表仅 `last4` 掩码）；SSRF 安全 HTTP 客户端（仅 https、全部解析 IP 必须公网、固定校验 IP 连接 + 原 Host/SNI、禁重定向）；上传预签名（类型/大小/存储配额、POST 或 PUT）+ `upload.scan`（magic bytes、ClamAV、40MP 像素上限、重编码去 EXIF、媒体审核）；审计 meta 卫生校验（拒绝 token/密码/邮箱/带 query URL/敏感键名与 camelCase 变体）。
  - 租户隔离与审计：RLS + `with_tenant` 事务内 `SET LOCAL ROLE app_rls` + `app.tenant_id`；审计与业务同事务、meta 只放 id/状态/字段名；软删统一 404 作用域。
  - 缓存/限流韧性（v1.2.0）：权益与路由缓存统一走 `core/cache.py` cache-aside：TTL 向下抖动（`0.8–1.0 × 60s`，防雪崩）、进程内 + Redis `SET NX` singleflight（防击穿）、缺省/空结果短负缓存（防穿透）、版本键失效；Redis 异常回退 DB（fail-open）；限流使用 Redis Lua 原子滑动窗口。
  - v1.2.1 修复与计费（2026-12-26）：修复认证/租户/项目/剧本/分镜/上传/模型网关全部 P1 遗留缺陷（见 [README.md](README.md)「当前交付状态」与 v1.2.1 发布记录）；迁移 `0003_fix_hardening`（镜头排序唯一、配额精度、审计授权收口）与 `0004_prefix_erik`（全部表 `erik_` 前缀）；G1 计费核心（`billing/service.py` + `budget.py` + `estimate.py` + `router.py`，`core/notify.py` 通知写入）落地，`main.py` 注册 billing 路由；`README`/`docs` 与 `docs/openapi.json` 同步。
- **尚待补齐（安全专项 O5 / 后续任务）**：
  - 应用层接口字段级加解密尚未实现；当前依赖 HTTPS 传输（compose/nginx 仅 HTTP，生产必须在边缘做 TLS 终止）。
  - 验证码/人机校验、IP 黑名单、WAF、管理员 2FA、密钥轮换/外部 KMS/Vault、备份加密与恢复演练、依赖/密钥扫描等按计划实施。
  - Redis 高可用（哨兵/集群）、熔断降级与缓存预热等生产级增强待 O1/O5；负缓存仅覆盖空路由/缺失权益，未引入布隆过滤器或多级缓存。
  - 生产数据库运行角色仍为 compose 默认 superuser `app`（`with_tenant` 通过 `SET LOCAL ROLE app_rls` 强制 RLS）；生产部署应切换为独立非特权运行角色并由迁移角色维护。
- 评审记录（dev 分支）：[pm-additions.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/pm-additions.md)（r1–r4）、[architecture-review.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-review.md)、[architecture-review-r2.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-review-r2.md)、[architecture-readiness.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-readiness.md)。

## 8. 部署与运维

- **部署拓扑**（[deploy/compose/docker-compose.yml](../deploy/compose/docker-compose.yml)，共 14 个服务）：`postgres`(18)、`pgbouncer`、`rabbitmq`(4-management)、`redis`、`minio`、`clamav`、`api`、`worker-orch`、`worker-llm`、`worker-moderation`、`worker-audio`、`worker-render`（`-c 1`）、`beat`、`nginx`；网络三分 `edge` / `app` / `data`（主 compose `data` 为 internal）；仅 nginx 发布端口（`HTTP_PORT=8080` API/媒体网关 + `S3_PORT=8090` S3 上传代理）；测试 override 把端口映射到 `127.0.0.1`。`worker-image`/`worker-video`/`worker-check`/`worker-media` 与 render 无外网/资源限额由 T1 补齐。
- **镜像**：`backend/Dockerfile`（python:3.12-slim、uv、非 root uid 1000、ffmpeg + fonts-noto-cjk、`/healthz` 存活 healthcheck；Compose 为 `api` 覆盖为 `/readyz` 数据库就绪检查）；`deploy/site/Dockerfile` + `nginx.conf`（静态官网子路径 `/ai-short-drama/`）。
- **邮件**：默认 `ConsoleMailer` 仅记录主题（不输出含 token 正文）；配置 `SMTP_HOST` 等 `SMTP_*` 变量后使用 `SMTPMailer`（可选 STARTTLS / 认证 / 超时，发送失败仅记录错误类型）。
- **运维**：`deploy/scripts/install.sh` 一键安装（等价 `deploy/scripts/deploy.sh install`：生成随机密钥 `.env`、构建启动、健康检查、迁移、存储初始化与模型种子）；`deploy/scripts/deploy.sh up|down|ps|logs|build`；结构化日志 + request_id/trace_id 透传 + OpenTelemetry/Prometheus/Sentry（规划）；备份恢复 runbook 见 [deploy/docker.md](deploy/docker.md)。
- **静态官网**（`site/`）：纯静态中英文 12 页（聚焦已发布能力与版本记录，已同步 v1.3.7）+ 独立语言 SVG 图 + three.js + 客户端搜索 + 灯箱/打赏弹框 + 404 + SEO；nginx 子路径托管，目标 TTFB < 10ms。
- **发布影片**：见 §11。

## 9. 前端工程（规划，ADR-0004）

Vue 3 + TypeScript + Vite + Pinia + TanStack Query + Naive UI；服务器状态用 TanStack Query，Pinia 只管会话/UI；OpenAPI 生成 TS client；`runtime config.js` 支持私有化；SSE 客户端（ticket 重连 + 事件 id 去重 + REST 兜底）；镜头编辑 `If-Match: rev` 处理 409 `STALE_WRITE`；分镜表虚拟滚动；vue-i18n。

## 10. 技术选型

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.12 / FastAPI / Pydantic v2 / SQLAlchemy 2（sync + psycopg3） / Alembic / uv / ruff / mypy / pytest | API 同步路由走线程池，API 与 worker 共用 service；PgBouncer 下 `prepare_threshold=None` |
| 异步 | Celery + RabbitMQ / Redis | 队列分池、两段式 provider 任务、acks_late、仅 JSON 序列化 |
| 数据 | PostgreSQL 18（uuidv7、RLS、分区） / PgBouncer / MinIO 或 erikwang2013/oss | S3 兼容协议，`S3_ENDPOINT` 切换 |
| 分析（可选，默认关闭） | Flink CDC / Apache Doris / Apache Paimon（MinIO/S3） | 按 §12 阈值触发：`doris_direct`（Flink CDC → Doris）或 `lakehouse`（Flink CDC → Paimon → Doris）；`ANALYTICS_MODE=off` 默认、平台开关 `analytics_warehouse` 默认关闭、独立 Compose override；详见 [实施计划](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md) |
| 媒体 | nginx 媒体网关（secure_link） / FFmpeg（固定版本、沙箱） / ClamAV / Pillow | 上传扫描、派生媒体、分阶段渲染 |
| 前端 | Vue 3 / TS / Vite / Pinia / TanStack Query / Naive UI | 组件库 Naive UI；OpenAPI → TS client |
| 可观测 | structlog / OpenTelemetry / Prometheus / Sentry | 结构化日志 + trace 透传 + PII 脱敏 |
| 工具 | uv / pnpm / pre-commit / Testcontainers | `backend/uv.lock` 随仓库提交，CI 与镜像使用 `uv sync --frozen`；其它 lock 文件本地保留 |
| 影片 | Cinetic Studio（MIT） / Python Skia + numpy/scipy / FFmpeg | 外部技能方案 A，见 §11 与 ADR-0006 |

**API 版本化**：所有业务接口挂 `/api/v1`；`v1` 内只做兼容增量，破坏性变更开 `/api/v2`，响应头 `X-API-Version: v1`；`/healthz`、`/readyz` 例外（`/readyz` 检查数据库依赖）。业务目录与 API 版本对齐：`backend/app/modules/v1/<module>/`；破坏性变更新增 `backend/app/modules/v2/<module>/` 与 `/api/v2`（可复用 v1 的模型/服务），`app/core/`、`app/providers/`、`app/workers/` 为跨版本共享层。接口契约快照见 [openapi.json](openapi.json)。

## 11. 发布影片与 motion design

- **方案 A（已交付）**：使用 Cinetic Studio 技能（MIT，Leonxlnx/cinetic）由 agent 编写代码渲染 21.5s 发布片（1920×1080、30fps、原创合成配乐、无第三方素材），源码/分镜/重建说明在 [media/cinetic/](media/cinetic/README.md)；仅用 Python/Skia + FFmpeg 路径，未使用 Remotion kit（Remotion 为单独许可）。
- **产品化路线**（记录于 [ADR-0006](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0006-cinetic-motion-design.md)）：
  - Phase 2 · 模板化 motion 渲染器：独立 `worker-motion` 沙箱镜像（skia/opencv/uharfbuzz/ffmpeg/CJK 字体），模板化片头/片尾/章节卡/对白金句，接入 `erik_generation_task`/审核/AI 标识/版本/计费；纯 Python/Skia 路径规避 Remotion 许可。
  - Phase 3 · Agent Studio：沙箱内 coding agent 加载 Cinetic Studio 按 brief 生成宣传片/片头包装，产出 MP4 + 可编辑源码；严格无网络/资源限额/输出校验；音乐与 Remotion 许可需法务确认后才商业化。

## 12. 扩容阈值与演进

| 指标 | 阈值 | 动作 |
|---|---|---|
| 并发异步 provider 作业 | > 200 或 poll 延迟 > 30s | 独立 poller 容器；优先 provider webhook |
| 单集镜头数 / 渲染时长 | > 80 镜头 或单次 > 10 min | `render.normalize_shot` 按镜头并行 fan-out |
| `erik_generation_attempt`/`erik_generation_task` | 单表 > 5000 万行 | 按月分区 + 归档 |
| 报表 p95 | > 300ms | 只读副本 |
| SSE 单实例连接 | > 2k | 独立 SSE 网关 / Redis Streams |
| 外部可靠投递需求 | — | 引入 outbox 表 |
| 报表 p95 / OLAP 压主库 | > 300ms 且只读副本/物化视图仍不足 | 评估启用分析链路 Mode A（`doris_direct`：Flink CDC → Doris，实时报表/看板） |
| 历史 / 回补 / 多消费方 / 表增长 | 单表 > 5000 万行、日增 > 1000 万行、需保留 > 1 年或对账回补、≥ 2 消费方 | 评估 Mode B（`lakehouse`：Flink CDC → Paimon（MinIO/S3）→ Doris）；不满足任一条件保持 `ANALYTICS_MODE=off` |

原则：先加 worker/队列 → 再分区/读副本 → 最后才拆服务。

**数据增长与拆分策略**：
- **先治理再拆分**：定期用 `pg_stat_user_tables`/`pg_total_relation_size` 监控表与索引膨胀；大对象（图片/视频/音频）只进对象存储，DB 仅存摘要与 `storage_key`；`erik_notification` 等按保留期清理，失败产物/原始报文按 TTL 归档。
- **分区优先（时间 RANGE）**：`erik_audit_log` 已按月分区；`erik_generation_task`/`erik_generation_attempt` 单表 > 5000 万行按月分区 + 冷月 detach 归档到对象存储；`erik_credit_ledger`/`erik_notification` 达到阈值后同样按 `created_at` 月分区（分区表唯一索引需包含分区键，扣费幂等索引相应调整为 `(task_id, created_at)` 或独立幂等表）。
- **读写分离与冷热分离**：报表 p95 > 300ms 先加只读副本；重报表/日志检索迁至 ClickHouse/数仓（可选 Flink → Doris / Flink + Paimon + Doris 方案见下），避免 OLAP 拖垮主库。
- **大数据分析链路（可选，默认关闭）**：Mode A `doris_direct`（Flink CDC → Doris，实时报表/看板；无历史层，可从 PG/Kafka 重放）；Mode B `lakehouse`（Flink CDC → Paimon（MinIO/S3）→ Doris，保留全量历史、对账与时间范围回补，支持多消费方）。三层默认关闭：`ANALYTICS_MODE=off` 默认、平台开关 `analytics_warehouse` `default_enabled=False`、独立 `docker-compose.analytics.yml` + `profiles: ["analytics"]`（无发布端口）；Doris 只读账号 `erik_ro`（仅 SELECT）、参数化 SQL、租户隔离、导出审计、不落 PII。详细实施计划见 [docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)（13 项 / ≈14.5 人日，P2 backlog）。
- **多租户分库（最后手段）**：所有业务表已带 `tenant_id` 且强制 RLS，具备按租户迁移条件；单库瓶颈时再按 `tenant_id` 哈希将租户迁至不同 PostgreSQL 集群（全局配置表独立/复制），应用层按租户路由。
- **备份与恢复**：生产使用 pgBackRest/WAL-G 持续 WAL 归档 + 每日全量 + 月度恢复演练（RPO ≤ 1 分钟、RTO ≤ 30 分钟）；对象存储开启版本化与异地复制；详见 [deploy/docker.md §6.6](deploy/docker.md)。

## 13. 决策记录

架构决策记录位于 dev 分支：

- [ADR-0001 队列与两段式任务](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0001-queue-and-two-phase-provider-tasks.md)
- [ADR-0002 媒体网关与大对象](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0002-media-gateway-and-large-objects.md)
- [ADR-0003 数据层：PG18/UUIDv7/价格/约束](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0003-postgres-uuidv7-pricing-constraints.md)
- [ADR-0004 前端工程](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0004-frontend-engineering.md)
- [ADR-0005 可观测性与部署](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0005-observability-and-deployment.md)
- [ADR-0006 Cinetic motion design](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/adr/0006-cinetic-motion-design.md)
