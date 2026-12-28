简体中文 | [English](README.en.md)

# AI 短剧生产系统

![项目宠物：小剧灵](assets/pet/pet-wave.svg)

**一套生产内核 + 三种工作台皮肤**：把故事/剧本结构化为分镜，绑定角色、场景、道具、服装等资产，通过异步流水线生成关键帧、视频、配音、字幕并合成导出；同时支持人工审核、版本管理、批量重跑、成本治理与多租户协作。

[艾瑞可 erik](https://erik.xyz) · [官网 / 文档站](https://package.erik.xyz/ai-short-drama/) · [GitHub 仓库](https://github.com/erikwang2013/ai-short-drama) · [Docker 部署](docs/deploy/docker.md) · [开源协议 Apache-2.0](LICENSE) · 商业授权联系 [erik@erik.xyz](mailto:erik@erik.xyz) · [开发分支 dev](https://github.com/erikwang2013/ai-short-drama/tree/dev)

## 项目简介

AI 短剧生产系统是支持 AI 视频生成的**短剧生产状态管理系统**：

- **结构化镜头（Shot）是核心聚合根**：景别、机位、运镜、动作、对白、情绪、时长、资产绑定、连续性锚点全部落库，由状态机驱动。
- **资产库保障一致性**：角色 / 场景 / 道具 / 服装 / 风格统一为 `erik_asset + erik_asset_version`；参考图注入 + 轴线/站位约束 + 生成后规则校验 + 人工审片，四层保障。
- **状态机 + 任务队列保障可重跑**：任意镜头、任意阶段可单镜头重跑 / 批量重跑；每次 provider 调用单独落 `erik_generation_attempt`，失败可追溯。
- **审片与版本保障可交付**：审片队列、版本快照与恢复、FFmpeg 分阶段合成导出、AI 生成显式 + 隐式标识。
- **多租户与计费支撑三类客户**：同一内核，通过 `erik_plan + erik_tenant.settings` 配置化出三种模式与计费。
- **模型网关隔离供应商**：`erik_provider → erik_provider_model → erik_model_route → erik_model_price` 全部 DB 驱动，多模型接入、按用途路由、transient fallback、租户 BYOK。
- **AI 视频生成是 v1.4–v1.6 规划主线**：图生视频两段式 `video.submit → providers.poll_jobs → video.finalize`、生成端点 / 重跑 / 批量（G5a–G5c、G7）、供应商回调 Webhook（G12）与真实视频适配器（L3）列入 v1.4.0「可生成」与 v1.6.0「可试点」；当前仅内置 mock / 默认视频适配器，真实视频生成尚未交付。
- **安全是默认值**：PostgreSQL RLS + 对象级授权、上传扫描、审核门禁、授权留痕、计费预扣、审计留痕、SSRF/沙箱等安全基线。

当前版本 **v1.3.7**：安全、计费、可靠性与运维加固发布——关闭 nginx `/upload/` 免签读取旁路，上传代理 `:8090` 仅接受 POST/PUT 并拒绝匿名读取；真实 LLM/ASR 适配器按实际用量 / 成本结算（单位感知 `settled_amount`，缺省回退估算），文本 / 字幕任务接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结、每日上限、项目 / 剧集 / 镜头预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册接口新增独立限流（20 次 / 15 分钟 / IP），平台管理员白名单邮箱始终要求引导令牌，SMTP 投递失败返回 502 `EMAIL_SEND_FAILED`；生产配置校验强制 HTTPS 来源、强引导令牌与密钥；脚本 / 分镜入队失败补偿与 503 错误码，脚本并发导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 且不覆盖新剧本，废弃上传定时清理并删除对象 / 退还配额，字幕增加时长与音频大小上限，渲染租约提升至 2400s 并按 claim token 防止旧 worker 覆盖，Compose 增加重启策略 / 日志轮转 / 资源限制，CI 在 push / PR 触发并纳入静态站点与 Compose / shell 校验，静态站点修复无 JS 移动导航 / 焦点顺序并明确披露不含前端工作台。本版本 OpenAPI 仍为 91 paths / 120 operations（`info.version` 更新为 1.3.7），无数据库迁移、14 个 Compose 服务不变；包含 v1.3.6 大数据分析链路规划、v1.3.5 账号恢复 / SMTP / 可复现构建、v1.3.4 安全与就绪加固、v1.3.3 一键安装修复、v1.3.2 一键安装脚本、v1.3.1 业务开关、v1.3.0 视频导出与字幕 / 文字叠加及 v1.2.x 计费与双存储能力。静态官网（已同步 v1.3.7，位于 `site/`）与开发文档随主分支发布。

## 发布影片

[![发布影片封面：AI 短剧生产系统](docs/media/cinetic/out/poster.png)](docs/media/cinetic/out/cinetic-launch.mp4)

21.5 秒发布短片（1920×1080 · 30 fps · 原创合成配乐，Cinetic Studio 代码渲染）：`EP01 · SC03 · SH07` 贯穿 剧本 → 分镜 → 资产 → 生成 → 审片 → 导出 全流程。可编辑源码、分镜表与重建说明见 [docs/media/cinetic/](docs/media/cinetic/)。

## 核心能力

| 领域 | 能力 |
|---|---|
| 剧本与分镜 | 剧本导入 → LLM 结构化（场景/角色/动作/对白）→ 人工确认 → 按场景生成分镜表（增删、复制、排序、锁定、批量改字段、对白行） |
| 资产库 | 角色/场景/道具/服装/风格资产与版本、参考图、标签、授权记录（肖像/声音/版权）、引用保护、派生媒体（缩略图/poster/预览） |
| 生成流水线 | 关键帧、视频（两段式 submit→poll→finalize）、配音（按对白行）、字幕 SRT、连续性校验、审片、FFmpeg 分阶段渲染导出 |
| 一致性 | 资产 ID 绑定 → 参考图注入 → 轴线/站位/服装连续规则 → 生成后校验与人工审片；陈旧结果 `stale` 不覆盖当前版本 |
| 模型网关 | 多供应商/多模型接入配置、按 kind × purpose 优先级路由、能力校验、参数白名单、transient fallback（≤2）、熔断、按生效时间版本化计价、租户 BYOK |
| 计费与成本 | credits 账本、`erik_credit_hold` 预扣/结算/释放、三级预算（项目/剧集/镜头）、每日上限、80%/100% 告警、成本-收入毛利 |
| 视频导出与字幕 | 20 个国内外平台预设、1080p/2K/4K/5K/8K、9:16/16:9/1:1/4:5/4:3/21:9/16:10、帧率与帧区间调整、文字叠加烧录与 AI 标识；ASR 语音自动字幕、文字位置拖拽与编辑 |
| 审核与合规 | 输入/输出双向内容审核门禁与人工复核队列、AI 显式+隐式标识、独立产物隐式元数据、授权校验 |
| 安全基线 | RLS + 对象级授权、跨租户 404、Argon2id + JWT 轮换/重用检测、上传扫描/去 EXIF/防炸弹、SSRF/DNS rebinding 防护、审计只追加、密钥加密与轮换 |
| 运维与关停开关 | 8 项平台级业务关停开关（注册/租户创建/成员邀请/上传/LLM 生成/ASR 字幕/视频导出/计费预扣），管理端运行时开关、审计、租户侧状态查询 |
| 协作 | 审片队列、时间点批注、通知中心（站内+邮件）、回收站/恢复、审计日志、运营后台 |
| 三种模式 | 快速创作（personal）/ 工作室生产（team）/ 企业项目（enterprise）共用同一内核，配置化流程检查点与权限 |

### 三种工作模式

| 模式 | 用户 | 核心诉求 | 形态 |
|---|---|---|---|
| 快速创作 | C 端个人创作者 | 低门槛、快出片、便宜 | 向导式、模板化、一键生成、少量替换 |
| 工作室生产 | MCN / 小工作室 | 批量、协作、资产复用、成本可控 | 分镜表、资产库、批量任务、审片队列、成本看板 |
| 企业项目 | B 端制作团队 | 权限、审批、审计、私有化、SLA | 多级审批、审计导出、API、私有化、组织隔离 |

## 项目功能

![功能设计图](docs/assets/zh/features.svg)

| 阶段 | 功能 | 状态 |
|---|---|---|
| 账号与租户 | 注册/登录/邮箱验证/找回密码/改邮箱双验证、JWT 轮换与重用检测、会话管理、租户/成员/邀请、RBAC、Entitlements | ✅ 已交付 |
| 项目与剧本 | 项目/成员/回收站、剧集与剧本导入、LLM 结构化（场景/角色/动作/对白）、人工确认生成场景 | ✅ 已交付 |
| 分镜 | 场景/镜头 CRUD、`rev` 乐观锁、锁定、排序、复制、批量更新、对白行、按场景分镜生成与整集 fan-out、Preflight | ✅ 已交付 |
| 模型网关 | Provider/Model/Route/Price 配置、加密凭据与 BYOK、参数合并与能力校验、transient fallback、直接扣费、模型目录与默认 seed、国内外主流大模型预设 | ✅ 已交付（真实图像/视频/语音供应商实现按商务接入） |
| 上传与资产 | 预签名上传（MinIO / oss，POST/PUT）、完成确认与配额、Magic bytes/ClamAV/去 EXIF/媒体审核 | 🟡 已交付上传与扫描；资产版本 / 授权 / 绑定 / 派生尚未提供 |
| 生成与导出 | 关键帧、视频（AI 图生视频，两段式）、配音、字幕、连续性校验、审片、FFmpeg 分阶段渲染导出 | 🟡 已交付视频导出（20 平台预设 / 5 分辨率 / 7 比例 / 帧调整 / 文字烧录 / AI 标识）与 ASR 语音字幕 / 文字叠加；关键帧 / 视频 / 配音 / 审片按 v1.4–v1.6 规划（G2–G12、L3），当前仅 mock / 默认视频适配器 |
| 计费与成本 | credits 直接扣费 / 可用额度、`erik_credit_hold` 预扣 / 结算 / 释放、三级预算、每日上限、告警与成本用量端点 | ✅ 已交付 |
| 平台能力 | 多租户 RLS、审计只追加、软删、统一 API 约定/OpenAPI、全局 API 限流与缓存防护、CI 架构护栏、后台管理 API | ✅ 已交付（前端工作台尚未包含在仓库中） |
| 运维与关停开关 | 8 项平台级业务关停开关（注册/租户创建/成员邀请/上传/LLM 生成/ASR 字幕/视频导出/计费预扣），管理端运行时开关、审计、租户状态查询 | ✅ 已交付 |

| 模式 | 用户 | 核心诉求 | 形态 |
|---|---|---|---|
| 快速创作 | C 端个人创作者 | 低门槛、快出片、便宜 | 向导式、模板化、一键生成、少量替换 |

## AI 视频生成规划（v1.4–v1.6）

AI 视频生成是 v1.4.0「可生成」主线的核心，规划为**图生视频**（以镜头关键帧为首帧，要求镜头处于 `keyframe_ready`）：

| 任务 | 版本 | 内容 |
|---|---|---|
| G5a 视频提交 | v1.4.0 | `video.submit`：校验 → 输入审核 → `adapter.submit_video` → 写 `provider_job_id` / `next_poll_at` / `deadline_at`；transient 失败按候选链 fallback |
| G5b 轮询与超时 | v1.4.0 | `providers.poll_jobs`（beat 每 10s，Redis 单实例锁，`FOR UPDATE SKIP LOCKED`）轮询到期作业，完成后入队 `video.finalize`；超时 / 取消按规则回退 |
| G5c 视频收尾 | v1.4.0 | `video.finalize`：下载 → 输出审核 → `shot_version` → `video_ready` → 结算 hold → 派生 preview / poster |
| G7 生成与重跑 | v1.4.0 | `POST /api/v1/shots/{id}/video/generate`、单镜头重跑、批量重跑与整集 fan-out |
| G12 回调 Webhook | v1.5.0 | 供应商异步回调（验签、去重，与轮询幂等协调） |
| L3 真实视频适配器 | v1.4.0 | 两段式 `submit_video / poll / fetch / cancel` 与能力声明，按商务选定至少 1 家（如 Sora 兼容 / Kling / Runway）；v1.6.0 验收至少 1 家真实视频供应商契约测试通过 |

- **当前状态**：仅内置 `video_mock` / `video_default` 适配器；`generation/video_service.py` 与 `video.submit` / `video.finalize` worker 尚未实现（v1.4.0 先用 mock 适配器打通全链路）。
- **范围边界**：规划范围是图生视频；文生视频、首尾帧、视频续写 / 延长不在 v1.4–v1.6 主线，对口型 Lip-sync 列入 Phase 2/3 backlog；候选池已冻结，新增需求需替换已排期项或进入 backlog。
- **合规与计费**：视频输入 / 输出均过审核门禁并写 `erik_moderation_record`；独立产物写隐式 AI 元数据；任务走预扣 / 结算 / 释放。

## 项目架构

![系统架构设计](docs/assets/zh/architecture.svg)

![生产流水线](docs/assets/zh/pipeline.svg)

## 请求周期

![请求周期](docs/assets/zh/request-lifecycle.svg)

API 请求依次经过 nginx → Request-Id/SecurityHeaders/BodySizeLimit/ApiRateLimit（IP + 租户 `api_rpm`）→ JWT 认证与 `auth_version` 校验 → 租户/项目 RBAC 与 Entitlements → Service（`with_tenant` 设置 `app_rls` 与 `app.tenant_id` 启用 RLS）→ PostgreSQL / Redis / MinIO 或 oss；异步任务经 RabbitMQ 进入对应 worker（`worker-orch` / `worker-llm` / `worker-moderation`）。统一响应头携带 `X-Request-Id`、`X-API-Version: v1`，错误体为 `{code, message, request_id, details?}`，限流返回 429 + `Retry-After`。

## 生命周期

![镜头与任务生命周期](docs/assets/zh/lifecycle.svg)

镜头状态机：`draft → storyboard_ready → assets_bound → keyframe_generating → keyframe_ready → video_generating → video_ready → continuity_checking → review_pending → approved → rendered`；失败回退到对应阶段（`failed_stage` / `last_error`），PATCH 已通过/已渲染镜头会回到 `storyboard_ready`，任务完成时若 `rev` 变化或已锁定则结果标记 `stale=true` 且不覆盖当前版本。任务生命周期：`queued → running → attempt(s) → succeeded/failed`，transient 错误最多 fallback 2 次，内容/参数错误不 fallback，成功按实际用量直接扣费并写 `erik_credit_ledger`。

**技术栈**：Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2（同步 + psycopg3）· Alembic · Celery + RabbitMQ · Redis · PostgreSQL 18（`uuidv7()`、RLS、审计月分区）· MinIO 或 [erikwang2013/oss](https://github.com/erikwang2013/oss)（S3 兼容）· ClamAV · nginx 媒体网关与 S3 上传代理 · FFmpeg（视频导出 / ASR 字幕）· Vue3 + TypeScript + Vite + Pinia + TanStack Query + Naive UI（前端工作台尚未包含在当前仓库）· OpenTelemetry + Prometheus + Sentry（未包含在当前仓库）。

**模块化单体（`backend/app/modules/`）**：`auth` · `tenant` · `project` · `script` · `storyboard` · `asset` · `moderation` · `generation` · `continuity` · `review` · `render` · `billing` · `notification` · `audit`。

**关键设计**：

- 所有生成（含 LLM 结构化）落 `erik_generation_task`，每次重试/fallback 落 `erik_generation_attempt`；两段式视频任务轮询不占 worker。
- 任务快照（`input_snapshot` / `erik_render_job.shot_versions`）冻结输入，配置变更不影响已排队任务。
- 模型网关：`erik_provider → erik_provider_model → erik_model_route（tenant? × kind × purpose × priority）→ erik_model_price（effective_from）`；新增供应商 = 新 adapter 类 + 后台配置。
- 对象存储走 S3 兼容协议：默认 MinIO，可切自研 `erikwang2013/oss`（`S3_ENDPOINT` 切换，上传签名支持 `S3_PRESIGN_MODE=post|put`）。
- API 版本化：所有业务接口挂在 `/api/v1`；`v1` 内只做兼容增量，破坏性变更开 `/api/v2`，响应头 `X-API-Version: v1`；`/healthz`、`/readyz` 例外（`/readyz` 检查数据库依赖）。

![模型网关](docs/assets/zh/model-gateway.svg)

更多设计见 [docs/README.md](docs/README.md)（文档导航）、[docs/architecture.md](docs/architecture.md)、[docs/features.md](docs/features.md) 与 [docs/deploy/docker.md](docs/deploy/docker.md)；更多设计资料（总体设计、DDL、API、模型网关、架构评审、ADR 等）见 [dev 分支 docs/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs)。

## 项目结构

```text
ai-short-drama/
├── README.md                    # 本文件：简介 / 结构 / 架构 / 部署入口
├── assets/pet/                  # 项目宠物「小剧灵」独立资源（7 种形态 SVG）
├── backend/                     # Python 3.12 + FastAPI 后端（模块化单体）
│   ├── app/
│   │   ├── main.py              # FastAPI 入口（/healthz、/readyz + /api/v1 业务路由）
│   │   ├── core/                # 配置、DB/RLS、安全/JWT、限流、缓存、中间件、存储(MinIO/oss)、事件、审计、软删、核心工具
│   │   ├── modules/v1/          # API v1 业务模块：auth/tenant/project/script/storyboard/asset/moderation/generation/...
│   │   ├── providers/           # ProviderAdapter 协议/注册表/SSRF 安全 HTTP/Mock/OpenAI 兼容/Anthropic/Gemini/Provider 预设
│   │   └── workers/             # Celery app（JSON-only、acks_late、队列路由）与任务（script/storyboard/upload.scan）
│   ├── tests/                   # unit / integration / architecture
│   ├── alembic/                 # 数据库迁移（基线 0001 + 0002 invite lookup function）
│   ├── scripts/                 # init_storage.py / seed_models.py / export_openapi.py / importlinter_contracts.py
│   ├── pyproject.toml           # 依赖声明（uv.lock 锁定并随仓库提交）
│   └── Dockerfile               # 后端镜像（非 root，含 ffmpeg + 中文字体 + libmagic）
├── deploy/
│   ├── compose/                 # docker-compose.yml（14 服务）+ test override + .env.example
│   ├── nginx/                   # 媒体网关 secure_link + 8090 S3 上传代理（MinIO/oss 可切）
│   └── scripts/                 # install.sh（一键安装）/ deploy.sh 等运维脚本
├── docs/
│   ├── README.md                # 文档导航
│   ├── features.md              # 功能文档
│   ├── architecture.md          # 架构与技术文档
│   ├── deploy/docker.md         # Docker 部署与使用说明（含 MinIO/oss 切换）
│   ├── openapi.json             # OpenAPI 快照（scripts/export_openapi.py 生成）
│   ├── weixinpay.png            # 微信支付赞赏码
│   ├── alipay.png               # 支付宝赞赏码
│   ├── media/cinetic/           # 发布影片源码、分镜与成片
│   └── assets/{zh,en}/          # 架构/功能/请求周期/生命周期/流水线/模型网关等 SVG 图（中英）
└── docker-compose 见 deploy/compose/
```

## 安装与使用说明

### 环境要求

- Docker Engine 24+ 与 Docker Compose v2（推荐部署方式）
- 本地开发：Python 3.12+ 与 uv
- 端口：默认只对外发布 nginx `HTTP_PORT=8080`，数据服务仅在内部网络可达
- 磁盘：建议 ≥ 10 GB；首次构建需访问 Debian 源与 PyPI（国内网络见「对象存储与构建加速」）

### 一键安装（推荐）

安装 Docker Engine 24+ 与 Docker Compose v2 后，一条命令完成：生成随机密钥的 `.env` → 构建并启动整套 Compose 服务 → 等待健康检查 → 数据库迁移 → 初始化对象存储桶 → 写入默认模型目录。

```bash
git clone https://github.com/erikwang2013/ai-short-drama.git && cd ai-short-drama && ./deploy/scripts/install.sh
```

- 首次运行生成 `deploy/compose/.env`（随机强密钥，权限 `600`，请勿提交；同时生成随机 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN`）；完成后访问 `http://localhost:8080/healthz` 应返回 `ok`（`/readyz` 检查数据库依赖），接口前缀为 `http://localhost:8080/api/v1`。
- 默认平台管理员邮箱为 `admin@example.com`，可用 `ADMIN_EMAIL=you@example.com ./deploy/scripts/install.sh` 覆盖。注册该邮箱时必须携带安装脚本打印的一次性请求头 `X-Admin-Bootstrap-Token`（值存于 `.env` 的 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN`），注册后该邮箱自动标记为已验证并可访问 `/api/v1/admin/*` 管理端接口；未验证邮箱的管理员账号会被拒绝访问管理端：
  ```bash
  TOKEN=$(grep '^PLATFORM_ADMIN_BOOTSTRAP_TOKEN=' deploy/compose/.env | cut -d= -f2)
  curl -X POST http://localhost:8080/api/v1/auth/register \
    -H 'content-type: application/json' -H "X-Admin-Bootstrap-Token: $TOKEN" \
    -d '{"email":"admin@example.com","password":"<强密码>","display_name":"Admin"}'
  ```
- 可选环境变量：`HTTP_PORT`（默认 `8080`）、`S3_PORT`（默认 `8090`）、`APP_ENV`（默认 `development`；生产环境设为 `production`）、`PYPI_INDEX_URL`（国内 PyPI 镜像）、`SKIP_BUILD=1`（跳过镜像构建）、`WAIT_TIMEOUT`（默认 `600` 秒）；`./deploy/scripts/install.sh --help` 查看全部说明。
- 脚本幂等，可重复执行：复用已有 `.env`（缺少 `CREDENTIAL_ENC_KEY`、`TRUSTED_PROXIES` 或 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` 时自动补写），重新构建/启动并执行幂等迁移与种子脚本；也可用 `deploy/scripts/deploy.sh install` 调用。
- 升级恢复：从 v1.3.3 及更早版本升级时，已有的平台管理员账号若邮箱尚未验证，可登录后携带同一 `X-Admin-Bootstrap-Token` 调用 `POST /api/v1/auth/verify-email/bootstrap` 完成验证，无需重新注册。
- 需要自定义全部环境变量时，使用下方「Docker 安装步骤」手动安装。

### Docker 安装步骤

```bash
# 1. 获取代码
git clone https://github.com/erikwang2013/ai-short-drama.git
cd ai-short-drama

# 2. 准备环境变量（生产环境务必替换所有 change-me）
cp deploy/compose/.env.example deploy/compose/.env
$EDITOR deploy/compose/.env

# 3. 构建并启动整套栈（PostgreSQL 18 + PgBouncer + RabbitMQ + Redis + MinIO + ClamAV + API + Worker(s) + Beat + nginx）
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build

# 4. 查看状态与健康检查
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl http://localhost:8080/healthz     # 期望返回 ok
curl http://localhost:8080/readyz      # 数据库就绪检查，期望 {"status":"ok"}

# 5. 常用操作
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env logs -f api   # 查看日志
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down         # 停止（保留数据卷）
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down -v      # 停止并删除数据卷（慎用）
```

也可使用封装脚本：`deploy/scripts/deploy.sh install|up|ps|logs|down|build|site`。

手动部署时必须在 `.env` 中设置随机的 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` 与 `PLATFORM_ADMIN_EMAILS`（可参考 `deploy/scripts/install.sh` 的生成方式），否则管理员邮箱无法在无真实邮件通道时完成验证；管理员注册与验证恢复接口见 [docs/deploy/docker.md](docs/deploy/docker.md)。真实邮件投递可配置 `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` / `SMTP_STARTTLS`（未配置时仅由 `ConsoleMailer` 记录邮件主题，不输出正文）。

首次部署初始化数据库与默认模型目录：

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run alembic upgrade head
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run python scripts/seed_models.py
```

### 本地开发

```bash
cd backend && uv sync --frozen && uv run alembic upgrade head && uv run pytest -q && uv run uvicorn app.main:app --reload
```

### 对象存储与构建加速

- 对象存储默认使用 MinIO；也可使用自研分布式对象存储 [erikwang2013/oss](https://github.com/erikwang2013/oss)（S3 兼容，path-style SigV4）。通过 `S3_ENDPOINT`、`S3_ACCESS_KEY`、`S3_SECRET_KEY`、`S3_BUCKET` 切换，业务代码无需改动。
- 浏览器上传使用 nginx `:8090` S3 上传代理（`S3_PUBLIC_ORIGIN=http://localhost:8090`，`S3_UPSTREAM=minio:9000` 或 `oss:9000`）：`S3_PRESIGN_MODE=post`（MinIO 默认，预签名 POST policy）或 `put`（预签名 PUT，oss 等未验证 POST policy 的后端推荐）；完成确认时校验实际对象大小 ≤ 声明大小。
- 首次部署执行 `uv run python scripts/init_storage.py` 幂等创建桶（并对 `media` 桶设置匿名 `GetObject` 策略，供 nginx `secure_link` 媒体网关内部代理；桶仅内网可达）。用 oss 时按其文档启动服务并创建 access key（`POST /api/v1/login` → `POST /api/v1/access-keys`），设置 `S3_ENDPOINT=http://oss:9000`、`S3_UPSTREAM=oss:9000`、`S3_PRESIGN_MODE=put` 后执行 `init_storage.py`。
- 国内网络构建慢：在 `.env` 设置 `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`，并为 Docker 配置镜像加速；`uv.lock` 已随仓库提交，镜像构建与 CI 使用 `uv sync --frozen` 锁定依赖版本。

完整部署说明、环境变量表、备份恢复与故障排查见 [docs/deploy/docker.md](docs/deploy/docker.md)。

## 主流大模型接入与管理端配置

- **适配器**：`openai_compatible`（OpenAI 及 DeepSeek、通义千问 Qwen、智谱 GLM、Moonshot Kimi、字节豆包 Doubao、MiniMax、百度文心 ERNIE 等 OpenAI 兼容接口）、`anthropic`（Claude Messages API）、`gemini`（Google Gemini generateContent），以及 Mock/图像/视频/语音默认适配器。
- **Provider 预设**：`GET /api/v1/admin/provider-presets` 返回国内外主流供应商预设（适配器、接口地址、示例模型、凭据引用建议），供管理端一键创建。
- **管理端配置接口地址与密钥**（平台管理员，`PLATFORM_ADMIN_EMAILS`）：
  1. `POST /api/v1/admin/providers` 创建/`PATCH /api/v1/admin/providers/{id}` 修改 `adapter`、`base_url`、`credential_ref`、`config`、`enabled`；
  2. `POST /api/v1/admin/credentials`（`{provider_id, name, secret}`）保存平台密钥（AES-256-GCM 加密、只写不读、列表仅返回 `last4` 掩码）；也可用 `credential_ref=env:NAME` 引用环境变量；
  3. `POST /api/v1/admin/providers/{id}/test` 使用已保存平台密钥或环境变量引用探测连通性（返回 `{ok, error?}`，不回显密钥）；
  4. 通过 `/admin/providers/{id}/models`、`/admin/model-routes`、`/admin/model-prices` 配置模型、路由与生效价；租户可在套餐允许时通过 `/tenants/current/provider-credentials` 配置 BYOK。
- 安全与防刷：登录失败/密码校验/邀请/令牌端点限流，全局 API 限流（IP + 租户 `api_rpm`）、限流可配置 fail-closed、生产密钥强度校验、缓存 TTL 抖动/singleflight/负缓存、SSRF 安全 HTTP 与凭据加密；详见 [docs/architecture.md](docs/architecture.md) §7。应用层请求体字段加密尚未实现，生产需在边缘做 TLS 终止。

## 使用说明（生产流程）

1. **建项目 / 导剧本**：创建项目与剧集，导入剧本原文。
2. **结构化确认**：异步 LLM 提取场景、角色、动作、对白 → 人工确认生成场景。
3. **分镜表**：按场景生成分镜（不整集一次输出），人工编辑 / 排序 / 复制 / 锁定。
4. **资产绑定**：角色 / 场景 / 道具 / 服装资产 + 参考图 + 授权记录绑定到镜头。
5. **生成**：估费确认 → 关键帧 → 视频（两段式）→ 配音（按对白行）；全程审核门禁与失败可重跑。当前已交付视频导出与字幕，关键帧 / 视频 / 配音等媒体生成按 v1.4–v1.6 规划实施（见上文「AI 视频生成规划」）。
6. **连续性 / 审片**：规则校验 → 审片队列（通过 / 驳回 / 需修改）→ 版本对比与恢复。
7. **合成导出**：FFmpeg 分阶段合成（9:16 默认、字幕、响度归一、AI 显式水印 + 隐式元数据）→ 下载成片。

接口遵循 `/api/v1`（`v1` 内只做兼容增量，破坏性变更开 `/api/v2`，响应头 `X-API-Version: v1`）；三种模式的流程检查点、权限与配额由 `erik_plan.features` + `erik_tenant.settings` 配置。

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/README.md](docs/README.md) | 文档导航：阅读顺序、文档地图、当前交付状态、分支/版本约定 |
| [docs/features.md](docs/features.md) | 功能文档：功能地图、三种模式、RBAC、生产流程、状态机、一致性、计费、审核合规、验收指标 |
| [docs/architecture.md](docs/architecture.md) | 架构与技术文档：系统架构、模块、数据、异步任务、模型网关、媒体链路、安全、部署、技术选型、扩容阈值 |
| [docs/deploy/docker.md](docs/deploy/docker.md) | Docker 部署与使用说明（含 MinIO / oss 切换） |
| [docs/media/cinetic/](docs/media/cinetic/) | 发布影片（21.5s · 1920×1080 · 30fps）：Cinetic 源码、分镜、配乐与重建说明 |
| [docs/feature-breakdown.md](docs/feature-breakdown.md) | 功能深拆：领域能力、API、数据模型、状态机、缺口与质量现状 |
| [docs/development-plan.md](docs/development-plan.md) | v1.4–v1.6 详细开发任务规划（125 项）：AI 视频生成 G5a–G5c / G7 / G12 / L3、生成流水线、审片渲染、前端与基础设施等 |
| [docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md](docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md) | 大数据分析链路实施计划：Flink 直写 Doris / Flink + Paimon + Doris 两种模式、默认关闭机制、13 项任务与验收 |
| [dev 分支](https://github.com/erikwang2013/ai-short-drama/tree/dev) | 静态官网源码 `site/` 与设计资料：DDL、API、模型网关、架构评审、ADR 等 |

## 版本与发布

- 版本号遵循 **`vX.Y.Z`**（SemVer），release 提交与 tag 只用版本号本身（如 `v1.0.3`），不加后缀或其它文字。
- **v1.3.7（2026-12-28）**：安全、计费、可靠性与运维加固：移除 nginx `/upload/` 免签旁路，上传代理仅 POST/PUT 且拒绝匿名读取；真实适配器按 usage / cost 结算（`settled_amount`），文本与字幕接入预扣 / 结算 / 释放，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502；脚本 / 分镜入队失败补偿与 503，并发导入 `FOR NO KEY UPDATE` 标记 stale 不覆盖新剧本，废弃上传清理、字幕时长 / 音频大小上限、渲染 2400s 租约 + claim token 防覆盖、Compose 重启 / 日志 / 资源限制、CI push/PR 与站点 / Compose 校验、移动导航无 JS 与焦点顺序修复、站点披露不含前端工作台；无迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7）。
- **v1.3.6（2026-12-28）**：大数据分析链路（Flink + Doris / Flink + Paimon + Doris）规划与文档 / 静态站点同步：新增 `docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md`（13 项任务 / 约 14.5 人日，P2 backlog，扩展 T9 数据仓库/BI/成本预测）；两种模式 `doris_direct`（Flink CDC → Doris）与 `lakehouse`（Flink CDC → Paimon on S3/MinIO → Doris，支持全量历史、对账与时间范围回补）；三层默认关闭（`ANALYTICS_MODE=off`、平台开关 `analytics_warehouse` `default_enabled=False`、独立 `docker-compose.analytics.yml` + `profiles: ["analytics"]`）；只读 `erik_ro` 账号、无 PII 约束、租户隔离与导出审计；启用阈值（报表 p95 > 300ms、单表 > 5000 万行、日增 > 1000 万行、历史 / 回补 / 多消费方需求）写入 `docs/architecture.md` §12；同步更新 `docs/architecture.md` §10/§12、`docs/development-plan.md`（T9 详细计划链接）、`docs/feature-breakdown.md`、`docs/features.md`、`docs/README.md`、README 中英文与静态站点；无后端运行时变更、无新增迁移 / worker / Compose 服务，API 版本随服务版本同步为 1.3.6（OpenAPI 91 paths / 120 operations 不变）。
- **v1.3.5（2026-12-27）**：新增 `POST /api/v1/auth/verify-email/bootstrap`（已完成登录的已有未验证平台管理员携带 `X-Admin-Bootstrap-Token` 完成邮箱验证，写入 `auth.admin_bootstrap_verified` 审计；OpenAPI 91 条路径 / 120 个操作）；新增可选 `SMTP_*` 邮件投递适配器（`SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` / `SMTP_STARTTLS` / `SMTP_TIMEOUT_S`，未配置时回落 `ConsoleMailer` 只记录主题，发送失败只记录错误类型且不回显正文/token）；`/readyz` 增加失败告警日志，数据库引擎增加 `connect_timeout=3`；Dockerfile 默认 `HEALTHCHECK` 为 `/healthz`（worker/beat 共用存活检查），Compose `api` 覆盖为 `/readyz`，`PLATFORM_ADMIN_BOOTSTRAP_TOKEN` 仅注入 `api`；`backend/uv.lock` 纳入仓库，CI 与 Dockerfile 使用 `uv sync --frozen` 锁定依赖；单元 / 架构测试 448 passed、集成测试 353 passed；文档与静态站点同步至 v1.3.5，静态站点补充 CSP / HSTS / X-Frame-Options / Permissions-Policy 安全头、搜索弹窗 ARIA 与背景 `inert`、移动导航 Esc 与焦点归还、灯箱焦点归还、影片文字稿，`check_ui.py` 扩展至 53 项并支持 `--require-browser`；无新增数据库迁移、worker 或 API 破坏性变更。
- **v1.3.4（2026-12-27）**：安全、就绪检查与文档 / 静态站点加固：平台管理员白名单邮箱注册必须携带一次性 `X-Admin-Bootstrap-Token`（`PLATFORM_ADMIN_BOOTSTRAP_TOKEN`，`install.sh` 自动生成并补写），管理端接口要求管理员邮箱已验证；`TRUSTED_PROXIES` 默认覆盖 Docker 宿主机网段，nginx 覆写 `X-Forwarded-For`，`client_ip` 从右向左解析可信代理链并对畸形值安全回退；新增 `/readyz`（数据库 `SELECT 1`，200/503）并接入 api / nginx 健康检查、nginx 代理与一键安装脚本；CI 集成任务先启动 api 再启动 nginx；单元 / 架构测试 445 passed、集成测试 352 passed；文档修正 `/metrics`、端口（8080/8090）与环境变量说明；静态站点新增 axe-core WCAG A/AA 审计与 `check_ui.py` 浏览器交互检查（22 passed），修复文字对比度、正文链接下划线与代码块键盘焦点，赞赏弹窗改为联系邮箱；无新增数据库迁移、worker 或 API 破坏性变更。
- **v1.3.3（2026-12-27）**：修复一键安装运行链路：ClamAV 加入 `app` 网络以访问 freshclam 更新病毒库并将健康检查路径修正为 `/usr/local/bin/clamdcheck.sh`；PgBouncer 设置 `LISTEN_PORT=6432`，健康检查与测试 override 映射（`6432:6432`）同步对齐；nginx 新增 `location /api/` 反向代理至 `api:8000`，业务 API 经 `:8080` 可达；GitHub Actions CI 调整为仅 `workflow_dispatch` 手动触发；补充 compose / nginx 架构回归测试并同步文档与静态站点；修复已在隔离环境真实执行一键安装（14 服务健康、迁移 0006、存储桶与模型种子、注册 / 登录 / 管理端接口）验证。
- **v1.3.2（2026-12-27）**：新增一键安装脚本 `deploy/scripts/install.sh`（首次运行生成随机密钥 `deploy/compose/.env`、构建并启动 14 服务 Compose 栈、等待 `api` / `nginx` 健康检查、执行 `alembic upgrade head`、`scripts/init_storage.py` 与 `scripts/seed_models.py`；支持 `HTTP_PORT`、`S3_PORT`、`ADMIN_EMAIL`、`APP_ENV`、`PYPI_INDEX_URL`、`SKIP_BUILD=1`、`WAIT_TIMEOUT`，幂等可重复执行）；README / 文档新增一键安装教程与说明；静态站点中英文安装页与版本日志同步更新；API 版本与服务版本同步为 1.3.2，无新增迁移、worker 或必填环境变量。
- **v1.2.1（2026-12-26）**：修复全部遗留缺陷（refresh 并发 CAS、跨租户登出、重置密码作废改邮箱 token、ConsoleMailer 邮件正文脱敏、租户 settings 字段级合并、邀请清理与发送失败补偿、项目软删级联/+回收站分页、剧本结构化幂等重放/失败清理/审核记录独立持久化、分镜锁定不可重排/对白 bump rev/`order_no` 唯一/`replace` 并发/直连配额锁/`If-Match` 400、上传配额复核与拒绝回收/入队失败补偿/类型纠正扩展名、NO_PRICE 跳过/参数合并校验/unit 估费/structured_output 校验/base_url 白名单/探测元数据/消费幂等/attempt CAS/目录 N+1、审计 UPDATE·DELETE 权限收口、生产媒体签名密钥与 ClamAV 校验等）；新增迁移 `0003_fix_hardening` 与 `0004_prefix_erik`（全部数据库表统一 `erik_` 前缀，含 36 张逻辑表 + 2 个审计分区，ORM/原生 SQL/测试/文档同步）；落地计费核心（`create_hold/settle_hold/release_hold`、三级预算、每日上限、80%/100% 告警、单位估费，新增 `/billing/summary`、`/billing/ledger`、`/pricing/estimate`、`/projects/{id}/costs`、`/usage` 端点）；同步更新文档、静态站点与 `docs/openapi.json`。
- **v1.3.1（2026-12-26）**：新增平台级业务关停开关（`erik_feature_switch`，迁移 `0006_feature_switches`；`registration`、`tenant_creation`、`member_invite`、`file_upload`、`llm_generation`、`asr_captions`、`video_export`、`billing_hold`；`GET/PATCH /api/v1/admin/switches` 与 `GET /api/v1/system/switches`；关闭时返回 503 `FEATURE_DISABLED`）；覆盖注册、租户创建、成员邀请、上传预签名/完成、剧本结构化/分镜生成与 LLM worker、ASR 转写与字幕 worker、视频导出创建与渲染 worker、计费预扣；审核、审计、登录与只读接口不可关闭，租户冻结与 Provider/Model/Route `enabled` 保留；同步更新文档、静态站点与 `docs/openapi.json`。
- **v1.3.0（2026-12-26）**：在 v1.2.1 修复、`erik_` 表前缀与计费核心基础上，新增迁移 `0005_video_export_captions`（`erik_video_text_overlay`、`asr` kind，37 表 / 29 RLS）；视频导出支持 20 个国内外平台预设、分辨率 1080p/2k/4k/5k/8k、比例 9:16/16:9/1:1/4:5/4:3/21:9/16:10、fps 1–120 与源帧区间裁剪、`cover/contain`、文字叠加烧录、AI 显式标识与隐式元数据、预签名下载（`/render/platforms`、`/render/presets`、`/episodes/{id}/exports`、`/render-jobs/{id}`、`/render-jobs/{id}/download`）；语音字幕支持视频上传 `purpose="video"`、`POST /episodes/{id}/captions/transcribe` 异步 ASR（`asr_mock`/`asr_openai`）、`/episodes/{id}/text-overlays` 手动/自动文字、`PATCH /text-overlays/{id}` 编辑与归一化位置拖拽；Compose 新增 `worker-audio` 与 `worker-render`（共 14 个服务）。
- **v1.2.0（2026-12-26）**：安全与稳定性加固（全局 API 限流 IP + 租户 `api_rpm`、邀请/密码校验限流、登录时序对齐、生产密钥强度校验、限流 fail-closed 选项、缓存 TTL 抖动/singleflight/负缓存、审计 meta 与 XFF/错误 request_id 修复）；MinIO / erikwang2013/oss 双对象存储与 `S3_PRESIGN_MODE=post|put`、nginx 8090 S3 上传代理、`scripts/init_storage.py`；新增 Anthropic Claude / Google Gemini 适配器与国内外主流大模型 Provider 预设、管理端配置接口地址与加密密钥及连通性探测（存储已保存平台密钥）；新增架构设计/功能设计/请求周期/生命周期中英 SVG 图并更新 README 项目功能与项目目录；同步更新文档、静态站点与 `docs/openapi.json`。
- **v1.1.0（2026-12-26）**：后端生产内核第一阶段交付：数据库基线迁移与 RLS、认证与租户/RBAC/Entitlements、API 约定与安全头、审计与软删、CI 架构护栏、模型网关与模型目录/seed、项目/剧集/剧本结构化与确认、场景/镜头分镜表（乐观锁/排序/复制/批量更新/对白行/分镜生成/Preflight）、上传预签名与扫描（ClamAV/去 EXIF/媒体审核）；同步更新文档、环境变量说明与 `docs/openapi.json`。
- **v1.0.14（2026-12-26）**：新增说明/架构/功能文档（`docs/README.md`、`architecture.md`、`features.md`）与发布影片（`docs/media/cinetic/`），README 文档索引更新。
- **v1.0.13（2026-12-25）**：主分支移除 `site/` 静态官网与站点部署配置（仅保留在 `dev` 分支）。
- **v1.0.12（2026-12-25）**：README 增加详细的安装与使用说明（中英文）。
- **v1.0.5（2026-12-25）**：增加独立英文版 README（`README.en.md`）与中英文互链。
- **v1.0.4（2026-12-25）**：README 项目宠物改为横向排列（64px 小尺寸资源）。
- **v1.0.3（2026-12-25）**：主分支移除开发设计文档并移至 `dev` 分支，README 与站点副本同步。
- **v1.0.2（2026-12-25）**：增加 Apache-2.0 开源协议（LICENSE、README、官网许可信息）。
- **v1.0.1（2026-12-25）**：README 项目宠物多形态移至文末。
- **v1.0.0（2026-12-25）**：初始版本（产品方案、静态官网、Docker 部署、项目宠物、README、后端脚手架）。

## 项目宠物：小剧灵（Drama Sprite）

「小剧灵」是一只戴着场记板、自带胶片与星光的片场小精灵，是项目的品牌形象。本仓库单独保存一套宠物资源于 `assets/pet/`（官网使用同一套）。

![小剧灵·挥手](assets/pet/readme/pet-wave.svg) ![小剧灵·待机](assets/pet/readme/pet-idle.svg) ![小剧灵·思考](assets/pet/readme/pet-think.svg) ![小剧灵·写码](assets/pet/readme/pet-code.svg) ![小剧灵·奔跑](assets/pet/readme/pet-run.svg) ![小剧灵·庆祝](assets/pet/readme/pet-celebrate.svg) ![小剧灵·睡觉](assets/pet/readme/pet-sleep.svg)

挥手（README 顶部 / 官网首页）· 待机（页面点缀）· 思考（项目介绍）· 写码（安装文档）· 奔跑（官网返回顶部，无文字）· 庆祝（版本发布）· 睡觉（404 页面）

## 赞赏支持

如果这个项目对你有帮助，欢迎扫码赞赏支持作者：

| 微信支付 | 支付宝 |
|---|---|
| ![微信支付赞赏码](docs/weixinpay.png) | ![支付宝赞赏码](docs/alipay.png) |

## 开源协议

本项目基于 [Apache License 2.0](LICENSE) 开源，Copyright 2026 erikwang2013。

商业授权、企业授权、白标 / 私有化定制或其他条款咨询，请联系 [erik@erik.xyz](mailto:erik@erik.xyz)。

## 链接

- 作者：[艾瑞可 erik](https://erik.xyz)
- GitHub：[erikwang2013/ai-short-drama](https://github.com/erikwang2013/ai-short-drama)
- 官网 / 文档站：[package.erik.xyz/ai-short-drama](https://package.erik.xyz/ai-short-drama/)
- 对象存储：MinIO 或 [erikwang2013/oss](https://github.com/erikwang2013/oss)
- 商业授权：[erik@erik.xyz](mailto:erik@erik.xyz)

![小剧灵庆祝](assets/pet/pet-celebrate.svg)
