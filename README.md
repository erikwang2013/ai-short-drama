简体中文 | [English](README.en.md)

# AI 短剧生产系统

![项目宠物：小剧灵](assets/pet/pet-wave.svg)

**一套生产内核 + 三种工作台皮肤**：把故事/剧本结构化为分镜，绑定角色、场景、道具、服装等资产，通过异步流水线生成关键帧、视频、配音、字幕并合成导出；同时支持人工审核、版本管理、批量重跑、成本治理与多租户协作。

[艾瑞可 erik](https://erik.xyz) · [官网 / 文档站](https://package.erik.xyz/ai-short-drama/) · [GitHub 仓库](https://github.com/erikwang2013/ai-short-drama) · [Docker 部署](docs/deploy/docker.md) · [静态站点源码](site/index.html) · [开源协议 Apache-2.0](LICENSE)

## 项目简介

AI 短剧生产系统的核心不是「AI 生成视频」，而是**短剧生产状态管理系统**：

- **结构化镜头（Shot）是核心聚合根**：景别、机位、运镜、动作、对白、情绪、时长、资产绑定、连续性锚点全部落库，由状态机驱动。
- **资产库保障一致性**：角色 / 场景 / 道具 / 服装 / 风格统一为 `asset + asset_version`；参考图注入 + 轴线/站位约束 + 生成后规则校验 + 人工审片，四层保障。
- **状态机 + 任务队列保障可重跑**：任意镜头、任意阶段可单镜头重跑 / 批量重跑；每次 provider 调用单独落 `generation_attempt`，失败可追溯。
- **审片与版本保障可交付**：审片队列、版本快照与恢复、FFmpeg 分阶段合成导出、AI 生成显式 + 隐式标识。
- **多租户与计费支撑三类客户**：同一内核，通过 `plan + tenant.settings` 配置化出三种模式与计费。
- **模型网关隔离供应商**：`provider → provider_model → model_route → model_price` 全部 DB 驱动，多模型接入、按用途路由、transient fallback、租户 BYOK。
- **安全是默认值**：PostgreSQL RLS + 对象级授权、上传扫描、审核门禁、授权留痕、计费预扣、审计留痕、SSRF/沙箱等安全基线。

当前版本 **v1.0.14**：完成规划基线（4 轮 PM 评审、2 轮架构评审、模型网关、范围冻结、67 项开发任务拆解）、说明/架构/功能文档、静态官网、发布影片、Docker 部署支持与后端脚手架（W1 任务 F1–F3 已交付）。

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
| 计费与成本 | credits 账本、`credit_hold` 预扣/结算/释放、三级预算（项目/剧集/镜头）、每日上限、80%/100% 告警、成本-收入毛利 |
| 审核与合规 | 输入/输出双向内容审核门禁与人工复核队列、AI 显式+隐式标识、独立产物隐式元数据、授权校验 |
| 安全基线 | RLS + 对象级授权、跨租户 404、Argon2id + JWT 轮换/重用检测、上传扫描/去 EXIF/防炸弹、SSRF/DNS rebinding 防护、审计只追加、密钥加密与轮换 |
| 协作 | 审片队列、时间点批注、通知中心（站内+邮件）、回收站/恢复、审计日志、运营后台 |
| 三种模式 | 快速创作（personal）/ 工作室生产（team）/ 企业项目（enterprise）共用同一内核，配置化流程检查点与权限 |

### 三种工作模式

| 模式 | 用户 | 核心诉求 | 形态 |
|---|---|---|---|
| 快速创作 | C 端个人创作者 | 低门槛、快出片、便宜 | 向导式、模板化、一键生成、少量替换 |
| 工作室生产 | MCN / 小工作室（P0 / MVP） | 批量、协作、资产复用、成本可控 | 分镜表、资产库、批量任务、审片队列、成本看板 |
| 企业项目 | B 端制作团队 | 权限、审批、审计、私有化、SLA | 多级审批、审计导出、API、私有化、组织隔离 |

## 项目架构

![系统架构图](docs/assets/zh/architecture.svg)

![生产流水线](docs/assets/zh/pipeline.svg)

**技术栈**：Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2（同步 + psycopg3）· Alembic · Celery + RabbitMQ · Redis · PostgreSQL 18（`uuidv7()`、RLS、审计月分区）· MinIO 或 [erikwang2013/oss](https://github.com/erikwang2013/oss)（S3 兼容）· nginx 媒体网关 · FFmpeg（分阶段渲染、AI 标识）· Vue3 + TypeScript + Vite + Pinia + TanStack Query + Naive UI · OpenTelemetry + Prometheus + Sentry。

**模块化单体（`backend/app/modules/`）**：`auth` · `tenant` · `project` · `script` · `storyboard` · `asset` · `moderation` · `generation` · `continuity` · `review` · `render` · `billing` · `notification` · `audit`。

**关键设计**：

- 所有生成（含 LLM 结构化）落 `generation_task`，每次重试/fallback 落 `generation_attempt`；两段式视频任务轮询不占 worker。
- 任务快照（`input_snapshot` / `render_job.shot_versions`）冻结输入，配置变更不影响已排队任务。
- 模型网关：`provider → provider_model → model_route（tenant? × kind × purpose × priority）→ model_price（effective_from）`；新增供应商 = 新 adapter 类 + 后台配置。
- 对象存储走 S3 兼容协议：默认 MinIO，可切自研 `erikwang2013/oss`（`S3_ENDPOINT` 切换，上传签名支持 `S3_PRESIGN_MODE=post|put`）。
- API 版本化：所有业务接口挂在 `/api/v1`；`v1` 内只做兼容增量，破坏性变更开 `/api/v2`，响应头 `X-API-Version: v1`；`/healthz`、`/readyz`、`/metrics` 例外。

![模型网关](docs/assets/zh/model-gateway.svg)

更多设计见 [docs/README.md](docs/README.md)（文档导航）、[docs/architecture.md](docs/architecture.md)、[docs/features.md](docs/features.md)、[docs/plan.md](docs/plan.md)、[docs/model-gateway.md](docs/model-gateway.md) 与 [docs/adr/](docs/adr/)。

## 项目结构

```text
ai-short-drama/
├── README.md                    # 本文件：简介 / 结构 / 架构 / 部署入口
├── assets/pet/                  # 项目宠物「小剧灵」独立资源（7 种形态 SVG）
├── backend/                     # Python 3.12 + FastAPI 后端（模块化单体）
│   ├── app/
│   │   ├── main.py              # FastAPI 入口（/healthz）
│   │   ├── core/                # 配置、DB/RLS 上下文、安全、中间件（按计划逐步落地）
│   │   ├── modules/             # auth/tenant/project/script/storyboard/asset/...（规划）
│   │   ├── providers/           # ProviderAdapter 注册表与适配器（规划）
│   │   └── workers/             # Celery app 与任务（规划）
│   ├── tests/                   # unit / architecture / integration / security / e2e
│   ├── alembic/                 # 数据库迁移（规划）
│   ├── pyproject.toml           # 依赖声明（uv.lock 本地生成、不提交）
│   └── Dockerfile               # 后端镜像（非 root，含 ffmpeg + 中文字体）
├── deploy/
│   ├── compose/                 # docker-compose.yml + test override + .env.example
│   ├── nginx/                   # 媒体网关 secure_link 配置（规划）
│   ├── site/                    # 静态官网镜像（nginx 子路径托管）
│   └── scripts/                 # deploy.sh 等运维脚本
├── docs/
│   ├── plan.md                  # 总体规划与 10 周排期
│   ├── schema.sql               # 36 张核心表 DDL + RLS + 分区 + seed
│   ├── api.md                   # /api/v1 接口清单与版本策略
│   ├── celery-tasks.md          # 队列 / 任务 / 状态机 / 幂等重试
│   ├── model-gateway.md         # 多模型接入与配置
│   ├── mode-config.md           # 三种模式配置表
│   ├── architecture-*.md        # 架构评审记录
│   ├── pm-additions*.md         # PM 评审补充（P0 已合入）
│   ├── scope-freeze.md          # 范围冻结
│   ├── deploy/docker.md         # Docker 部署与使用说明
│   ├── adr/                     # 架构决策记录 ADR-0001..0005
│   ├── assets/                  # 架构/流水线等示意图
│   └── superpowers/plans/       # 67 项开发任务（总纲 + 8 份子计划）
├── site/                        # 静态官网（中英文独立页面与图片、three.js、搜索、404）
└── docker-compose 见 deploy/compose/
```

## 安装与使用说明

### 环境要求

- Docker Engine 24+ 与 Docker Compose v2（推荐部署方式）
- 本地开发：Python 3.12+ 与 uv；前端（规划中）Node 20+ 与 pnpm
- 端口：默认只对外发布 nginx `HTTP_PORT=8080`，数据服务仅在内部网络可达
- 磁盘：建议 ≥ 10 GB；首次构建需访问 Debian 源与 PyPI（国内网络见「对象存储与构建加速」）

### Docker 安装步骤

```bash
# 1. 获取代码
git clone https://github.com/erikwang2013/ai-short-drama.git
cd ai-short-drama

# 2. 准备环境变量（生产环境务必替换所有 change-me）
cp deploy/compose/.env.example deploy/compose/.env
$EDITOR deploy/compose/.env

# 3. 构建并启动整套栈（PostgreSQL 18 + PgBouncer + RabbitMQ + Redis + MinIO + API + Worker + Beat + nginx）
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build

# 4. 查看状态与健康检查
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl http://localhost:8080/healthz     # 期望返回 {"status":"ok"}

# 5. 常用操作
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env logs -f api   # 查看日志
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down         # 停止（保留数据卷）
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down -v      # 停止并删除数据卷（慎用）
```

也可使用封装脚本：`deploy/scripts/deploy.sh up|ps|logs|down|build|site`。

业务模块落地后（W1–W10 任务），初始化命令（规划）：

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run alembic upgrade head
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run python scripts/seed_models.py
```

### 本地开发

```bash
cd backend && uv sync && uv run pytest -q && uv run uvicorn app.main:app --reload
cd frontend && pnpm install && pnpm dev   # 规划中（W1 任务 FE1 起）
```

### 对象存储与构建加速

- 对象存储默认使用 MinIO；如需改用自研分布式对象存储 [erikwang2013/oss](https://github.com/erikwang2013/oss)（S3 兼容），设置 `S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET` 即可，业务代码无需改动。
- 国内网络构建慢：在 `.env` 设置 `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`，并为 Docker 配置镜像加速；`uv.lock` 不入库（本地保留），镜像构建时按 `pyproject.toml` 解析依赖。

### 静态官网部署

静态官网可单独容器化部署（子路径 `/ai-short-drama/`）：

```bash
docker build -f deploy/site/Dockerfile -t ai-short-drama-site .
docker run -d -p 8080:80 ai-short-drama-site
```

完整部署说明、环境变量表、备份恢复与故障排查见 [docs/deploy/docker.md](docs/deploy/docker.md)。

## 使用说明（规划流程）

1. **建项目 / 导剧本**：创建项目与剧集，导入剧本原文。
2. **结构化确认**：异步 LLM 提取场景、角色、动作、对白 → 人工确认生成场景。
3. **分镜表**：按场景生成分镜（不整集一次输出），人工编辑 / 排序 / 复制 / 锁定。
4. **资产绑定**：角色 / 场景 / 道具 / 服装资产 + 参考图 + 授权记录绑定到镜头。
5. **生成**：估费确认 → 关键帧 → 视频（两段式）→ 配音（按对白行）；全程审核门禁与失败可重跑。
6. **连续性 / 审片**：规则校验 → 审片队列（通过 / 驳回 / 需修改）→ 版本对比与恢复。
7. **合成导出**：FFmpeg 分阶段合成（9:16 默认、字幕、响度归一、AI 显式水印 + 隐式元数据）→ 下载成片。

接口遵循 `/api/v1`（版本策略见 [docs/api.md](docs/api.md)）；三种模式的流程检查点、权限与配额由 `plan.features` + `tenant.settings` 配置。

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/README.md](docs/README.md) | 文档导航：阅读顺序、文档地图、当前交付状态、分支/版本约定 |
| [docs/features.md](docs/features.md) | 功能文档：功能地图、三种模式、RBAC、生产流程、状态机、一致性、计费、审核合规、验收指标 |
| [docs/architecture.md](docs/architecture.md) | 架构与技术文档：系统架构、模块、数据、异步任务、模型网关、媒体链路、安全、部署、技术选型、扩容阈值 |
| [docs/plan.md](docs/plan.md) | 总体规划、模块边界、关键实现取舍、10 周排期、验收指标、路线图 |
| [docs/schema.sql](docs/schema.sql) | PostgreSQL 18 核心表 DDL（36 表 + audit_log 月分区 + 28 条 RLS）+ seed |
| [docs/api.md](docs/api.md) | `/api/v1` 接口清单、版本策略、状态码与 SSE 事件 |
| [docs/celery-tasks.md](docs/celery-tasks.md) | 队列划分、任务清单、镜头状态机、模型路由 fallback、测试门禁 |
| [docs/model-gateway.md](docs/model-gateway.md) | 多模型接入配置、路由解析、BYOK、计价 |
| [docs/mode-config.md](docs/mode-config.md) | 三种模式能力矩阵与配置示例 |
| [docs/architecture-review.md](docs/architecture-review.md) / [docs/architecture-review-r2.md](docs/architecture-review-r2.md) | 两轮架构评审记录 |
| [docs/architecture-readiness.md](docs/architecture-readiness.md) | 架构就绪清单（PoC、扩容阈值、CI 护栏） |
| [docs/pm-additions.md](docs/pm-additions.md) 等 r2–r4 | PM 评审补充（安全、合规、收尾加固） |
| [docs/scope-freeze.md](docs/scope-freeze.md) | 范围冻结与变更控制 |
| [docs/deploy/docker.md](docs/deploy/docker.md) | Docker 部署与使用说明（含 MinIO / oss 切换） |
| [docs/media/cinetic/](docs/media/cinetic/) | 发布影片（21.5s · 1920×1080 · 30fps）：Cinetic 源码、分镜、配乐与重建说明 |
| [docs/adr/](docs/adr/) | 架构决策记录（队列、媒体网关、数据层、前端工程、可观测性、Cinetic motion design） |
| [docs/superpowers/plans/](docs/superpowers/plans/) | 67 项可执行开发任务（总纲 + 8 份子计划，W1–W10） |
| [site/](site/) | 静态官网源码（中英文、响应式、three.js、搜索、404；部署于 https://package.erik.xyz/ai-short-drama） |

## 开发任务与路线

- **Phase 1（MVP，W1–W10）**：最小生产闭环 + 审核门禁 + AI 标识 + 授权留痕 + credit 账本/预扣 + 三级预算 + 安全基线；P0 工作室专业台。任务拆解见 [docs/superpowers/plans/2026-12-25-ai-short-drama-mvp.md](docs/superpowers/plans/2026-12-25-ai-short-drama-mvp.md)。
- **Phase 2**：多候选抽卡、外部审片链接、对口型 Lip-sync、音乐/音效库、帧级批注、租户 BYOK/自定义路由 UI、支付/订阅等。
- **Phase 3**：SSO/SCIM、多级审批、开放 API/Webhook、私有化部署包、SLA 等企业能力。

## 版本与发布

- 版本号遵循 **`vX.Y.Z`**（SemVer），release 提交与 tag 只用版本号本身（如 `v1.0.0`、`v1.0.1`），不加后缀或其它文字。
- **v1.0.0（2026-12-25）**：规划基线（PM 四轮 + 架构两轮评审、模型网关、范围冻结、67 项任务计划）、静态官网（中英文/响应式/three.js/搜索/404）、Docker 部署（后端镜像 + compose + 静态站镜像 + 文档）、项目宠物「小剧灵」及本 README。
- 后续变更见 [docs/superpowers/plans/](docs/superpowers/plans/) 实施记录与版本日志。

## 项目宠物：小剧灵（Drama Sprite）

「小剧灵」是一只戴着场记板、自带胶片与星光的片场小精灵，是项目的品牌形象。本仓库单独保存一套宠物资源于 `assets/pet/`（官网 `site/` 使用同一套）。

![小剧灵·挥手](assets/pet/readme/pet-wave.svg) ![小剧灵·待机](assets/pet/readme/pet-idle.svg) ![小剧灵·思考](assets/pet/readme/pet-think.svg) ![小剧灵·写码](assets/pet/readme/pet-code.svg) ![小剧灵·奔跑](assets/pet/readme/pet-run.svg) ![小剧灵·庆祝](assets/pet/readme/pet-celebrate.svg) ![小剧灵·睡觉](assets/pet/readme/pet-sleep.svg)

挥手（README 顶部 / 官网首页）· 待机（页面点缀）· 思考（功能迭代）· 写码（安装文档）· 奔跑（官网返回顶部，无文字）· 庆祝（里程碑 / 发布）· 睡觉（404 页面）

## 开源协议

本项目基于 [Apache License 2.0](LICENSE) 开源，Copyright 2026 erikwang2013。

## 链接

- 作者：[艾瑞可 erik](https://erik.xyz)
- GitHub：[erikwang2013/ai-short-drama](https://github.com/erikwang2013/ai-short-drama)
- 官网 / 文档站：[package.erik.xyz/ai-short-drama](https://package.erik.xyz/ai-short-drama/)
- 对象存储：MinIO 或 [erikwang2013/oss](https://github.com/erikwang2013/oss)

![小剧灵庆祝](assets/pet/pet-celebrate.svg)
