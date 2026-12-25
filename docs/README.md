# 文档导航（说明文档）

> 项目：**AI 短剧生产系统** —— 短剧生产状态管理系统（一套生产内核 + 三种工作台皮肤）。
> 当前状态（2026-12-26，v1.0.14）：规划与脚手架基线；静态官网（dev 分支）、Docker 部署、项目宠物、英文 README、Apache-2.0 许可、Cinetic 发布影片已交付；后端业务模块按 67 项任务计划实施（W1 任务 F1–F3 已完成）。

## 怎么读

1. [README](../README.md)（[English](../README.en.md)）— 产品简介、项目架构、项目结构、安装与使用、宠物、许可
2. [features.md](features.md) — 功能文档：功能地图、三种模式、角色权限、端到端流程、状态机、计费与合规、验收指标
3. [architecture.md](architecture.md) — 架构与技术文档：系统架构、模块、领域模型、异步任务、模型网关、媒体链路、数据/安全、部署、技术选型、扩容阈值
4. [deploy/docker.md](deploy/docker.md) — Docker 部署与使用说明（含 MinIO / `erikwang2013/oss` 切换、备份、排障）
5. [media/cinetic/README.md](media/cinetic/README.md) — 发布影片：21.5s 发布片、分镜、源码、原创配乐与重建说明
6. [dev 分支 docs/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs) — 总体规划、DDL、API、Celery 任务、模型网关、模式配置、架构评审、ADR 与 67 项开发任务

## 文档地图

| 类别 | 文档 | 内容 |
|---|---|---|
| 说明 / 导航 | 本文件、[README.md](../README.md)、[README.en.md](../README.en.md) | 项目简介、结构、架构概览、安装使用、宠物、英文版 |
| 功能文档 | [features.md](features.md) | 功能地图、三种模式、RBAC、生产流程、镜头状态机、一致性、计费、审核合规、验收指标、路线 |
| 架构 / 技术 | [architecture.md](architecture.md) | 架构总览、模块化单体、数据架构、异步任务、模型网关、媒体/渲染链路、安全、部署、技术选型、演进阈值 |
| 部署运维 | [deploy/docker.md](deploy/docker.md) | Docker Compose、环境变量、MinIO/oss、备份恢复、排障 |
| 发布影片 | [media/cinetic/README.md](media/cinetic/README.md) | Cinetic 发布影片（21.5s · 1920×1080 · 30fps）：分镜、源码、原创配乐、重建说明 |
| 产品规划（dev） | [plan.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/plan.md)、[mode-config.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/mode-config.md)、[scope-freeze.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/scope-freeze.md)、[pm-additions.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/pm-additions.md) 等 | 定位、关键取舍、10 周排期、三模式配置、范围冻结、PM 评审补充（r1–r4） |
| 数据 / 接口（dev） | [schema.sql](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/schema.sql)、[api.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/api.md) | PostgreSQL 18 核心表 DDL（36 表 + RLS + 分区 + seed）、`/api/v1` 接口清单与版本策略 |
| 异步任务（dev） | [celery-tasks.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/celery-tasks.md) | 队列划分、任务清单、镜头状态机、模型路由 fallback、幂等/重试/测试门禁 |
| 模型网关（dev） | [model-gateway.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/model-gateway.md) | 多模型接入配置、路由解析、BYOK、计价 |
| 架构评审 / 决策（dev） | [architecture-review.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-review.md)、[architecture-review-r2.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-review-r2.md)、[architecture-readiness.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/architecture-readiness.md)、[adr/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/adr) | 两轮架构评审、就绪清单（PoC/阈值/CI 护栏）、ADR-0001..0006 |
| 开发任务（dev） | [superpowers/plans/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/superpowers/plans) | 总纲 + 8 份子计划，共 67 项可执行任务（W1–W10） |
| 静态官网（dev） | [site/README.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/site/README.md) | 中英文官网（14 页、独立语言图片、three.js、搜索、灯箱、404、SEO），仅 dev 分支 |
| 图片素材 | [assets/](assets/)、[../assets/pet/](../assets/pet/) | 中英文架构/流水线示意图；项目宠物「小剧灵」7 形态 |

## 当前交付状态（2026-12-26）

| 交付项 | 状态 |
|---|---|
| 规划与评审（4 轮 PM + 2 轮架构 + 模型网关 + 范围冻结 + 67 任务拆解） | ✅ 完成（文档在 dev 分支） |
| 后端脚手架 F1（FastAPI `/healthz`、Settings、uv、ruff/mypy/pytest） | ✅ 已交付 |
| Compose 栈 F2（PG18 / PgBouncer / RabbitMQ / Redis / MinIO / API / Worker / Beat / nginx + 测试 override，13 项架构测试） | ✅ 已交付 |
| PG18 + PgBouncer + RLS PoC F3（uuidv7 / RLS / prepared statements / `SKIP LOCKED`，4 项集成测试） | ✅ 已交付 |
| Docker 部署（`backend/Dockerfile`、`deploy/scripts/deploy.sh`、`docs/deploy/docker.md`；静态站镜像 `deploy/site/` 仅 dev 分支） | ✅ 已交付 |
| 静态官网（中英文 14 页、独立语言图片、three.js、搜索、灯箱、打赏二维码占位、404、SEO） | ✅ 已交付（`site/`，仅 dev 分支） |
| 项目宠物「小剧灵」7 形态 + README 横排 + 中英文 README 互链 + Apache-2.0 | ✅ 已交付 |
| 发布影片（Cinetic Studio 方案 A：21.5s 1080p30 原创合成配乐 + 可编辑源码） | ✅ 已交付（`docs/media/cinetic/`） |
| 业务模块（auth/tenant/project/script/storyboard/asset/moderation/generation/continuity/review/render/billing/notification/audit）+ 前端工作台 | ⏳ 按 67 项任务计划实施（F4 起） |

## 分支、版本与文档约定

- `main`：发布分支 —— README、LICENSE、`deploy/`、`backend/` 脚手架、基础文档与发布影片；不含开发规划文档、开发任务与静态站点。
- `dev`：开发分支 —— 全部开发文档、任务计划、`site/` 静态官网源码与站点部署配置。
- 版本号遵循 **`vX.Y.Z`**（SemVer），release 提交与 tag 只用版本号本身（如 `v1.0.14`）。
- 功能/架构/接口/数据模型变更时，同步更新本目录对应文档；详细设计与任务记录在 dev 分支，`uv.lock` 等 lock 文件不入库（本地保留）。
