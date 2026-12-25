/* Client-side search index. URLs are relative to the site root.
   zh: about.html#modes   |   en: en/about.html#modes */
window.SITE_SEARCH = {
  "zh": [
    {
      "title": "AI 短剧生产系统",
      "url": "index.html#top",
      "section": "首页",
      "text": "短剧生产状态管理系统：结构化镜头数据驱动生成，资产库保障一致性，状态机 + 任务队列保障可重跑，审片与版本保障可交付，多租户与计费支撑三类客户。",
      "keywords": "首页 总览 hero 短剧 生产 状态管理 AI Short Drama"
    },
    {
      "title": "六段生产流水线",
      "url": "index.html#pipeline",
      "section": "首页",
      "text": "剧本 → 分镜 → 资产 → 生成 → 审片 → 导出。Shot 是聚合根，每一步的状态持久化、幂等、可重跑，人工审片是特性而不是补丁。",
      "keywords": "流水线 pipeline 剧本 分镜 资产 生成 审片 导出 六段 闭环"
    },
    {
      "title": "三种工作台模式",
      "url": "index.html#modes",
      "section": "首页",
      "text": "一套生产内核，三种工作台皮肤：快速创作（P1）、工作室生产（P0 / MVP）、企业项目（P2）。皮肤、流程检查点、配额与计费由 plan + tenant.settings 决定。",
      "keywords": "模式 快速创作 工作室 企业 皮肤 工作台 personal team enterprise 三种模式"
    },
    {
      "title": "多模型网关与治理",
      "url": "index.html#governance",
      "section": "首页",
      "text": "DB 驱动的模型网关：provider → provider_model → model_route → model_price，服务端 resolve_candidates 选路；安全合规默认开启，预扣结算、三级预算与并发配额兜住成本。",
      "keywords": "模型网关 治理 安全 合规 成本 预算 路由 fallback 预扣 配额"
    },
    {
      "title": "开始使用",
      "url": "index.html#start",
      "section": "首页",
      "text": "从安装文档准备本地依赖并启动整套服务，或直接阅读使用说明了解建项目、分镜表、资产绑定、审片到导出的完整生产流程。",
      "keywords": "开始 入口 安装 使用 下载 快速开始 start"
    },
    {
      "title": "项目定位与目标用户",
      "url": "about.html#positioning",
      "section": "项目介绍",
      "text": "面向 MCN / 小工作室、企业项目团队与个人创作者，用一套生产内核支撑快速创作、工作室生产、企业项目三类客户；当前版本 v1.0.0 交付规划基线、静态官网、Docker 部署支持与后端脚手架。",
      "keywords": "定位 目标用户 客户 MCN 工作室 企业 创作者 项目介绍"
    },
    {
      "title": "设计原则与关键取舍",
      "url": "about.html#principles",
      "section": "项目介绍",
      "text": "结构化镜头数据驱动生成；状态机 + 任务队列，worker 无状态可重跑；先模块化单体，按阈值再拆服务；幂等、先预扣后调用；安全合规默认开启且不可关闭。",
      "keywords": "原则 取舍 设计 状态机 任务队列 模块化单体 幂等 架构原则"
    },
    {
      "title": "核心生产对象与数据模型",
      "url": "about.html#objects",
      "section": "项目介绍",
      "text": "Tenant → Project → Episode → Scene → Shot → Asset / asset_version → generation_task / generation_attempt → shot_version → review → render_job。Shot 是聚合根，共 36 张核心表。",
      "keywords": "对象 数据模型 shot asset render_job 聚合根 36 张表 tenant project episode scene"
    },
    {
      "title": "三种模式对比",
      "url": "about.html#modes",
      "section": "项目介绍",
      "text": "快速创作、工作室生产、企业项目在皮肤、暴露对象、流程检查点、并发与计费、模型路由、审核标识六个维度上的差异对比；新增模式 = 新增 plan / preset 配置。",
      "keywords": "模式对比 表格 权限 检查点 并发 计费 路由 审核 企业 工作室 快速创作"
    },
    {
      "title": "系统架构",
      "url": "about.html#architecture",
      "section": "项目介绍",
      "text": "模块化单体 FastAPI /api/v1，Celery Workers + RabbitMQ 两段式任务，模型网关 ProviderAdapter，nginx 唯一入口，媒体网关 /media/{key}，PostgreSQL 18 + Redis + MinIO。",
      "keywords": "架构 模块化单体 celery rabbitmq nginx fastapi 媒体网关 postgresql redis minio 两段式"
    },
    {
      "title": "一致性四层防线",
      "url": "about.html#consistency",
      "section": "项目介绍",
      "text": "资产 ID 绑定 → 参考图注入 → 轴线 / 站位约束 continuity_anchor → 生成后规则校验 + 人工审片兜底；input_snapshot、render_job.shot_versions 与 shot.rev + locked 锁住版本漂移。",
      "keywords": "一致性 角色 场景 连续性 continuity anchor snapshot 漂移 参考图 资产绑定"
    },
    {
      "title": "多模型网关与路由",
      "url": "about.html#gateway",
      "section": "项目介绍",
      "text": "provider、provider_model、model_route、model_price、provider_credential；服务端 resolve_candidates 选路，客户端不能指定 provider / model；仅 transient 错误 fallback ≤ 2 次，content / moderation_blocked / invalid 永不 fallback。",
      "keywords": "模型网关 provider model_route model_price fallback 路由 熔断 BYOK 快照 credential"
    },
    {
      "title": "安全与合规基线",
      "url": "about.html#security",
      "section": "项目介绍",
      "text": "nginx 唯一入口、Argon2id、JWT 轮换与重用检测、auth_version 即时失效、RLS + 对象级授权、跨租户一律 404、上传 magic bytes 与 ClamAV、SSRF 防护、双向内容审核、显式 + 隐式 AI 标识、授权留痕。",
      "keywords": "安全 合规 rls 审核 水印 授权 jwt argon2id 跨租户 上传 ssrf"
    },
    {
      "title": "技术栈",
      "url": "about.html#stack",
      "section": "项目介绍",
      "text": "后端 Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL 18 + PgBouncer + Redis + RabbitMQ + MinIO + Celery；前端 Vue 3 + TypeScript + Naive UI + TanStack Query + Pinia；部署 Docker Compose + nginx。",
      "keywords": "技术栈 python vue fastapi postgresql redis rabbitmq minio celery typescript nginx"
    },
    {
      "title": "开源协议 Apache-2.0",
      "url": "about.html#stack",
      "section": "项目介绍",
      "text": "本项目基于 Apache License 2.0 开源，Copyright 2026 erikwang2013；完整协议文本见仓库 LICENSE 文件（https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE），使用说明 FAQ 亦有说明。",
      "keywords": "开源协议 license apache apache-2.0 许可 版权 copyright erikwang2013 商用"
    },
    {
      "title": "发布影片 Launch Film",
      "url": "index.html#film",
      "section": "首页",
      "text": "21.5 秒发布短片：EP01 · SC03 · SH07 走过剧本 → 分镜 → 资产 → 生成 → 审片 → 导出全流程；1920×1080 · 30 fps · 原创合成配乐，Cinetic Studio 代码渲染，源码与分镜见 docs/media/cinetic。",
      "keywords": "发布影片 launch film 视频 video 短片 mp4 cinetic 配乐 片花 sh07"
    },
    {
      "title": "Phase 1 MVP 10 周计划",
      "url": "roadmap.html#phase1",
      "section": "功能迭代",
      "text": "W1–W10：9 周计划 + W10 缓冲。里程碑 M1 W2 分镜表、M2 W4 关键帧闭环、M3 W6 审片 + 导出、M4 W9 30 镜头单集验收。",
      "keywords": "路线图 MVP 10周 W1 W10 计划 phase1 里程碑 M1 M2 M3 M4"
    },
    {
      "title": "三项技术 PoC",
      "url": "roadmap.html#poc",
      "section": "功能迭代",
      "text": "W1 头两天先做三项 PoC：PG18 + PgBouncer + asyncpg、nginx secure_link 媒体网关、Celery + RabbitMQ 两段式视频任务；任一项失败立刻调整设计。",
      "keywords": "PoC 技术验证 PgBouncer secure_link celery rabbitmq 两段式 风险"
    },
    {
      "title": "Phase 2 创作与运营扩展",
      "url": "roadmap.html#phase2",
      "section": "功能迭代",
      "text": "W11–W20：多候选抽卡、外部审片链接、Lip-sync、BGM / SFX、帧级批注、跨场景跨集连续性、CSV / Excel、Webhook、支付订阅发票、BYOK 自定义路由 UI、C 端快速创作向导。",
      "keywords": "phase2 抽卡 lip-sync 对口型 webhook 支付 订阅 运营 批注 模板"
    },
    {
      "title": "Phase 3 企业级能力",
      "url": "roadmap.html#phase3",
      "section": "功能迭代",
      "text": "W21+：SSO（OIDC / SAML）+ SCIM、多级审批 + SLA、审计导出与留存、开放 API + IP allowlist、私有化部署 compose → helm、KMS / 离线 license、DPA / 渗透报告、SLA 监控与结算。",
      "keywords": "phase3 企业 sso saml scim 审批 私有化 helm sla 审计 开放api"
    },
    {
      "title": "优先级 P0 / P1 / P2",
      "url": "roadmap.html#priorities",
      "section": "功能迭代",
      "text": "P0 为已冻结的 MVP 基线，只接受缺陷 / 安全 / 合规 / 试点阻塞；P1 进入 Phase 2；P2 进入 Phase 3 或 backlog。",
      "keywords": "优先级 P0 P1 P2 范围 排期 backlog"
    },
    {
      "title": "范围冻结规则",
      "url": "roadmap.html#freeze",
      "section": "功能迭代",
      "text": "2026-12-25 第五轮评审冻结 P0：只接受线上缺陷、P0 安全漏洞、合规硬要求、种子试点阻塞项；新增需求须写明替换的已排期项并经负责人确认；W6 末复核，W7 起种子试点。",
      "keywords": "范围冻结 freeze 变更控制 第五轮 2026-12-25 W6 W7 试点"
    },
    {
      "title": "v1.0.0 版本发布",
      "url": "changelog.html#v100",
      "section": "版本日志",
      "text": "2026-12-25 v1.0.0：规划基线（4 轮 PM 评审、2 轮架构评审、模型网关、范围冻结、67 项任务拆解）+ 中英双语静态官网 + Docker 部署支持 + 项目宠物「小剧灵」与 README。",
      "keywords": "版本 日志 v1.0.0 发布 规划基线 静态官网 Docker 部署 宠物 2026-12-25"
    },
    {
      "title": "五个规划里程碑",
      "url": "changelog.html#milestones",
      "section": "版本日志",
      "text": "规划奠基、安全加固、架构评审与就绪、模型网关、范围冻结与任务拆解——五个规划期里程碑，不单独发版。",
      "keywords": "里程碑 规划 历史 变更 范围冻结 模型网关 架构 安全"
    },
    {
      "title": "安装前置条件",
      "url": "install.html#prerequisites",
      "section": "安装文档",
      "text": "Docker Compose、PostgreSQL 18、RabbitMQ、Redis、MinIO、nginx、Python 3.12 + uv、Node.js + pnpm；本地建议 4 核 8GB 以上，媒体处理需 FFmpeg。",
      "keywords": "安装 前置 依赖 docker postgres python node pnpm uv ffmpeg 环境"
    },
    {
      "title": "快速开始步骤",
      "url": "install.html#quickstart",
      "section": "安装文档",
      "text": "git clone 仓库 → 复制 deploy/compose/.env.example 为 .env → docker compose up -d → cd backend && uv sync → uv run alembic upgrade head → 运行种子脚本 → 启动 API、workers 与前端开发服务器。",
      "keywords": "快速开始 quickstart git clone compose alembic seed 启动 api worker 前端"
    },
    {
      "title": "GitHub 仓库",
      "url": "install.html#quickstart",
      "section": "安装文档",
      "text": "源码仓库：https://github.com/erikwang2013/ai-short-drama（git clone https://github.com/erikwang2013/ai-short-drama.git）。安装第一步即获取仓库；导航栏、页脚与 404 页同样提供入口。",
      "keywords": "github 仓库 源码 clone git 克隆 erikwang2013 ai-short-drama"
    },
    {
      "title": "环境变量说明",
      "url": "install.html#env",
      "section": "安装文档",
      "text": "APP_ENV、DATABASE_URL、REDIS_URL、RABBITMQ_URL、S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET、MEDIA_SIGN_SECRET、JWT_SECRET、JWT_ISSUER、JWT_AUDIENCE、TRUSTED_PROXIES。",
      "keywords": "环境变量 env APP_ENV DATABASE_URL REDIS_URL RABBITMQ_URL S3 MEDIA_SIGN_SECRET JWT_SECRET TRUSTED_PROXIES"
    },
    {
      "title": "项目目录结构",
      "url": "install.html#structure",
      "section": "安装文档",
      "text": "backend/（app、alembic、scripts、tests）、frontend/、deploy/compose/、docs/ 与 site/；规划中的 compose 只由 nginx 暴露端口，网络分 edge / app / data。",
      "keywords": "目录结构 repo backend frontend deploy compose docs api worker 端口"
    },
    {
      "title": "常见问题排查",
      "url": "install.html#troubleshooting",
      "section": "安装文档",
      "text": "端口被占用、数据库迁移失败、worker 队列不匹配、媒体 403 签名过期、MinIO 桶不存在、种子脚本重复执行等常见问题的排查方式。",
      "keywords": "排查 troubleshooting 常见问题 端口 迁移 worker 队列 媒体 403 minio"
    },
    {
      "title": "生产流程总览",
      "url": "usage.html#workflow",
      "section": "使用说明",
      "text": "建项目 / 导剧本 → 结构化确认 → 分镜表 → 资产绑定 → 关键帧 / 视频 / 配音 → 连续性校验与审片 → 合成导出，每一步状态可追踪、可重跑。",
      "keywords": "使用 流程 workflow 建项目 剧本 分镜 资产 关键帧 视频 配音 审片 导出"
    },
    {
      "title": "三种模式的使用差异",
      "url": "usage.html#modes",
      "section": "使用说明",
      "text": "快速创作只确认成片、可自动通过；工作室生产配专业台，关键帧 + 成片确认可配置；企业项目 5 个检查点（剧本 / 分镜 / 关键帧 / 视频 / 成片）+ 多级审批。",
      "keywords": "模式 使用 差异 审片 检查点 快速创作 工作室 企业 多级审批"
    },
    {
      "title": "角色与权限",
      "url": "usage.html#roles",
      "section": "使用说明",
      "text": "六种租户角色：owner / admin / producer / editor / reviewer / viewer。对象级授权 + 租户 RLS，跨租户与软删资源一律 404，审计只追加。",
      "keywords": "角色 权限 owner admin producer editor reviewer viewer rbac 对象级授权"
    },
    {
      "title": "计费与预算",
      "url": "usage.html#billing",
      "section": "使用说明",
      "text": "credits 入队预扣 credit_hold，唯一索引幂等结算，失败释放、差额可致余额为负并阻断后续提交；租户 / 项目 / 任务三级预算；并发配额以 DB 计数为准。",
      "keywords": "计费 credits 预算 预扣 hold 结算 并发 配额 余额 幂等"
    },
    {
      "title": "API 版本化说明",
      "url": "usage.html#api",
      "section": "使用说明",
      "text": "所有业务接口位于 /api/v1；v1 内只做兼容增量，破坏性变更开 /api/v2；所有响应带 X-API-Version: v1；/healthz、/readyz、/metrics 例外；Bearer 15 分钟；Idempotency-Key；cursor 分页。",
      "keywords": "API 版本 v1 v2 X-API-Version healthz readyz metrics openapi idempotency 幂等 cursor 分页 SSE"
    },
    {
      "title": "常见问题 FAQ",
      "url": "usage.html#faq",
      "section": "使用说明",
      "text": "现在能下载代码吗？支持哪些模型供应商？为什么客户端不能指定模型？如何保证角色一致性？审核能否关闭？换模式要不要迁移数据？",
      "keywords": "FAQ 常见问题 下载 模型 供应商 一致性 审核 模式 迁移"
    },
    {
      "title": "参考 README",
      "url": "usage.html#readme",
      "section": "使用说明",
      "text": "项目根 README 的站点内副本（README.project.md），列出文档索引、文档定位与待确认假设，是内容的第一手来源。",
      "keywords": "README 文档 索引 参考 假设 project readme"
    }
  ],
  "en": [
    {
      "title": "AI Short Drama Production System",
      "url": "en/index.html#top",
      "section": "Home",
      "text": "A production state management system for short dramas: structured shot data drives generation, an asset library keeps consistency, state machines and task queues make runs retryable, reviews and versions make output deliverable, and multi-tenancy with billing serves three customer types.",
      "keywords": "home overview hero short drama production state management AI"
    },
    {
      "title": "Six-stage production pipeline",
      "url": "en/index.html#pipeline",
      "section": "Home",
      "text": "Script → Storyboard → Assets → Generate → Review → Render. The shot is the aggregate root; every step persists state, is idempotent and rerunnable, and human review is a first-class feature.",
      "keywords": "pipeline script storyboard assets generate review render six stages loop"
    },
    {
      "title": "Three workbench modes",
      "url": "en/index.html#modes",
      "section": "Home",
      "text": "One production kernel, three workbench skins: Quick Creation (P1), Studio Production (P0 / MVP) and Enterprise Projects (P2). Skin, checkpoints, quotas and billing come from plan + tenant.settings.",
      "keywords": "modes quick creation studio enterprise skins personal team workbench"
    },
    {
      "title": "Model gateway & governance",
      "url": "en/index.html#governance",
      "section": "Home",
      "text": "A DB-driven model gateway: provider → provider_model → model_route → model_price, resolved server-side by resolve_candidates. Security and compliance are on by default; credit holds, three-level budgets and DB-backed concurrency keep costs under control.",
      "keywords": "model gateway governance security compliance cost budget routing fallback hold quota"
    },
    {
      "title": "Get started",
      "url": "en/index.html#start",
      "section": "Home",
      "text": "Follow the install guide to prepare local dependencies and start the stack, or read the usage guide to walk from project creation and storyboard to review and export.",
      "keywords": "start get started install usage download quick start"
    },
    {
      "title": "Positioning & target users",
      "url": "en/about.html#positioning",
      "section": "About",
      "text": "Built for MCNs and small studios, enterprise production teams and individual creators: one production kernel serving Quick Creation, Studio Production and Enterprise Projects. The current v1.0.0 release ships the planning baseline, static site, Docker deployment support and the backend scaffold.",
      "keywords": "positioning target users customers MCN studio enterprise creators about"
    },
    {
      "title": "Design principles & key trade-offs",
      "url": "en/about.html#principles",
      "section": "About",
      "text": "Structured shot data drives generation; state machines plus task queues keep workers stateless and rerunnable; modular monolith first, split only at thresholds; idempotency and hold-before-call; security and compliance on by default and never disableable.",
      "keywords": "principles trade-offs design state machine task queue modular monolith idempotency"
    },
    {
      "title": "Core production objects & data model",
      "url": "en/about.html#objects",
      "section": "About",
      "text": "Tenant → Project → Episode → Scene → Shot → Asset / asset_version → generation_task / generation_attempt → shot_version → review → render_job. The shot is the aggregate root; 36 core tables in total.",
      "keywords": "objects data model shot asset render_job aggregate root 36 tables tenant project episode scene"
    },
    {
      "title": "Compare the three modes",
      "url": "en/about.html#modes",
      "section": "About",
      "text": "Quick Creation, Studio Production and Enterprise Projects compared across skin, exposed objects, checkpoints, concurrency and billing, model routing, and moderation. A new mode is a new plan / preset configuration, not a new system.",
      "keywords": "modes comparison table permissions checkpoints concurrency billing routing moderation enterprise studio quick creation"
    },
    {
      "title": "System architecture",
      "url": "en/about.html#architecture",
      "section": "About",
      "text": "Modular monolith FastAPI /api/v1, Celery Workers + RabbitMQ two-phase tasks, model gateway ProviderAdapter, nginx as the only entry, media gateway /media/{key}, PostgreSQL 18 + Redis + MinIO.",
      "keywords": "architecture modular monolith celery rabbitmq nginx fastapi media gateway postgresql redis minio two-phase"
    },
    {
      "title": "Four layers of consistency",
      "url": "en/about.html#consistency",
      "section": "About",
      "text": "Asset ID binding → reference image injection → axis / blocking constraints (continuity_anchor) → post-generation rule checks with human review as backstop. input_snapshot, render_job.shot_versions and shot.rev + locked stop version drift.",
      "keywords": "consistency character scene continuity continuity_anchor snapshot drift reference image asset binding"
    },
    {
      "title": "Model gateway & routing",
      "url": "en/about.html#gateway",
      "section": "About",
      "text": "provider, provider_model, model_route, model_price and provider_credential. Server-side resolve_candidates picks models; clients never specify provider / model. Only transient errors fall back (≤ 2); content, moderation_blocked and invalid never fall back.",
      "keywords": "model gateway provider model_route model_price fallback routing circuit breaker BYOK snapshot credential"
    },
    {
      "title": "Security & compliance baseline",
      "url": "en/about.html#security",
      "section": "About",
      "text": "nginx as the only entry, Argon2id, JWT rotation and reuse detection, instant auth_version revocation, RLS + object-level authorization, cross-tenant always 404, upload magic bytes and ClamAV, SSRF guards, two-way moderation, explicit + hidden AI labels, consent trail.",
      "keywords": "security compliance rls moderation watermark consent jwt argon2id cross-tenant upload ssrf"
    },
    {
      "title": "Tech stack",
      "url": "en/about.html#stack",
      "section": "About",
      "text": "Backend: Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL 18 + PgBouncer + Redis + RabbitMQ + MinIO + Celery. Frontend: Vue 3 + TypeScript + Naive UI + TanStack Query + Pinia. Deploy: Docker Compose + nginx.",
      "keywords": "tech stack python vue fastapi postgresql redis rabbitmq minio celery typescript nginx"
    },
    {
      "title": "License Apache-2.0",
      "url": "en/about.html#stack",
      "section": "About",
      "text": "Open source under the Apache License 2.0, Copyright 2026 erikwang2013; the full text is in the repository LICENSE file (https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE), and the usage FAQ covers it too.",
      "keywords": "license apache apache-2.0 open source copyright erikwang2013 commercial use"
    },
    {
      "title": "Launch Film",
      "url": "en/index.html#film",
      "section": "Home",
      "text": "A 21.5 s launch film: EP01 · SC03 · SH07 travels Script → Storyboard → Assets → Generate → Review → Render; 1920×1080 · 30 fps · original synthesized score, code-rendered with Cinetic Studio; source and storyboard in docs/media/cinetic.",
      "keywords": "launch film video mp4 cinetic trailer short film score sh07"
    },
    {
      "title": "Phase 1 MVP: the 10-week plan",
      "url": "en/roadmap.html#phase1",
      "section": "Roadmap",
      "text": "W1–W10: a 9-week plan plus a W10 buffer. Milestones: M1 W2 storyboard, M2 W4 keyframe loop, M3 W6 review + render, M4 W9 30-shot episode sign-off.",
      "keywords": "roadmap MVP 10 weeks W1 W10 plan phase1 milestones M1 M2 M3 M4"
    },
    {
      "title": "Three technical PoCs",
      "url": "en/roadmap.html#poc",
      "section": "Roadmap",
      "text": "The first two days of W1 prove three things: PG18 + PgBouncer + asyncpg, the nginx secure_link media gateway, and Celery + RabbitMQ two-phase video jobs. If any fails, the design changes immediately.",
      "keywords": "PoC proof of concept PgBouncer secure_link celery rabbitmq two-phase risk"
    },
    {
      "title": "Phase 2: creation & ops expansion",
      "url": "en/roadmap.html#phase2",
      "section": "Roadmap",
      "text": "W11–W20: N-candidate shot pools, external review links, lip-sync, music / SFX library, frame-level comments, cross-scene and cross-episode continuity, CSV / Excel, webhooks, payments and invoices, BYOK custom route UI, consumer quick-creation wizard.",
      "keywords": "phase2 candidates lip-sync webhook payments subscriptions ops comments templates"
    },
    {
      "title": "Phase 3: enterprise capabilities",
      "url": "en/roadmap.html#phase3",
      "section": "Roadmap",
      "text": "W21+: SSO (OIDC / SAML) + SCIM, multi-level approvals + SLA, audit export and retention, open API + IP allowlist, private deployment compose → helm, KMS / offline license, DPA / pentest report, SLA monitoring and settlement.",
      "keywords": "phase3 enterprise sso saml scim approvals private deployment helm sla audit open api"
    },
    {
      "title": "Priorities P0 / P1 / P2",
      "url": "en/roadmap.html#priorities",
      "section": "Roadmap",
      "text": "P0 is the frozen MVP baseline and only accepts defects, security, compliance and pilot blockers; P1 moves to Phase 2; P2 moves to Phase 3 or the backlog.",
      "keywords": "priorities P0 P1 P2 scope schedule backlog"
    },
    {
      "title": "Scope freeze rules",
      "url": "en/roadmap.html#freeze",
      "section": "Roadmap",
      "text": "The fifth review on 2026-12-25 froze P0: only production bugs, P0 security issues, hard compliance requirements and seed-pilot blockers are accepted. New asks must name the scheduled item they replace and get owner sign-off. Re-check at end of W6; pilot from W7.",
      "keywords": "scope freeze change control fifth review 2026-12-25 W6 W7 pilot"
    },
    {
      "title": "v1.0.0 release",
      "url": "en/changelog.html#v100",
      "section": "Changelog",
      "text": "2026-12-25 v1.0.0: planning baseline (4 PM review rounds, 2 architecture review rounds, the model gateway, scope freeze and a 67-task breakdown) + bilingual static site + Docker deployment support + the Drama Sprite mascot and README.",
      "keywords": "release changelog v1.0.0 baseline static site Docker deployment mascot 2026-12-25"
    },
    {
      "title": "Five planning milestones",
      "url": "en/changelog.html#milestones",
      "section": "Changelog",
      "text": "Planning foundation, security hardening, architecture review & readiness, model gateway, scope freeze & task breakdown — five planning milestones, never released separately.",
      "keywords": "milestones planning history changes scope freeze model gateway architecture security"
    },
    {
      "title": "Install prerequisites",
      "url": "en/install.html#prerequisites",
      "section": "Install",
      "text": "Docker Compose, PostgreSQL 18, RabbitMQ, Redis, MinIO, nginx, Python 3.12 + uv, Node.js + pnpm. Locally, 4 cores and 8 GB RAM or more is recommended; media processing needs FFmpeg.",
      "keywords": "install prerequisites dependencies docker postgres python node pnpm uv ffmpeg environment"
    },
    {
      "title": "Quick start steps",
      "url": "en/install.html#quickstart",
      "section": "Install",
      "text": "git clone the repo → copy deploy/compose/.env.example to .env → docker compose up -d → cd backend && uv sync → uv run alembic upgrade head → run seed scripts → start API, workers and the frontend dev server.",
      "keywords": "quick start quickstart git clone compose alembic seed launch api worker frontend"
    },
    {
      "title": "GitHub repository",
      "url": "en/install.html#quickstart",
      "section": "Install",
      "text": "Source repository: https://github.com/erikwang2013/ai-short-drama (git clone https://github.com/erikwang2013/ai-short-drama.git). Step one of the install is cloning it; the nav, footer and 404 page link there too.",
      "keywords": "github repository source clone git erikwang2013 ai-short-drama"
    },
    {
      "title": "Environment variables",
      "url": "en/install.html#env",
      "section": "Install",
      "text": "APP_ENV, DATABASE_URL, REDIS_URL, RABBITMQ_URL, S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET, MEDIA_SIGN_SECRET, JWT_SECRET, JWT_ISSUER, JWT_AUDIENCE, TRUSTED_PROXIES.",
      "keywords": "environment variables env APP_ENV DATABASE_URL REDIS_URL RABBITMQ_URL S3 MEDIA_SIGN_SECRET JWT_SECRET TRUSTED_PROXIES"
    },
    {
      "title": "Repository layout",
      "url": "en/install.html#structure",
      "section": "Install",
      "text": "backend/ (app, alembic, scripts, tests), frontend/, deploy/compose/, docs/ and site/. The planned compose stack publishes ports through nginx only and separates edge / app / data networks.",
      "keywords": "directory structure repo backend frontend deploy compose docs api worker ports"
    },
    {
      "title": "Troubleshooting",
      "url": "en/install.html#troubleshooting",
      "section": "Install",
      "text": "Fixes for port conflicts, failed migrations, worker queue mismatches, expired media signatures (403), missing MinIO buckets and re-running idempotent seed scripts.",
      "keywords": "troubleshooting common issues ports migrations worker queue media 403 minio"
    },
    {
      "title": "Production workflow",
      "url": "en/usage.html#workflow",
      "section": "Usage",
      "text": "Create project / import script → structure confirmation → storyboard → asset binding → keyframes / video / voice → continuity checks and review → render and export. Every step is tracked and rerunnable.",
      "keywords": "usage workflow create project script storyboard assets keyframe video voice review render export"
    },
    {
      "title": "How modes differ in practice",
      "url": "en/usage.html#modes",
      "section": "Usage",
      "text": "Quick Creation reviews the final cut only and may auto-pass; Studio Production adds the pro desk with configurable keyframe + final review; Enterprise Projects runs 5 checkpoints (script / storyboard / keyframe / video / final) with multi-level approvals.",
      "keywords": "modes usage differences review checkpoints quick creation studio enterprise approvals"
    },
    {
      "title": "Roles & permissions",
      "url": "en/usage.html#roles",
      "section": "Usage",
      "text": "Six tenant roles: owner, admin, producer, editor, reviewer and viewer. Object-level authorization plus tenant RLS; cross-tenant and soft-deleted resources always 404; append-only audit.",
      "keywords": "roles permissions owner admin producer editor reviewer viewer rbac object-level authz"
    },
    {
      "title": "Billing & budgets",
      "url": "en/usage.html#billing",
      "section": "Usage",
      "text": "Credits are held (credit_hold) at enqueue and settled idempotently via a unique index; failures release the hold, and hold overage can make the balance negative and block new submissions. Three budget levels: tenant / project / task. Concurrency quotas are counted in the DB.",
      "keywords": "billing credits budget hold settlement concurrency quota balance idempotency"
    },
    {
      "title": "API versioning",
      "url": "en/usage.html#api",
      "section": "Usage",
      "text": "All business APIs live under /api/v1; within v1 only backward-compatible additions are allowed and breaking changes open /api/v2. Every response carries X-API-Version: v1; /healthz, /readyz and /metrics are exceptions. Bearer 15 min, Idempotency-Key, cursor pagination.",
      "keywords": "API versioning v1 v2 X-API-Version healthz readyz metrics openapi idempotency cursor pagination SSE"
    },
    {
      "title": "FAQ",
      "url": "en/usage.html#faq",
      "section": "Usage",
      "text": "Can I download the code yet? Which model providers are supported? Why can't clients pick a model? How is character consistency enforced? Can moderation be disabled? Do modes require data migration?",
      "keywords": "FAQ questions download models providers consistency moderation modes migration"
    },
    {
      "title": "Project README",
      "url": "en/usage.html#readme",
      "section": "Usage",
      "text": "An in-site copy of the project root README (README.project.md): document index, document positioning and open assumptions — the first-hand source for this site's content.",
      "keywords": "README docs index reference assumptions project readme"
    }
  ]
};
