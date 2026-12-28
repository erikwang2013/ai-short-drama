# AI 短剧生产系统 · 总体规划

> 定位：短剧生产状态管理系统 —— 结构化镜头数据驱动生成，资产库保障一致性，状态机 + 任务队列保障可重跑，审片/版本保障可交付，多租户与计费支撑三类客户。

## 当前交付状态（2026-12-28，v1.3.7）

- **已完成**：v1.3.7 已发布——安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变；v1.3.6 已发布（文档 / 规划）——大数据分析链路（Flink 直写 Doris `doris_direct` / Flink + Paimon + Doris `lakehouse`，三层默认关闭，13 项 / ≈14.5 人日，P2 backlog 扩展 T9）实施计划与文档 / 静态站点同步，无后端运行时 / 迁移 / API 契约变更；v1.3.5 已发布——账号恢复、SMTP 邮件投递与可复现构建加固（`POST /api/v1/auth/verify-email/bootstrap` 已有未验证管理员恢复、可选 `SMTP_*` 适配器、`/readyz` 失败日志与数据库 3 秒连接超时、`backend/uv.lock` 入库与 `uv sync --frozen`、Dockerfile/Compose 健康检查口径与引导令牌作用域修正、静态站点 CSP / 搜索弹窗 ARIA / 移动导航 Esc / 弹窗背景 inert / 53 项 `check_ui.py` 与 `--require-browser`、生产镜像排除测试工具）；v1.3.4 已发布——安全、就绪检查与文档 / 静态站点加固（平台管理员注册令牌 `X-Admin-Bootstrap-Token` 与邮箱验证要求、`TRUSTED_PROXIES` 默认与 nginx `X-Forwarded-For` 覆写、`/readyz` 数据库就绪检查并接入 api / nginx 健康检查与安装脚本、CI 集成任务启动顺序、文档修正、静态站点 axe-core WCAG A/AA 审计与 `check_ui.py` 22 项交互 / 无障碍检查通过）；v1.3.3 已发布——修复一键安装运行链路（ClamAV 病毒库网络与健康检查、PgBouncer 6432 端口对齐、nginx `/api/` 反向代理），CI 调整为仅手动触发并完成真实一键安装验证；v1.3.2 已发布——新增一键安装脚本 `deploy/scripts/install.sh`（生成随机密钥 `.env`、构建启动 14 服务 Compose 栈、健康检查、数据库迁移、对象存储初始化与模型种子）与安装教程，同步文档、OpenAPI 与静态站点，静态站点聚焦已发布能力与版本记录；v1.3.1 已合并 `main`（`41dc65c`）；在 v1.3.0（视频导出：20 个国内外平台预设、1080p/2k/4k/5k/8k、7 种比例、fps 1–120 与源帧区间、`cover/contain`、文字叠加烧录、AI 显式标识 + 隐式元数据、`render.export`/`worker-render`；语音字幕/文字叠加：`purpose="video"` 上传、`captions.transcribe`/`worker-audio`、ASR `asr_mock`/`asr_openai`、`erik_video_text_overlay` CRUD/PATCH 拖拽，迁移 `0005_video_export_captions`）与 v1.2.1（全部 P1 缺陷修复、`erik_` 表前缀迁移 `0004_prefix_erik`、G1 计费核心）基础上，新增 8 项平台级业务关停开关（`erik_feature_switch`，迁移 `0006_feature_switches`，38 逻辑表 + 2 分区、29 RLS；`registration`/`tenant_creation`/`member_invite`/`file_upload`/`llm_generation`/`asr_captions`/`video_export`/`billing_hold`；`GET/PATCH /api/v1/admin/switches`、`GET /api/v1/system/switches`；关闭返回 503 `FEATURE_DISABLED`）；规划基线（本文件、DDL、API、Celery 任务、模型网关、模式配置、PM 评审 r1–r4、两轮架构评审与就绪清单、范围冻结、67 项任务拆解）；后端生产内核第一阶段（F1–F12、M1–M6、P1–P7、A1–A2）与 v1.2.0 增量（全局限流/缓存加固、MinIO/oss 双存储、Anthropic/Gemini 适配器与 10 家国内外预设、管理端密钥配置、SVG 架构/功能/请求周期/生命周期图、功能深拆与 v1.4–v1.6 125 项任务规划（第六轮新增 X3 并宣布候选池冻结，其中 23 项 P2 为 Phase 2/3 backlog））；静态官网（`site/`，中英文 12 页，已同步 v1.3.7，聚焦已发布能力与版本记录）；Docker 部署（`backend/Dockerfile`、`deploy/compose/` 14 个服务、`deploy/site/`、`docs/deploy/docker.md`）；项目宠物与中英文 README；Apache-2.0；Cinetic 发布影片（`docs/media/cinetic/`，见 [ADR-0006](adr/0006-cinetic-motion-design.md)）。
- **进行中**：125 项任务按 [development-plan.md](development-plan.md)（v1.4–v1.6，Iter 0 + 6 个两周迭代 + 春节缓冲，2026-12-28 → 2027-04-02；v1.6 主线 102 项，Phase 2/3 backlog 23 项；候选池冻结）推进：X1 SPIKE-0 Walking Skeleton/技术验证、X2 GOV-0 Iter 0 启动治理与 X3 客户验证/成本定价（P0 前置）、A3–A12 资产/媒体网关/大文件/批量导入版权库/全局搜索/导入迁移、G2–G12 生成流水线/计费接线/Provider 回调、R1–R15 审片/多镜头渲染/字幕/通知/视觉一致性/多候选/时间线/协作/通知渠道/实时协作（R14 前移 P1）、O1–O15 运营运维/数据生命周期/告警值班/模板库/客户成功/试点运营包/审批流、FE1–FE11 前端工作台、Px7 前端交付与 CI/CD 基座、Px8 产品分析、Px9 UX 设计系统/可访问性/UAT、Px10 法务合规与数据保护治理、Px11 多语言、Px12 白标/自定义域、Px13 开发者门户、S1–S11 安全/服务账号与出站 Webhook/AI 合规备案/企业 SSO/KMS/数据驻留、L1–L8 适配器/真实审核/模型评估/模型生命周期、T1–T9 基础设施/HA-DR/媒体播放/多租户公平调度/BI、Px1–Px6 文档站点、D1–D9 债务/幂等 outbox/渐进发布/质量与发布工程、B1–B5 商业化/计费运营/商业运营扩展/财务自动化（G1、R5a 已交付；T1 部分完成——`worker-audio`/`worker-render` 已上线；S5 仅 `/me` 平台管理员标记并入 FE10b）；`deploy/compose/.env.example` 仍缺 v1.2+ 新增键待补（D5，当前环境编辑受限）。
- **文档**：文档导航见 [README.md](README.md)，架构见 [architecture.md](architecture.md)，功能见 [features.md](features.md)，功能深拆见 [feature-breakdown.md](feature-breakdown.md)，开发规划见 [development-plan.md](development-plan.md)。

## 1. 不变的原则

- 一套内核，三种皮肤：`tenant.type = personal | team | enterprise`，差异由 `plan.features` + `tenant.settings` + 前端皮肤决定。
- 镜头 Shot 是核心聚合根：生成、审核、版本、成本都挂在 shot 上。
- 每一步输入输出落库、幂等、可单镜头重跑。
- 第一版不做全自动闭环：人工审核点是产品能力，不是补丁。
- 一致性四层：资产 ID 绑定 → 参考图注入 → 轴线/站位约束 → 生成后校验（MVP 规则校验 + 人工确认）。
- 合规是默认值：内容审核门禁、AI 生成标识、授权留痕不可由租户关闭。
- 安全是默认值：租户隔离（应用层 + RLS）、最小权限、上传校验、计费服务端计算。

## 2. 模块边界（模块化单体）

后端 `backend/app/modules/`：

| 模块 | 职责 | 关键表 |
|---|---|---|
| auth | 注册登录、JWT 会话、邮箱验证、找回密码、邀请/重置 token、限流 | erik_app_user, erik_user_session, erik_auth_token, erik_tenant_invite |
| tenant | 租户、成员、角色、套餐权益 | erik_tenant, erik_tenant_member, erik_plan, erik_subscription, erik_quota_usage |
| project | 项目、剧集、项目成员、预算 | erik_project, erik_episode, erik_project_member |
| script | 剧本导入、结构化、确认 | erik_episode.script_raw / structured_script |
| storyboard | 场景、镜头、分镜表、排序复制、资产绑定、批注、对白行 | erik_scene, erik_shot, erik_shot_comment, erik_shot_dialogue |
| asset | 资产库、版本、参考图、标签、派生媒体、引用保护、授权记录、上传（presign + 扫描） | erik_asset, erik_asset_version, erik_asset_consent, erik_upload |
| moderation | 内容安全审核门禁、人工复核队列 | erik_moderation_record |
| generation | 模型网关（多供应商接入/配置/路由/计价）、任务与调用记账、状态机、缓存复用 | erik_generation_task, erik_generation_attempt, erik_provider, erik_provider_model, erik_provider_credential, erik_model_route, erik_model_price |
| continuity | 连续性与轴线校验 | erik_generation_task(kind=continuity_check) |
| review | 审片队列、审批、镜头版本 | erik_review, erik_shot_version |
| render | 字幕、FFmpeg 合成、AI 标识、导出 | erik_render_job |
| billing | credits 账本、预扣、预算、估费、配额 | erik_billing_account, erik_credit_ledger, erik_credit_hold |
| notification | 站内通知、邮件偏好 | erik_notification |
| audit | 审计日志（只追加） | erik_audit_log |

约束：

- 模块之间只通过 service 函数调用，不跨模块直接写表；Celery task 也只调 service。
- 每个模块 `router.py / service.py / models.py / schemas.py`；跨模块编排在 service，不塞进 router。
- 外部模型调用只在 `providers/`（ProviderAdapter），业务代码不 import 任何厂商 SDK。
- 异步任务在 `workers/tasks/`，薄封装：校验参数 → `with_tenant` → 调 service → 发布进度事件。
- 数据库连接角色非表 owner、无 `BYPASSRLS`；每事务 `SET LOCAL app.tenant_id`（RLS 第二道防线）。
- 平台管理员（`/admin/*`）与租户管理员分离；平台人员访问租户数据需 break-glass 临时授权并写独立审计。
- 网络入口：nginx 是唯一入口，app/worker/PG/Redis/RabbitMQ/MinIO 端口不对公网；uvicorn `forwarded-allow-ips` 只信 nginx 内网 IP；限流/审计的真实 IP 只信可信代理的 `X-Forwarded-For`。
- 仓库结构：`backend/app/{main.py, core/, modules/<m>/{router,service,models,schemas}, providers/{base,registry,adapters}, workers/{celery_app,tasks}}`、`backend/{tests,alembic}`、`frontend/src/{views,components,api,stores,composables,i18n}`、`deploy/{compose,nginx}`、`docs/adr`。
- 工具链：uv + ruff + mypy + pytest、pnpm + vite + eslint、pre-commit；`orjson`、`httpx`、`structlog`、`Testcontainers`。
- 配置与权益：`PlanFeatures` / `PlanLimits` 用 Pydantic 模型校验写入；`entitlements.resolve(tenant)` 统一读（Redis 短缓存 + 版本失效）；路由解析只在 service 做一次并写任务快照。
- API / 任务约定：统一错误体 `{code, message, request_id}`、cursor 分页、`X-Request-Id`、幂等中间件；OpenAPI 导出进 CI 并生成 TS client；Celery task 只传 id，业务在 service。
- 测试分层：单元（状态机/规则）→ 集成（Testcontainers：PG/RabbitMQ/Redis/MinIO）→ 安全套件 → provider 契约（fixture + mock adapter）→ E2E 冒烟（登录→分镜→mock 生成→审片→导出）。

前端 Vue3 + TS + Pinia：

- `views/studio`：分镜表、镜头详情、资产库、审片队列、成本看板（MVP 主皮肤）。
- `views/quick`（P1）：向导皮肤，只调同一套 API。
- `views/admin`（P1 末 / P3）：成员权限、审核队列、任务排障、审计、模型路由。
- 组件库定为 Naive UI；服务器状态用 TanStack Query，Pinia 只管会话/UI；`runtime config.js` 支持私有化；SSE 客户端（ticket 重连 + 事件 id 去重 + REST 兜底）。

## 3. 模型网关 ProviderAdapter

```python
class ProviderAdapter(Protocol):
    capabilities: AdapterCapabilities          # 时长/画幅/参考图数量/是否 webhook/成本单位

    def generate_text(self, req: TextReq) -> ProviderResult: ...     # LLM 结构化/分镜
    def generate_image(self, req: ImageReq) -> ProviderResult: ...   # 同步（≤60s）
    def generate_tts(self, req: TtsReq) -> ProviderResult: ...       # 同步
    def submit_video(self, req: VideoReq) -> SubmitResult: ...       # 两段式：立刻返回 provider_job_id
    def poll(self, job_id: str) -> PollResult: ...                   # pending / succeeded / failed
    def fetch(self, job_id: str) -> ProviderResult: ...              # 下载结果
    def cancel(self, job_id: str) -> None: ...
    def moderate(self, kind: str, content: bytes | str) -> ModerationResult: ...  # 内容审核
```

- `req` 统一含：prompt, negative_prompt, seed, ref_images（预签名 URL 或字节）, params, timeout。
- `ProviderResult`：output storage_key/url、raw、duration_ms、cost_amount、model。
- 每次调用前写 `generation_task`（status=queued），完成后回写 output/cost/error；审核结果写 `moderation_record`；原始大报文写 MinIO（`provider_raw_key`），PG 只存摘要。
- 模型接入与配置（DB 驱动，详见 `docs/model-gateway.md`）：`provider`（adapter/base_url/credential_ref/config）→ `provider_model`（kind/capabilities/defaults/params_schema）→ `model_route`（tenant? × kind × purpose × priority，形成 fallback 链）→ `model_price`（挂在 provider_model 上按生效时间版本化）；租户 BYOK 存 `provider_credential`（密文、只写不读）。新增供应商 = 新 adapter 类 + 后台配置，不改业务代码。
  - purpose 示例：character_sheet / scene_layout / main_shot / transition / voice / script_structure / storyboard / moderation_text。
- 解析与 fallback：服务端按租户路由覆盖全局解析候选链；参数合并 `model.defaults ← route.params ← 请求参数`（`params_schema` 白名单）+ `capabilities` 校验；候选链/合并参数/取定单价写 `input_snapshot`；transient 失败或熔断打开按 priority 尝试下一候选（最多 2 次），`content`/`moderation_blocked`/`invalid` 不 fallback。
- **两段式视频**：`video.submit` 拿 `provider_job_id` 即返回（写 `next_poll_at`/`deadline_at`），`providers.poll_jobs`（beat 每 10s）扫到期作业轮询，完成后入队 `video.finalize`；provider 支持 webhook 的优先回调（验签）。worker 不 sleep 等结果。
- 能力声明与归一：路由前用 `capabilities` 校验时长/画幅/参考图数量；入参/出参媒体统一归一（图片尺寸格式、视频编码容器、音频采样率 48k）。
- 失败分类：`transient`（超时/429/5xx → 重试）、`content`（审核拦截 → 不重试，转人工）、`invalid`（参数错 → 不重试）。
- 成本：每次调用写 cost_amount（供应商价，numeric(18,6)）+ cost_credits（对内扣费）；单价读 `model_price` 表（按生效时间版本化），估费、hold、对账、毛利共用。
- 安全：prompt 不含密钥；用户文本与指令分离；输出按 JSON Schema 校验；拉取供应商结果 URL 走域名白名单（防 SSRF）；API Key 存环境变量/KMS，可轮换。

## 4. 关键实现取舍（已定）

1. 租户模型：`tenant.type` 三种类型同一张表；personal 租户注册时自动创建并加 owner。
2. 资产统一表：不分 character/scene/prop/costume/style 五张表，`asset.asset_type` + `attributes jsonb` 区分；参考图挂 `asset_version.ref_images`。
3. 镜头字段结构化：按需求字段落列；character_ids/prop_ids/costume_ids/ref_image_ids 用 `uuid[]`，绑定 API 校验存在且属于本租户。
4. 镜头版本：每次生成成功或人工保存产生 `shot_version` 快照（含 outputs）；`shot.current_version_id` 指向当前版；审片绑定 version_id。
5. 审片：MVP 一条 review 对应一个 target + version；驳回需 `reason_code`；多级审批 Phase 3 加 `review_action` 表，不改 review 主体。
6. 连续性校验结果复用 `generation_task(kind=continuity_check).output`，不单建表。
7. 进度推送：状态变更后 publish 到 Redis channel `project:{id}:events`，API 进程 SSE 订阅转发；不引 WebSocket 集群。
8. 预算：project/episode/shot 三级 `budget_credits`；入队前用估费接口 + 已耗 ≤ 预算，否则 409 BUDGET_EXCEEDED（`force=true` 需 producer+ 并写审计）；80%/100% 写通知；账本只追加。
9. 对象存储：走 **S3 兼容协议**，支持 MinIO 或自研 [erikwang2013/oss](https://github.com/erikwang2013/oss)（`S3_ENDPOINT` 可切，path-style；上传签名支持 presigned POST policy 或 presigned PUT，`S3_PRESIGN_MODE=post|put`）；前端直传限类型/大小、key 服务端生成；`upload` 表跟踪扫描与审核状态，`ready` 才可被引用；输出 key 规范 `tenants/{tid}/projects/{pid}/shots/{sid}/{kind}/{task_id}.{ext}`。
10. 部署：docker compose 起步（postgres, redis, minio, api, worker-*, beat, web, nginx）；后续 K8s 只换编排层。PG/Redis/MinIO 不暴露公网。
11. 合规门禁：输入（剧本/分镜/参考图/prompt）与输出（关键帧/视频/配音/成片）都过审核并写 `moderation_record`；blocked → 任务 failed `moderation_blocked` + 人工复核队列。
12. AI 标识：导出 MP4 强制显式水印/角标（文本可配）+ 隐式元数据（工具、render_job_id、内容编号）；`render_job.params.ai_label` 记录实际标识。
13. 授权留痕：`asset_consent`（likeness/voice/copyright）；绑定与生成前校验 valid 授权，缺失 422 `CONSENT_REQUIRED`。
14. 账号安全：Argon2id；access 15min；refresh 轮换 + 重用检测（`user_session`）；一次性重置 token；登录限流；敏感操作二次验证；管理员 2FA；Cookie 模式 CSRF。
15. 上传安全：POST policy、magic bytes、大小/像素上限、拒 SVG/HTML、ClamAV 扫描、图片重编码去 EXIF、私有桶 + 短 TTL 签名 URL。
16. 授权隔离：`tenant_id` 只来自认证上下文；对象级授权；RLS 第二道防线（MVP 即建）；跨租户 404 测试进 CI；Redis key/Celery payload 带 tenant 并复核；禁止 mass assignment。
17. 计费幂等：`credit_ledger` 对 `(task_id) where kind='consume'` 唯一；余额更新行锁同事务；价格只由服务端计算。
18. 软删除与回收站：project/episode/scene/shot/asset 加 `deleted_at`；列表默认过滤；保留期（默认 30 天）后 beat 物理清理。
19. 通知：任务失败/成功、待审、驳回、预算告警 → `notification` + 邮件；审片批注写 `shot_comment`（支持 timecode）。
20. 审计只追加：登录/失败登录、权限变更、审批、重跑、导出下载、计费调整、模型路由、数据删除；含 actor/IP/request_id/user_agent；无删除 API。
21. 对白行结构化：`shot_dialogue`（说话人/音色/文本/情绪）；TTS、字幕按行消费；`shot.dialogue` 仅作展示拼接。
22. 输入快照：`generation_task.input_snapshot` 冻结 prompt/负向词/参考图版本/params；`render_job.shot_versions[]` 冻结渲染版本；worker 只读快照。
23. 乐观锁与锁定：`shot.rev` + `If-Match`（冲突 409 STALE_WRITE）；`shot.locked` 防重新生成/批量替换覆盖人工定稿。
24. 资产引用保护：被引用资产禁删（409 ASSET_IN_USE）；切换 current_version 返回 `affected_shots`；`asset.tags` 标签与引用计数。
25. 配额入口执行：存储配额（presign）、租户 queued+running 任务上限、剧本字符数、`max_shots_per_episode`、每日消费上限；超限 409，冻结 403。
26. 新手可出片：注册后 seed 示例项目（1 集 3 场景 6 镜头 + 预置风格/角色资产）。
27. 运行期安全：Celery 仅 JSON 序列化（禁 pickle）；Redis 认证不暴露公网；FFmpeg 沙箱（无网络、`-protocol_whitelist file,pipe`、固定版本、资源上限）；图片解析限像素。
28. token 收口：JWT `kid` 双密钥轮换；`app_user.auth_version`（改密/禁用/重置即失效旧 access token）；`auth_token`/`tenant_invite` 只存哈希、单次、短 TTL；找回密码统一响应；登录渐进延迟 + 验证码；邮件 SPF/DKIM/DMARC。
29. 内部权限与审计防篡改：`/admin/*` 仅平台角色 + break-glass 审计；应用 DB 角色对 `audit_log` 仅 INSERT；迁移/应用/只读三角色 + `statement_timeout`；CI gitleaks。
30. 成本与缓存护栏：失败/取消也记 provider 实际成本（admin 毛利看板）；缓存命中校验源任务审核 passed 且 `policy_version` 一致。
31. SSE 用一次性 ticket（access token 不放 URL）；通知邮件与下载文件名转义；日志脱敏覆盖 provider 原始响应中的 PII。
32. 计费预扣：入队同事务锁 `billing_account`、校验 available（余额 − held − 预算已占）并写 `credit_hold`；成功结算（扣款 + ledger consume + hold→settled），失败/取消/审核拦截/缓存命中释放；reaper 释放遗留 hold；`billing/summary` 返回 balance/held/available。
33. 权限即时生效：成员移除/降权/租户冻结时自增目标用户 `auth_version`，旧 access token 立即 401；refresh 重新校验成员关系与角色。
34. 幂等语义：`generation_task.idempotency_hash` 存请求体 hash，同 key 不同 payload → 409 IDEMPOTENCY_CONFLICT。
35. 存储生命周期：生成产物计入 `storage_bytes`；保留最近 N 版、失败/取消产物 TTL 7 天、孤儿清理、旧版本归档（beat `storage.lifecycle_cleanup`）。
36. 整集预检：`POST /episodes/{id}/preflight` 返回 blockers + estimated_credits + available（纯读）。
37. 安全基线进 CI 门禁：权限矩阵、跨租户 404、RLS 连接池上下文泄漏、限流/幂等/预扣并发（PR 必跑）；上传攻击/FFmpeg 沙箱（夜间）；备份恢复演练（每周）。
38. 队列选型：Celery + **RabbitMQ** broker；Redis 只做缓存/限流/SSE pubsub/信号量/锁（开认证、不暴露公网）。
39. 两段式 provider 任务：`video.submit` → `providers.poll_jobs`（beat 10s，Redis 锁单实例）→ `video.finalize`；字段 `provider_job_id/next_poll_at/deadline_at`；worker 不 sleep 等长任务。
40. 媒体网关：对外统一 `GET /media/{key}?t=...` 短时签名（支持 Range、下载审计、上传代理），MinIO 只在内网；大对象不进 PG（原始报文走 `provider_raw_key`/`raw_key`）。
41. 数据层：PG18 + `uuidv7()` 主键；`cost_amount numeric(18,6)`；`model_price` 表；数组列 GIN 索引；`generation_task_one_active_uq`（同镜头同阶段单活跃任务）；版本号在父行锁内取号。
42. RLS 连接三分：app（非 owner、RLS 生效、事务内 `SET LOCAL app.tenant_id`）、platform（BYPASSRLS，只给 `/admin/*` + break-glass）、migration；PgBouncer transaction pool；RLS 策略纳入 Alembic 迁移。
43. Preflight 单一校验器 `validate_episode(episode, action)` 同时服务 preflight/generate/render/batch-rerun；流程策略集中在 `flow_policy.py`。
44. 可观测性：request_id/trace_id 从 HTTP 透传到 Celery headers；structlog JSON + OpenTelemetry + Prometheus + Sentry；关键指标（队列深度/任务时长/失败率/provider 延迟/hold/consume）告警。
45. 前端工程：服务器状态用 TanStack Query，Pinia 只管会话/UI；定一个组件库；OpenAPI 生成 TS client；vue-i18n 第一天接；分镜表虚拟滚动。
46. 仓库结构 monorepo（`backend/` 双入口、`frontend/`、`deploy/`、`docs/adr/`）；import-linter 强制模块边界。
47. 渲染分阶段：normalize → concat → mix_audio（loudnorm）→ subtitles → label → upload，中间产物可续跑/局部重渲染；`render_meta` 记录 ffmpeg/字体/模板版本。
48. 通知先落库再投递（邮件按 id 幂等）；SSE 仅尽力推送（事件带递增 id 去重），丢失由客户端重连 + REST 拉快照兜底。
49. 多模型接入配置：`provider` + `provider_model` + `provider_credential` + `model_route` + `model_price` 五表；DB 驱动 + Redis 缓存（配置变更版本号失效）；租户路由覆盖全局；新增供应商 = adapter 类 + 配置，不改业务代码。
50. 路由解析与快照：服务端解析候选链（kind×purpose×priority）、参数合并（`params_schema` 白名单，未知参数 422）、`capabilities` 校验；候选链/参数/取定单价写入 `input_snapshot`；客户端不能指定 provider/model。
51. fallback 与熔断：transient 失败或熔断打开 → 尝试下一候选（≤2 次）；`content`/`moderation_blocked`/`invalid` 不 fallback；Redis 按 `(provider, provider_model)` 熔断；后台连通性测试与路由预览。
52. 凭据：平台 `provider.credential_ref`（env/KMS/Vault）；租户 BYOK `provider_credential`（KMS 信封/AES-256-GCM 密文、只写不读、worker 内存解密）；`base_url` 仅 https + 白名单、禁内网；配置变更全审计；feature `byok` / `custom_model_route`。
53. 计价：`model_price` 挂 `provider_model` 按 `effective_from` 版本化；任务创建时取定单价写入快照，估费 / hold / 结算 / 毛利同口径。
54. 调用记账：`generation_attempt`（task_id + attempt_no 唯一）记录每次 provider 调用（provider_model_id、provider_job_id、next_poll_at、deadline_at、成本、耗时、错误、raw_key）；`generation_task` 只留逻辑作业与汇总（current_attempt_no、最终 provider/model、cost 汇总）；poll/finalize 按 attempt 走。
55. 陈旧结果：任务快照记 `shot_rev`；finalize 时若 `shot.rev` 变化或 `shot.locked` → 新 `shot_version` 标 `stale=true`，不更新 `current_version_id`、不推进状态，仍按成功结算并通知；一致才正常推进。
56. 计费差额：settle 以实际为准，实际 credits > hold 时差额从 available 扣；允许本任务把余额扣为负（仅限差额），随后阻断该租户新任务并告警。
57. 并发配额 DB 为真相源：创建任务事务内按租户 count(queued+running) + advisory lock 校验；Redis 只做限流/缓存，不承载配额。
58. PgBouncer transaction + SQLAlchemy 2 同步 + psycopg3：连接 `prepare_threshold=None`（禁用服务端 prepared statement 缓存）；`SET LOCAL app.tenant_id` 严格在事务内。
59. 媒体网关定型：nginx `secure_link`（HMAC 绑定 key + 过期 + 方法）+ internal redirect 到 MinIO；上传经同域 nginx 代理；不用每请求回源 API 的 `auth_request`。
60. 派生媒体：`asset_version.derivatives` 与 `shot_version.outputs` 增 `thumb / poster / preview`（H.264/AAC 可播预览）；`media.derive` 低优先级异步生成，不阻塞状态机，不参与缓存键。
61. `providers.poll_jobs`：asyncio + httpx 并发池、时间预算 ≤5s、`FOR UPDATE SKIP LOCKED` 分批；并发作业 >200 再拆独立 poller 或接 provider webhook。
62. 分区与运维：`audit_log` 按月 RANGE 分区（PK 含 `created_at`）；备份恢复后跑 `storage.reconcile`；`provider_credential.key_version` 支持 KMS 轮换。
63. 代理与转发头可信：nginx 唯一入口、app 端口不对公网；`forwarded-allow-ips=<nginx 内网 IP>`；限流/审计真实 IP 只信可信代理 `X-Forwarded-For`。
64. 敏感账号变更：改邮箱需当前密码 + 新邮箱验证（`pending_email` + `change_email` token）+ 旧邮箱通知；改密/新设备登录发通知；JWT 校验 `alg` 白名单（禁 none）、`iss`、`aud`、`exp`、`kid`。
65. 软删作用域统一：按 ID 读取/引用软删资源一律视为不存在（404）；仅 `/trash` 与 `restore` 可见（需权限，校验父级未删/配额/重名）。
66. 载荷卫生：SSE 事件、`notification.payload`、`audit_log.meta` 只放实体 id 与状态，不放签名 URL/token/PII。
67. 数据导出安全（P1）：重新认证 + 后台生成 + 一次性短 TTL 签名下载 + 审计 + 过期清理。
68. token/签名 URL：ticket/invite/share token ≥256-bit 随机、只存哈希、按 IP 限流；media token TTL ≤10min 绑定 key+method+exp；日志脱敏覆盖签名 URL。
69. SSRF DNS rebinding 加固：BYOK `base_url` / 结果 URL 解析后校验所有 IP、连接固定到校验过的 IP、禁重定向、连接层再校验。
70. 独立生成资产隐式 AI 标识：关键帧/视频/音频单文件写 XMP/EXIF/mp4 metadata（工具、task/attempt id、内容编号）；显式水印按配置，成片强制。
71. 留存清理补齐：`prompt`/`input_snapshot`/`provider_raw_key`/`raw_key`/派生预览按保留期清理；审计按合规期限归档。
72. CI/供应链收口：PR 必过检查、分支保护、镜像只从受信分支构建、依赖升级周期（lock 文件本地保留、不入库）。
73. PoC 先行（W1 头两天）：PG18 + PgBouncer + psycopg3（`uuidv7()`、分区表 RLS、GIN/部分唯一/`SKIP LOCKED`、`prepare_threshold=None`）——失败退 PG17 + 应用层 UUIDv7；nginx 媒体网关（`secure_link` + internal redirect + presign 代理 + Range）——失败临时 API 流式代理（仅 PoC）；Celery + RabbitMQ 两段式（acks_late 重投、`SKIP LOCKED` 轮询、beat 单实例锁、SSE ticket 重连）。
74. 架构护栏进 CI：`import-linter` 模块边界（`providers/` 不 import modules、modules 不 import 厂商 SDK）；扫描 `pg_class`/`pg_policy` 确认每张 `tenant_id` 表有 RLS；OpenAPI 变更需确认且 TS client diff 为空；Alembic 单头并在含 RLS 的测试库跑通；compose 无明文密钥、镜像非 root。
75. 扩容阈值（到点才演进，现在不动）：异步 provider 作业 >200 或 poll 延迟 >30s → 独立 poller / provider webhook；单集 >80 镜头或渲染 >10min → `normalize_shot` 并行 fan-out；`generation_attempt` >5000 万行 → 分区归档；报表 p95 >300ms → 读副本；SSE 单实例 >2k 连接 → 独立 SSE 网关；对外可靠投递 → outbox；模型网关成为独立诉求才拆服务。原则：先加 worker/队列 → 再分区/读副本 → 最后拆服务。
76. 实现约定：仓库结构 monorepo（见 §2）；uv/ruff/mypy/pytest + pnpm/vite/eslint；`PlanFeatures`/`PlanLimits` Pydantic 校验 + `entitlements.resolve` 统一读；错误体/cursor 分页/X-Request-Id/幂等中间件；组件库 Naive UI；`runtime config.js` 私有化配置；测试五层（单元 → Testcontainers 集成 → 安全套件 → provider 契约 → E2E 冒烟）。
77. Motion design 接入（[ADR-0006](adr/0006-cinetic-motion-design.md)）：评估 Leonxlnx/cinetic（MIT 技能包，非视频模型）。方案 A（当前交付）：dev 分支用 Cinetic Studio 外部产出 21.5s 发布片（Python/Skia，原创合成配乐，不用 Remotion kit），产物与源码存 `docs/media/cinetic/`；方案 B（Phase 2）：产品内 `worker-motion` 沙箱模板渲染（片头/片尾/章节卡，Skia + FFmpeg，接入 `generation_task`、审核、AI 标识、计费）；方案 C（Phase 3）：沙箱化 coding agent（Agent Studio）生成定制片，需无网络/非 root/硬限额/人工审片，Remotion 与音乐许可商用前法务确认。
78. 工程决策更新：API 全部业务接口 `/api/v1`（仅增量变更，破坏性变更开 `/api/v2`，响应头 `X-API-Version: v1`，`/healthz` `/readyz` `/metrics` 豁免）；数据库访问统一 SQLAlchemy 2 同步 + psycopg3（不采用 asyncpg，`prepare_threshold=None`）；`uv.lock` 等 lock 文件本地保留、不入库；Docker 构建用 `uv sync --no-dev` 不依赖 lock；静态官网与开发规划文档只存在于 dev 分支。

## 5. 实现顺序

基础设施（compose、Alembic、RLS/租户上下文、auth + 会话 + 限流）→ tenant/project/episode → upload（presign + scan）→ script → storyboard → asset + consent → generation（provider + mock）→ keyframe（含审核门禁）→ video/tts → moderation 队列 → review → continuity → render（含 AI 标识）→ billing（估费/账本/预算告警）→ notification → 前端各页 → 安全专项（跨租户测试、攻击用例、备份演练）。

先打通一条竖线（1 个镜头 keyframe，含审核与扣费）再横向铺，避免「CRUD 全写完、最后发现生成链路不通」。

## 6. MVP 排期（9 周计划 + 1 周缓冲 = 10 周）

假设：后端 2、前端 1、产品/AI 1；若 1–2 人，按 1.5–2 倍拉长。
范围以「MCN 专业模式（P0）」为主皮肤；C 端向导、企业能力不在 MVP。

> 项目管理：W1 把 `pm-additions.md` / `pm-additions-r2.md` 第 6 节验收清单写成可执行用例；W6 末冻结 MVP 范围（新增需求须写明替换掉哪个已排期项）；W7 起 1 家种子 MCN 试点并记录容量/成本基线；每周五演示当周可运行结果。

| 周 | 后端 | 前端 | 周验收 |
|---|---|---|---|
| W1 | 头两天 PoC（PG18+PgBouncer+psycopg3 / nginx secure_link 媒体网关 / Celery+RabbitMQ 两段式）、仓库脚手架（monorepo + import-linter + 工具链 uv/ruff/mypy/pnpm/vite）、docker-compose（含 RabbitMQ、媒体网关占位）、PgBouncer + psycopg3 配置（`prepare_threshold=None`）、Alembic/DDL（PG18/UUIDv7/RLS/模型接入表 provider·provider_model·provider_credential·model_route·model_price·generation_attempt·audit_log 月分区）、租户上下文、PlanFeatures/PlanLimits 校验 + entitlements.resolve、auth 全闭环（注册/登录/验证/找回/refresh 轮换/会话/auth_version/token 哈希/邀请/限流/成员变更即时失效/改邮箱双验证/JWT 全量校验）、代理与转发头可信配置（`forwarded-allow-ips`）、统一软删作用域（按 ID 404）、安全头、tenant/project/episode/scene/shot CRUD（软删 + `shot.rev` 乐观锁）、OpenAPI 导出 + TS client、CI 安全门禁骨架（权限矩阵/跨租户/RLS 池化泄漏/预扣并发 + 分支保护）与架构护栏（import-linter/RLS 覆盖扫描/Alembic 单头/OpenAPI diff） | 登录/注册/找回密码、项目列表、剧集页 | 能注册登录、建项目→剧集→场景→镜头并在表格里编辑；跨租户 404 用例通过；PoC 结论落 ADR |
| W2 | LLM adapter + `script.structure_episode`（按场景分块 + 输入/输出文本审核）、结构确认 API、`storyboard.generate_scene`、分镜表排序/复制/批量更新 | 剧本导入与结构化确认页、分镜表页（改景别/运镜/动作/对白） | 输入一集剧本 → 确认结构化 → 生成可编辑分镜表 |
| W3 | 媒体网关（nginx `secure_link` HMAC 绑定 key+过期+方法、TTL ≤10min、Range、internal redirect、上传代理；MinIO 仅内网）、上传（presign policy + 存储配额、magic bytes、ClamAV、去 EXIF、`upload.scan`）、asset + asset_version + 参考图 + tags + derivatives、引用保护（被引用禁删/换版返回 affected_shots）、授权记录 asset_consent、shot 资产绑定校验、状态 draft→storyboard_ready→assets_bound | 资产库页（标签/搜索）、镜头资产绑定面板、授权登记 | 角色/场景/道具/服装可上传参考图（恶意文件被拒）并绑定到镜头；缺授权被拒；删引用资产被拒；媒体经网关可访问 |
| W4 | ProviderAdapter 接口（含两段式 submit/poll/fetch 与 capabilities）+ adapter 注册表 + mock + 1 家图像模型、路由解析/快照/能力校验、模型接入后台 API（provider/model/route/price CRUD + 路由预览 + 连通性测试）、generation_task + `input_snapshot` + `idempotency_hash` + `one_active` 唯一约束 + `generation_attempt` 调用记账、陈旧结果 stale 处理、并发配额 DB 校验、`media.derive`（thumb）、SSRF 加固（解析后校验所有 IP + 固定连接 IP、禁重定向）、关键帧隐式 AI 元数据、SSE/通知载荷卫生（无 URL/token/PII）、Celery + RabbitMQ 队列 + `with_tenant` + JSON-only 序列化、`shot_dialogue` 对白行、镜头锁定、配额校验（任务数/剧本字符/镜头数）、生成产物计入存储配额、keyframe 任务（含输入/输出审核门禁）、状态机 CAS、单镜头重跑、失败重试、SSE 进度 | 镜头详情页（生成/重跑/任务进度/对白行） | 单镜头关键帧异步生成，审核阻断有留痕，失败可重跑；快照/锁定/配额/幂等/单活跃任务/路由解析/attempt/stale 用例通过 |
| W5 | 1 家视频模型（图生视频，两段式 `video.submit`/`providers.poll_jobs`/`video.finalize`，poll 并发池 + SKIP LOCKED）、1 家 TTS、transient fallback（按候选链切下一模型）、`model_price` 定价 seed、成本记录（attempt 汇总）、估费接口、credit 账本（唯一扣费索引 + `credit_hold` 预扣/结算/释放 + 差额结算规则）、项目/剧集预算拦截与 80%/100% 告警、产物隐式 AI 元数据（video/audio）、input_hash 缓存复用 | 成本展示、任务队列页、估费确认 | 镜头产关键帧→视频→配音，费用入账不重复扣、并发不超扣，超预算阻断，告警可见；长视频轮询不占 worker；候选 fallback 生效 |
| W6 | review 队列与审批（驳回 reason_code、批注 API）、shot_version 快照、规则版连续性校验、字幕生成（按对白行）、整集 preflight（blockers + 预估 credits）、渲染分阶段（normalize/concat/mix/subtitle/label/upload）+ `render_meta`（ffmpeg/字体/模板版本）、video finalize 派生 preview/poster（worker-media）、FFmpeg 单集合成（9:16 默认、视频+音频+字幕、AI 显式水印+隐式元数据、`render_job.shot_versions` 快照）、通知（站内+邮件）、SSE ticket 鉴权 | 审片队列页、批注、成片预览/下载、通知中心、preflight 确认 | 30 镜头单集从分镜跑到导出 MP4，导出含 AI 标识；渲染中改镜头不影响成片 |
| W7 | 批量重跑（选中镜头/阶段）、stale 任务回收（释放遗留 hold）/上传超时回收 beat、存储生命周期清理 beat（保留 N 版/失败产物 TTL/孤儿清理/prompt·原始报文·预览保留期）、失败日志完善、成本看板聚合、软删清理 beat、最小运营后台（任务重投/审核队列/模型接入配置页：供应商·模型·单价·路由·连通性测试·熔断开关）、真实 30 镜头压测 | 批量操作、成本看板、审核队列、错误提示打磨 | 真实单集跑通，记录跑通率/重跑成功率/单分钟成本 |
| W8 | 安全与合规专项：跨租户 IDOR 测试套件、上传攻击用例（伪装图片/超大/zip bomb/SVG）、并发预扣/扣费压测（20 并发不超扣）、attempt 汇总/stale 结果/hold 差额/Redis 重启不超并发/PgBouncer 压测、RLS 连接池上下文泄漏测试、幂等 key 冲突、每日上限冻结、限流验证、XFF 伪造/软删 404/改邮箱双验证/JWT 篡改/载荷 grep/DNS rebinding/单资产 AI 元数据、乐观锁/快照验收、token 复用与 auth_version 失效测试、平台 admin 隔离与 break-glass、audit_log 仅 INSERT、DB 三角色 + statement_timeout、FFmpeg 沙箱与 Celery JSON-only 验证、Redis 认证、gitleaks、日志脱敏抽查、备份恢复演练、备份加密、依赖/镜像扫描、审计覆盖、合规自查（审核门禁/AI 标识/授权）、CI 门禁固化 | 安全交互补齐（二次验证、会话管理）、演示流程走查 | 安全合规验收清单（pm-additions*.md 第 6 节）逐项通过 |
| W9 | 修复 + 部署文档、seed 套餐/模型路由、可观测性（structlog JSON + request_id/trace_id 透传 + Prometheus 指标 + Sentry）、监控告警（登录暴增/跨租户异常/消费异常/队列积压/预算触顶）、试运行 | 试运行反馈修复 | 验收演示 + 交接；冻结 Phase 2 backlog |
| W10 | 缓冲与上线：补充项回补、种子试点反馈修复、上线前检查 | 走查 | 正式上线 |

> M1=W2 末（剧本→分镜表）、M2=W4 末（单镜头关键帧闭环，含审核+扣费）、M3=W6 末（审片+导出+通知）、M4=W9 末（30 镜头验收 + 安全合规检查通过）。
> 第二轮补充项（对白行/快照/乐观锁/配额执行/运行期安全，约 4–6 人天）已拆入 W1/W3/W4/W6/W8；第三轮补充项（T1–T6 计费预扣/权限即时生效/CI 门禁/幂等 hash/存储生命周期/preflight，约 3–5 人天）已拆入 W1/W4/W5/W6/W7/W8；9 周计划无余量，W10 为缓冲/上线周，整体 10 周。

### MVP 明确不做

模型训练、多 Agent 自由对话、复杂剪辑时间线、支付/开票、多级审批、SSO/开放 API/私有化、多模型自动路由、跨项目资产推荐、C 端向导（P1）、企业能力（P2）、对口型 Lip-sync（P1 首选）、帧级批注（P1）、自建审核模型。

## 7. 验收指标（如何测量）

| 模式 | 指标 | MVP 测量方式（埋点） |
|---|---|---|
| 通用 | 单集 30 镜头端到端跑通率 | render_job 成功 / 发起总数；单镜头各阶段成功率由 generation_task 统计 |
| 通用 | 单镜头重跑成功率 | 重跑任务 succeeded / 重跑总数（不含 provider 全局故障） |
| 通用 | 审核拦截与误杀 | moderation_record blocked / 总数；人工复核改判率 |
| MCN | 单分钟成本 | credit_ledger consume 按 episode 汇总 / 成片分钟数 |
| MCN | 审片返工时长 | review 创建到 approved 的间隔；rejected → 新版本的间隔 |
| MCN | 资产复用率 | 被 ≥2 个镜头引用的 asset 数 / 总 asset 数 |
| MCN | 首次出片时长 | 项目 created_at → 首个 render succeeded |
| C 端（P1） | 首次出片时长、单条成本、次日留存、credits 转化 | 向导埋点 + 账本 |
| B 端（P2） | 权限审计覆盖率、审批流可配置、私有化周期、API 可用性 | Phase 3 定义 |

MVP 目标值（试运行校准）：单镜头首跑成功率 ≥ 70%、重跑后最终成功 ≥ 90%；30 镜头单集人工 ≤ 1 天；单分钟成本 ≤ 目标售价的 1/3。

## 8. 风险与对策（实现层）

| 风险 | 对策（落到代码/表） |
|---|---|
| 一致性不稳 | 绑定 API 校验（缺角色/场景直接拒绝）；参考图按 asset_version 注入；continuity_anchor（站位/轴线/方向）落 shot；规则校验 + 人工审片 |
| 成本失控 | 入队前估费 + 预算校验；同 input_hash 命中成功任务直接复用且不扣费；provider 单价表；batch rerun 限流；80%/100% 告警；熔断开关 |
| 全自动不可用 | 每个检查点都是可配置的人工步骤；C 端才默认自动通过；MCN/B 端默认停在 review_pending |
| 任务失败影响生产 | 状态机失败回退到对应阶段；任务幂等（idempotency_key 唯一 + claim CAS）；单镜头重跑；stale reaper；失败分类决定重试 |
| LLM 输出不稳定 | 结构化 prompt 带 JSON Schema + 服务端校验；按场景拆分；失败重试一次后标人工；分镜表可人工编辑兜底 |
| 供应商限流/故障 | 队列级 rate limit、指数退避重试；model_route 预留多 provider 优先级（Phase 2 自动切换）；熔断开关 |
| 内容违规 / 合规 | 输入输出双向审核门禁；AI 显式+隐式标识；授权留痕；人工复核队列；审计留痕 |
| 数据泄漏 / 越权 | `tenant_id` 只来自认证上下文 + 对象级授权 + RLS；MinIO 前缀隔离 + 短时签名；跨租户测试进 CI；日志脱敏 |
| 上传/生成滥用 | 上传类型与大小限制 + 扫描；生成接口用户/租户级限流 + 并发配额 + 每日上限；免费额度防刷 |
| 计费错误 | 价格服务端计算；ledger 唯一扣费索引；余额行锁；退款调整需权限 + 审计 |
| 数据丢失 | 软删除 + 回收站；备份加密 + 恢复演练；对象存储版本化/生命周期 |
| 并发编辑 / 版本漂移 | `shot.rev` 乐观锁 + `input_snapshot` + `render_job.shot_versions` 快照 |
| 队列洪水 / 盗号刷爆 | 入口配额执行 + 每日消费上限 + 冻结开关 + 并发配额 |
| 内部越权 / 审计被改 | 平台/租户管理员分离 + break-glass 审计 + audit_log 仅 INSERT + DB 角色分层 |
| worker 被恶意媒体攻击 | FFmpeg 沙箱（无网络/协议白名单/资源上限）+ 固定版本 + 图片像素上限 |
| 并发超扣 / 预算穿透 | `credit_hold` 入队预扣 + 余额行锁 + 20 并发压测进 CI |
| 权限变更延迟 / 存储配额失真 | 成员变更自增 `auth_version` 即时失效；生成产物计入 `storage_bytes` + 生命周期清理 |
| worker 被长任务占死 / 任务丢失 | 两段式 provider 轮询 + RabbitMQ broker + `deadline_at` |
| 媒体 URL 泄漏 / 私有化不可达 | 媒体网关短时签名 + MinIO 仅内网 |
| 重试/fallback 成本与错误不可追踪 | `generation_attempt` 逐次记账，task 汇总；attempt 指标进验收 |
| 旧结果覆盖新编辑 | 快照 `shot_rev` + `stale` 版本规则（不更新 current、不推进、通知） |
| 视频预览浏览器不可播 / 列表卡顿 | 派生 `thumb`/`poster`/H.264-AAC `preview`（`media.derive` 异步） |
| PoC 不达预期（PG18/PgBouncer/secure_link/RabbitMQ） | 备选已定：PG17 + 应用层 UUIDv7；临时 API 流式代理（仅 PoC）；独立 poller 容器 / provider webhook |
| 限流被伪造 XFF 绕过 / 账号被接管 | nginx 唯一入口 + `forwarded-allow-ips`；改邮箱双验证 + 旧邮箱通知；JWT 校验 alg/iss/aud/exp |
| 软删数据泄漏 / 导出批量泄漏 / 载荷带签名 URL | 软删按 ID 404；导出重认证 + 一次性签名 + 审计；SSE/通知/审计只放实体 id 与状态 |

## 9. 迭代路线

- **Phase 1（W1–W9，MVP）**：最小生产闭环 + 审核门禁 + AI 标识 + 授权留痕 + credit 账本 + 三级预算 + 安全基线；P0 MCN 专业台。
- **Phase 2（W11–W20）**：模板化 motion 渲染（片头/片尾/章节卡，Skia + FFmpeg 沙箱 worker，接入任务/审核/计价，见 ADR-0006）、多候选抽卡（N 选 1 候选池）、外部审片链接（免登录/过期/水印/移动端）、对口型 Lip-sync、音乐/音效/BGM 库 + 响度归一、帧级审片批注与审片超时提醒、角色/场景自动匹配资产、跨场景移动镜头、分镜表 CSV/Excel 导入导出（防 CSV 公式注入）、音频与镜头时长对齐/多音色库、每镜头操作时间线 + @提及/指派/超时提醒、质量回归 golden set、资产生成（三视图/场景布局图）+ 资产审核、版本对比视图、模板/角色包/镜头语言预设、通知中心增强 + Webhook（签名 + 重放保护 + SSRF 防护）、项目复制/导出、增量渲染/整剧合并导出/SRT 导出、2FA/手机号登录、运营后台完善（credits 调整、封禁、词库管理、毛利看板、租户 BYOK/自定义路由 UI、按成本/能力自动选型、供应商健康看板）、合规细化（敏感个人信息单独同意、未成年人保护、协议版本留痕、租户注销/保留期、数据出境评估）、CI SAST/SBOM、工单反馈与帮助文档、数据埋点看板、支付/订阅/发票、C 端向导（P1）；订阅生命周期状态机与 credits 结转规则、登录安全通知/登录历史/2FA 恢复码、上传按用途类型限制（拒归档包）、字体/音乐/音效授权与商用字体白名单、docx/xlsx 导入防 XXE/zip bomb、RPO/RTO + PITR + CI/生产隔离与制品签名、成员移除项目交接、审核误杀申诉与高风险双人复核、项目级导出导入；内部服务 TLS 与私有化安全基线、镜头转场（`transition_in/out`）、分集目标时长 + preflight 时长校验、部分镜头导出/预览、企业自定义水印/片头片尾、分集进度看板、异常导出量告警/账号临时冻结。
- **Phase 3（W21+）**：企业能力：SSO（OIDC/SAML）+ SCIM、Cinetic Agent Studio（沙箱 coding agent 生成定制宣传片/片头包装，见 ADR-0006）、多级审批（会签/或签/代理）+ 审批 SLA、审计导出与留存策略、开放 API（Key 哈希/scope/配额/轮换）+ Webhook + IP allowlist、私有化部署包（compose→helm，含 KMS/离线 license/备份恢复/镜像签名）、DPA 与渗透报告、数据保留策略、SLA 监控、支付/结算对接。

## 10. 未决 / 待确认

- 四类模型各接哪家（默认每类 1 家，接口稳定后扩）；供应商是否支持关闭训练留存与 DPA；MVP 每类是否至少接 2 家（fallback 需 ≥2 个候选才有意义）与具体报价（model_price seed）待商务确认。
- 合规条目（生成式 AI 标识、深度合成、微短剧备案等）需法务确认具体口径；当前方案按「审核门禁 + 显式/隐式标识 + 授权留痕」设计。
- 私有化目标环境（单机 compose 还是 K8s；影响 Phase 3 打包）。
- 支付与发票渠道（影响 Phase 2 计费设计）。
- 审核策略细则（敏感词库来源、人工复核 SLA、误杀申诉流程）。
- 未成年人保护、敏感个人信息单独同意的法务口径；境外模型供应商是否需数据出境评估。
- 种子客户试点人选与验收场景（W7 前确认）；每日消费上限默认值与各套餐配额数值（W7 容量基线后定）。
- 运行环境要求：PostgreSQL 18（`uuidv7()`）与 RabbitMQ；若部署环境只能 PG16/17，需应用层生成 UUIDv7/ULID。
