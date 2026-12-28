# 文档导航（说明文档）

> 项目：**AI 短剧生产系统** —— 短剧生产状态管理系统（一套生产内核 + 三种工作台皮肤）。
> 当前状态（2026-12-28，v1.3.7）：v1.3.7 为安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变；此前 v1.3.6 为文档 / 规划发布——新增大数据分析链路实施计划（Flink 直写 Doris 为 `doris_direct`、Flink + Paimon + Doris 为 `lakehouse`；`ANALYTICS_MODE=off` 默认、平台开关 `analytics_warehouse` `default_enabled=False`、独立 `docker-compose.analytics.yml` + `profiles: ["analytics"]` 三层默认关闭；只读 `erik_ro`、租户隔离、导出审计、无 PII；13 项 / ≈14.5 人日，P2 backlog），同步架构 §10/§12、开发规划 T9、功能深拆与静态站点，无后端运行时 / API 契约 / 迁移变更；v1.3.5：账号恢复、SMTP 邮件投递与可复现构建加固——新增 `POST /api/v1/auth/verify-email/bootstrap` 已有未验证管理员恢复路径与可选 `SMTP_*` 适配器；`/readyz` 增加失败日志且数据库连接增加 3 秒超时；`backend/uv.lock` 纳入仓库并使用 `uv sync --frozen`；Dockerfile/Compose 健康检查口径对齐（镜像 `/healthz`、Compose `api` `/readyz`）且管理员引导令牌仅注入 `api`；静态站点补充 CSP / HSTS / X-Frame-Options / Permissions-Policy 等安全头、搜索弹窗 ARIA、移动导航 Esc 与弹窗背景 inert、灯箱焦点归还与影片文字稿，`check_ui.py` 扩展至 53 项通过并支持 `--require-browser`，生产镜像排除测试工具；包含 v1.3.4 的安全、就绪检查与文档 / 静态站点加固（平台管理员注册令牌与邮箱验证、`TRUSTED_PROXIES` 默认与 nginx `X-Forwarded-For` 覆写、`/readyz` 数据库就绪检查、axe-core WCAG A/AA 审计）、v1.3.3 的一键安装运行链路修复与手动触发 CI、v1.3.2 的一键安装脚本 `deploy/scripts/install.sh` 与安装教程、v1.3.1 的 8 项平台级业务关停开关（迁移 `0006_feature_switches`，38 张逻辑表 / 29 RLS）与 90 条 OpenAPI 路径、v1.3.0 的视频导出（20 个国内外平台预设、1080p/2K/4K/5K/8K、7 种比例、fps 与帧区间调整、文字烧录与 AI 标识）与语音字幕 / 文字叠加、v1.2.x 的计费核心、全局 API 限流 / 缓存防护、MinIO / `erikwang2013/oss` 双对象存储、主流大模型适配与管理端配置；静态官网（dev 分支，中英文 12 页，聚焦已发布能力与版本记录）、Docker 部署、项目宠物、英文 README、Apache-2.0 许可与 Cinetic 发布影片已交付；其余任务按 [development-plan.md](development-plan.md) 的 v1.4–v1.6 计划（125 项任务，约 295.0 人日；主线 102 项 / 约 238.5 人日 + 23 项 P2 backlog；候选池冻结）实施。

## 怎么读

1. [README](../README.md)（[English](../README.en.md)）— 产品简介、项目架构、项目结构、安装与使用、宠物、许可
2. [features.md](features.md) — 功能文档：功能地图、三种模式、角色权限、端到端流程、状态机、计费与合规、验收指标
3. [architecture.md](architecture.md) — 架构与技术文档：系统架构、模块、领域模型、异步任务、模型网关、媒体链路、数据/安全、部署、技术选型、扩容阈值
4. [deploy/docker.md](deploy/docker.md) — Docker 部署与使用说明（含 MinIO / `erikwang2013/oss` 切换、大模型管理端配置、备份、排障）
5. [feature-breakdown.md](feature-breakdown.md) 与 [development-plan.md](development-plan.md) — 功能深拆（v1.3.7 现状）与 v1.4–v1.6 详细开发任务规划（125 项）
6. [media/cinetic/README.md](media/cinetic/README.md) — 发布影片：21.5s 发布片、分镜、源码、原创配乐与重建说明
7. [dev 分支 docs/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs) — 总体规划、DDL、API、Celery 任务、模型网关、模式配置、架构评审、ADR 与任务计划

## 文档地图

| 类别 | 文档 | 内容 |
|---|---|---|
| 说明 / 导航 | 本文件、[README.md](../README.md)、[README.en.md](../README.en.md) | 项目简介、结构、架构概览、安装使用、宠物、英文版 |
| 功能文档 | [features.md](features.md) | 功能地图、三种模式、RBAC、生产流程、镜头状态机、一致性、计费、审核合规、验收指标、路线 |
| 架构 / 技术 | [architecture.md](architecture.md) | 架构总览、模块化单体、数据架构、异步任务、模型网关、媒体/渲染链路、安全、部署、技术选型、演进阈值 |
| 接口契约 | [openapi.json](openapi.json) | OpenAPI 快照（由 `backend/scripts/export_openapi.py` 确定性生成；CI 校验与提交一致） |
| 功能深拆 | [feature-breakdown.md](feature-breakdown.md) | 当前项目功能全景深拆：领域能力/API/数据模型/状态机/缺口与质量现状 |
| 开发任务规划 | [development-plan.md](development-plan.md) | v1.4–v1.6 详细开发任务规划：125 项可执行任务、依赖/并行/里程碑/分工/验收门禁与近期启动清单；AI 视频生成（图生视频）G5a–G5c / G7 / G12 / L3 为 v1.4–v1.6 主线（当前仅 mock / 默认视频适配器） |
| 大数据分析链路规划 | [superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md) | Flink 直写 Doris（`doris_direct`）/ Flink + Paimon + Doris（`lakehouse`）两种模式：默认关闭三层机制、启用阈值、13 项任务 / ≈14.5 人日（P2 backlog，扩展 T9） |
| 部署运维 | [deploy/docker.md](deploy/docker.md) | Docker Compose、环境变量、MinIO/oss、备份恢复、排障 |
| 发布影片 | [media/cinetic/README.md](media/cinetic/README.md) | Cinetic 发布影片（21.5s · 1920×1080 · 30fps）：分镜、源码、原创配乐、重建说明 |
| 产品规划（dev） | [plan.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/plan.md)、[mode-config.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/mode-config.md)、[scope-freeze.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/scope-freeze.md)、[pm-additions.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/pm-additions.md) 等 | 定位、关键取舍、10 周排期、三模式配置、范围冻结、PM 评审补充（r1–r4） |
| 数据 / 接口（dev） | [schema.sql](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/schema.sql)、[api.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/api.md) | PostgreSQL 18 核心表 DDL（38 表 + RLS + 分区 + seed）、`/api/v1` 接口清单与版本策略 |
| 异步任务（dev） | [celery-tasks.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/celery-tasks.md) | 队列划分、任务清单、镜头状态机、模型路由 fallback、幂等/重试/测试门禁 |
| 模型网关（dev） | [model-gateway.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/model-gateway.md) | 多模型接入配置、路由解析、BYOK、计价 |
| 架构评审 / 决策（dev） | [architecture-review.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-review.md)、[architecture-review-r2.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-review-r2.md)、[architecture-readiness.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-readiness.md)、[adr/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/adr) | 两轮架构评审、就绪清单（PoC/阈值/CI 护栏）、ADR-0001..0006 |
| 开发任务（dev） | [superpowers/plans/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/superpowers/plans) | 历史 67 项基线计划（W1–W10）与大数据分析链路实施计划（2026-12-28）；当前剩余任务见 [development-plan.md](development-plan.md) |
| 静态官网 | [deploy/site/README.md](../deploy/site/README.md) | 中英文官网（12 页、独立语言图片、three.js、搜索、灯箱、404、SEO，聚焦已发布能力与版本记录） |
| 图片素材 | [assets/](assets/)、[../assets/pet/](../assets/pet/) | 中英文章节图：架构设计、功能设计、请求周期、生命周期、流水线、模型网关；项目宠物「小剧灵」7 形态 |

## 当前交付状态（2026-12-28，v1.3.7）

| 交付项 | 状态 |
|---|---|
| **v1.3.7 安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变。** | ✅ 已交付 |
| **v1.3.6 大数据分析链路规划（文档发布）**（新增 [实施计划](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)：Flink 直写 Doris `doris_direct` 与 Flink + Paimon + Doris `lakehouse` 两种模式；`ANALYTICS_MODE=off` 默认、平台开关 `analytics_warehouse` `default_enabled=False`、独立 `docker-compose.analytics.yml` + `profiles: ["analytics"]` 三层默认关闭；Doris 只读账号 `erik_ro`、参数化 SQL、租户隔离、导出审计、不落 PII；启用阈值写入 `architecture.md` §12；13 项 / ≈14.5 人日，P2 backlog；无后端运行时变更，OpenAPI `info.version` 1.3.6 / 91 paths / 120 operations） | ✅ 已发布（文档 / 规划） |
| **v1.3.5 账号恢复、SMTP 与可复现构建**（新增 `POST /api/v1/auth/verify-email/bootstrap` 已有未验证管理员恢复路径（`X-Admin-Bootstrap-Token`，写入 `auth.admin_bootstrap_verified` 审计）与可选 `SMTP_*` 邮件适配器（`ConsoleMailer` 兜底）；`/readyz` 失败日志与数据库连接 3 秒超时；`backend/uv.lock` 入库与 `uv sync --frozen`（CI/Dockerfile）；Dockerfile `/healthz` 存活检查与 Compose `api` `/readyz` 就绪检查对齐且引导令牌仅注入 `api`；OpenAPI 91 条路径 / 120 个操作；静态站点 CSP / HSTS / X-Frame-Options / Permissions-Policy 安全头、搜索弹窗 ARIA / 背景 `inert`、移动导航 Esc / 焦点归还、灯箱焦点归还、影片文字稿与 53 项 `check_ui.py` 通过并支持 `--require-browser`） | ✅ 已交付 |
| **v1.3.4 安全、就绪检查与站点无障碍**（`PLATFORM_ADMIN_BOOTSTRAP_TOKEN` + `X-Admin-Bootstrap-Token` 且邮箱验证后才可访问 `/api/v1/admin/*`；`TRUSTED_PROXIES` 默认 `127.0.0.1/32,::1/128,172.16.0.0/12`、nginx 覆写 `X-Forwarded-For` 并安全解析代理链；`/readyz` DB 检查接入 api / nginx / 安装脚本健康检查；CI 集成任务先启动 api；静态站点 axe-core WCAG A/AA 审计与 `check_ui.py` 22 项交互检查通过，修复对比度 / 链接下划线 / 代码块键盘焦点，移除 `/metrics` 说明并补齐 8090 端口文档） | ✅ 已交付 |
| **v1.3.3 安装链路与 CI 修复**（ClamAV 加入 `app` 网络更新病毒库并修正健康检查路径；PgBouncer `LISTEN_PORT=6432` + 健康检查 / 测试映射对齐；nginx `/api/` 反向代理至 `api:8000`；GitHub Actions 仅 `workflow_dispatch` 手动触发；新增 compose / nginx 架构测试并完成真实一键安装验证） | ✅ 已交付 |
| **v1.3.2 一键安装**（`deploy/scripts/install.sh` 生成随机密钥 `.env`、构建并启动 14 服务 Compose 栈、等待 `api`/`nginx` 健康检查、执行迁移 / 存储初始化 / 模型种子；`deploy/scripts/deploy.sh install` 别名；README、docs 与静态站点教程同步） | ✅ 已交付 |
| 规划与评审（4 轮 PM + 2 轮架构 + 模型网关 + 范围冻结 + 67 任务拆解） | ✅ 完成（文档在 dev 分支） |
| 基础底座 F1–F12（脚手架、Compose 栈、PG18/PgBouncer/RLS PoC、nginx 媒体网关 PoC、Celery/RabbitMQ PoC、Alembic 基线 + 36 表 ORM + RLS、认证/会话/JWT/限流、邮箱验证/找回/改邮箱、租户/成员/RBAC/Entitlements、API 约定/安全头/真实 IP、审计与软删、CI 架构护栏） | ✅ 已交付 |
| 模型网关 M1–M6（ProviderAdapter 协议/注册表/Mock/SSRF 安全 HTTP、Provider/Model/Price 后台 CRUD、加密凭据与 BYOK、路由解析/参数合并/预览、任务/attempt 原语与 `call_text` fallback/直接扣费、模型目录 API/默认 seed/适配器占位） | ✅ 已交付 |
| 项目与分镜 P1–P7（项目/成员/回收站恢复、剧集与剧本导入、场景/镜头 CRUD 与乐观锁/排序/复制/批量更新、对白行、审核服务与剧本结构化/确认、分镜生成与整集 fan-out、Preflight 校验框架） | ✅ 已交付 |
| 资产与上传 A1–A2（上传预签名/完成确认/存储配额、`upload.scan` Magic bytes/ClamAV/去 EXIF/媒体审核） | ✅ 已交付 |
| **v1.2.0 安全加固与缓存防护**（全局 API 限流 IP + 租户 `api_rpm`、邀请/密码校验限流、登录时序对齐、生产密钥强度校验、限流 fail-closed 选项、TTL 抖动/singleflight/负缓存、审计/XFF/request_id 修复） | ✅ 已交付 |
| **v1.2.0 存储与模型接入**（MinIO / erikwang2013/oss 双后端、`S3_PRESIGN_MODE=post|put`、nginx :8090 S3 上传代理、`scripts/init_storage.py`；Anthropic Claude / Google Gemini 适配器 + 国内外主流大模型 Provider 预设；管理端配置接口地址与加密密钥并探测连通性） | ✅ 已交付 |
| **v1.2.0 图示与目录**（架构设计/功能设计/请求周期/生命周期中英 SVG；README 项目功能与项目目录更新） | ✅ 已交付 |
| **v1.2.1 P1 缺陷修复**（认证/租户/项目/剧本/分镜/上传/模型网关正确性与安全加固：refresh 并发 CAS、跨租户登出、重置作废改邮箱 token、ConsoleMailer 脱敏、settings 字段合并、邀请清理与失败补偿、项目软删级联/回收站分页、结构化幂等/失败清理/审核记录独立事务、锁定不可重排/对白 bump rev/`order_no` 唯一/`replace` 并发/直连配额锁/`If-Match`、上传配额复核与拒绝回收/入队补偿/类型纠正扩展名、NO_PRICE 跳过/参数校验/unit 估费/`structured_output`/白名单/探测/消费幂等/attempt CAS/目录 N+1、审计授权收口、生产密钥与 ClamAV 校验） | ✅ 已交付 |
| **v1.2.1 数据库表前缀**（迁移 `0004_prefix_erik`：36 张逻辑表 + 2 个审计分区统一 `erik_` 前缀；ORM、原生 SQL、测试与文档同步；`lookup_invite_by_hash` 更新） | ✅ 已交付 |
| **v1.2.1 计费核心 G1**（`create_hold/settle_hold/release_hold`、三级预算、每日上限、80%/100% 告警、单位估费；`/billing/summary`、`/billing/ledger`、`/pricing/estimate`、`/projects/{id}/costs`、`/usage`） | ✅ 已交付 |
| **视频导出增量**（2026-12-26：迁移 `0005_video_export_captions` 新增 `erik_video_text_overlay` 与 `asr` kind；`purpose="video"` 上传；20 个国内外平台预设；分辨率 1080p/2k/4k/5k/8k；比例 9:16/16:9/1:1/4:5/4:3/21:9/16:10；fps 与源帧区间调整；`cover/contain`；文字叠加烧录与 AI 标识/元数据；`POST /episodes/{id}/exports`、查询/下载、`worker-render` FFmpeg 流水线） | ✅ 已交付 |
| **语音字幕与文字叠加增量**（2026-12-26：`/episodes/{id}/text-overlays` CRUD、`PATCH /text-overlays/{id}` 编辑与拖动位置；`POST /episodes/{id}/captions/transcribe` 异步 ASR；`asr_mock`/`asr_openai` 适配器与默认 seed；`worker-audio` ffmpeg 抽音频 + 任务/attempt；字幕任务查询） | ✅ 已交付 |
| **v1.3.1 业务关停开关**（迁移 `0006_feature_switches` 新增 `erik_feature_switch`（全局配置，无 RLS，`app_rls` 仅 SELECT）；8 项开关：`registration`/`tenant_creation`/`member_invite`/`file_upload`/`llm_generation`/`asr_captions`/`video_export`/`billing_hold`；`GET/PATCH /admin/switches`、`GET /system/switches`；关闭返回 503 `FEATURE_DISABLED`；覆盖 API 与目录/worker 路径并写审计） | ✅ 已交付 |
| 剩余任务（A3–A12 资产/大文件/批量/搜索/导入迁移；G2–G12 生成/计费/回调；R1–R15 审片/多镜头渲染/通知/视觉一致性/多候选/时间线/协作/通知渠道/实时协作；O1–O15 运营/运维/数据治理/告警/模板/客户成功/试点运营/审批流；FE1–FE11 前端；S1–S11 安全/服务账号/AI 合规/SSO与数据驻留；L1–L8 适配器/真实审核/模型评估/生命周期；T1–T9 基础设施/HA/媒体分发/公平调度/BI；Px1–Px13 文档/前端基座/分析/设计系统/法务/多语言/白标/开发者门户；D1–D9 债务/幂等 outbox/渐进发布/质量与发布工程；B1–B5 商业化/商业运营/财务自动化；X1–X3 Walking Skeleton/Iter0 治理/客户验证与成本定价） | ⏳ 按 [development-plan.md](development-plan.md)（v1.4–v1.6，125 项任务）实施 |
| Docker 部署（`backend/Dockerfile`、`deploy/scripts/install.sh`、`deploy/scripts/deploy.sh`、`docs/deploy/docker.md`；静态站镜像 `deploy/site/` 随主分支发布） | ✅ 已交付 |
| 静态官网（中英文 12 页、独立语言图片、three.js、搜索、灯箱、打赏二维码、404、SEO） | ✅ 已交付（`site/`，随主分支发布；已同步 v1.3.7，聚焦已发布能力与版本记录） |
| 项目宠物「小剧灵」7 形态 + README 横排 + 中英文 README 互链 + Apache-2.0 | ✅ 已交付 |
| 发布影片（Cinetic Studio 方案 A：21.5s 1080p30 原创合成配乐 + 可编辑源码） | ✅ 已交付（`docs/media/cinetic/`） |
| OpenAPI 快照与文档同步（`docs/openapi.json`、架构/功能/部署文档、README 中英文） | ✅ 已交付 |

## 分支、版本与文档约定

- `main`：发布分支 —— README、LICENSE、`deploy/`、`backend/` 脚手架、基础文档与发布影片；不含开发规划文档、开发任务与静态站点。
- `dev`：开发分支 —— 全部开发文档、任务计划、`site/` 静态官网源码与站点部署配置。
- 版本号遵循 **`vX.Y.Z`**（SemVer），release 提交与 tag 只用版本号本身（如 `v1.0.14`）。
- 功能/架构/接口/数据模型变更时，同步更新本目录对应文档；详细设计与任务记录在 dev 分支；`backend/uv.lock` 随仓库提交并用于 frozen 安装，其它 lock 文件本地保留。
- 许可与商业授权：本项目基于 Apache-2.0 开源；商业授权、企业授权、白标 / 私有化定制或其他条款咨询请联系 erik@erik.xyz。
