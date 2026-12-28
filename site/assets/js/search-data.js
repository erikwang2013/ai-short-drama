window.SITE_SEARCH = {
  "zh": [
    {
      "title": "AI 短剧生产系统",
      "url": "index.html#top",
      "section": "首页",
      "text": "一套生产内核 + 三种工作台皮肤：结构化镜头数据驱动生成，资产库保障一致性，状态机与任务队列保障可重跑，审片与版本保障可交付，多租户与计费支撑三类客户。当前版本 v1.3.7（2026-12-28）。",
      "keywords": "AI 短剧 短剧生产 生产系统 首页 v1.3.7 一键安装 结构化镜头 资产库 模型网关 计费 多租户 RLS"
    },
    {
      "title": "六段生产流水线",
      "url": "index.html#pipeline",
      "section": "首页",
      "text": "剧本 → 分镜 → 资产 → 生成 → 审片 → 导出：结构化镜头为核心聚合根，输入快照、版本与状态机保障可重跑和可交付。AI 视频生成（图生视频两段式、生成端点 / 重跑 / 批量、回调 Webhook、真实视频适配器）列入 v1.4–v1.6 主线，当前仅 mock / 默认视频适配器。",
      "keywords": "流水线 pipeline 剧本 分镜 资产 生成 审片 导出 状态机 输入快照 AI 视频生成 图生视频 两段式 video.submit video.finalize G5a G5b G5c G7 G12 L3"
    },
    {
      "title": "三种工作台模式",
      "url": "index.html#modes",
      "section": "首页",
      "text": "快速创作、工作室生产、企业项目共用一套 API 与数据模型，通过 plan + tenant.settings 配置检查点、配额与计费。",
      "keywords": "三种模式 快速创作 工作室生产 企业项目 plan tenant.settings 配额 计费"
    },
    {
      "title": "开始使用",
      "url": "index.html#start",
      "section": "首页",
      "text": "v1.3.7（2026-12-28）为安全、计费、可靠性与运维加固：关闭 nginx /upload/ 免签读取旁路（上传代理 :8090 仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按实际用量与成本结算并接入预扣 / 结算 / 释放，直接扣费补齐租户冻结、每日上限、三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502；脚本 / 分镜入队失败补偿与 503，并发脚本导入标记旧任务 stale 且不覆盖新剧本，废弃上传定时清理并删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖；Compose 重启 / 日志 / 资源限制，CI 在 push / PR 运行并纳入站点与 Compose / shell 校验，移动导航无 JS 与焦点顺序修复，站点披露不含前端工作台。无数据库迁移，OpenAPI 91 paths / 120 operations（info.version 1.3.7），14 个 Compose 服务不变。 此前 v1.3.6 大数据分析规划、v1.3.5 账号恢复 / SMTP / 可复现构建、v1.3.4 安全与就绪加固、v1.3.3 一键安装运行链路修复、v1.3.2 一键安装脚本、v1.3.1 业务开关、v1.3.0 视频导出与字幕均可用。",
      "keywords": "开始使用 一键安装 install.sh Docker Compose 安装 启动 v1.3.7 安全 计费 运维 媒体网关 上传代理 v1.3.6 大数据分析 Flink Doris Paimon v1.3.5 账号恢复 SMTP uv.lock frozen CSP 无障碍 v1.3.4 安全加固 就绪检查 axe-core ClamAV PgBouncer nginx CI"
    },
    {
      "title": "发布影片 Launch Film",
      "url": "index.html#film",
      "section": "首页",
      "text": "21.5 秒发布影片：EP01 · SC03 · SH07 从剧本到成片，代码逐帧渲染、原创合成配乐；附可编辑源码与分镜表。",
      "keywords": "发布影片 Launch Film Cinetic 影片 分镜 配乐 成片"
    },
    {
      "title": "项目定位与目标用户",
      "url": "about.html#positioning",
      "section": "项目介绍",
      "text": "短剧生产状态管理系统：面向个人创作者、MCN / 小工作室与企业项目团队，把剧本、镜头、资产、生成、审片、导出串成可追踪、可重跑、可交付的闭环。",
      "keywords": "项目介绍 定位 目标用户 个人创作者 MCN 工作室 企业 生产状态管理"
    },
    {
      "title": "设计原则与关键取舍",
      "url": "about.html#principles",
      "section": "项目介绍",
      "text": "六条设计原则：结构化镜头、状态机与任务队列、模块化单体、先预扣后调用与幂等、安全合规默认开启、一致性四层防线。",
      "keywords": "设计原则 取舍 结构化镜头 状态机 模块化单体 幂等 安全 一致性"
    },
    {
      "title": "核心生产对象与数据模型",
      "url": "about.html#objects",
      "section": "项目介绍",
      "text": "以 Shot 为聚合根：Tenant / Project / Episode / Scene / Shot / Asset / generation_task / shot_version / review / render_job；38 张核心逻辑表（erik_ 前缀，另有 2 个审计分区），所有租户表启用 RLS。两段式视频（video.submit → providers.poll_jobs → video.finalize）与 AI 视频生成规划（G5a–G5c / G7 / G12 / L3，当前仅 mock / 默认视频适配器）。",
      "keywords": "生产对象 数据模型 Shot Tenant Project Episode Scene Asset 聚合根 erik_ RLS 38 张表 两段式视频 AI 视频生成 图生视频"
    },
    {
      "title": "三种模式对比",
      "url": "about.html#modes",
      "section": "项目介绍",
      "text": "快速创作、工作室生产、企业项目在目标客户、前端皮肤、暴露对象、流程检查点、并发计费与模型路由六个维度的差异。",
      "keywords": "三种模式 对比 快速创作 工作室生产 企业项目 检查点 计费 模型路由"
    },
    {
      "title": "系统架构",
      "url": "about.html#architecture",
      "section": "项目介绍",
      "text": "模块化单体 FastAPI /api/v1 + 独立 Celery worker + nginx 唯一入口、媒体网关与 S3 上传代理；PostgreSQL 18 + PgBouncer + Redis + RabbitMQ + MinIO / erikwang2013/oss。",
      "keywords": "系统架构 FastAPI Celery nginx 媒体网关 PostgreSQL PgBouncer Redis RabbitMQ MinIO oss"
    },
    {
      "title": "一致性四层防线",
      "url": "about.html#consistency",
      "section": "项目介绍",
      "text": "资产 ID 绑定、参考图注入、轴线 / 站位约束、生成后规则校验与人工审片；input_snapshot、shot_versions 与 shot.rev + locked 防止版本漂移。",
      "keywords": "一致性 资产绑定 参考图 轴线 站位 规则校验 人工审片 input_snapshot shot_versions locked"
    },
    {
      "title": "多模型网关与路由",
      "url": "about.html#gateway",
      "section": "项目介绍",
      "text": "DB 驱动的 provider → provider_model → model_route → model_price 路由与计价，服务端 resolve_candidates()、加密凭据 / BYOK、transient fallback（≤2）与熔断。",
      "keywords": "模型网关 路由 provider provider_model model_route model_price BYOK fallback 熔断 resolve_candidates"
    },
    {
      "title": "安全与合规基线",
      "url": "about.html#security",
      "section": "项目介绍",
      "text": "租户 RLS 与跨租户 404、Argon2id + JWT 轮换与复用检测、上传扫描、内容审核、SSRF / DNS rebinding 防护、AES-256-GCM 密钥加密、审计与 AI 标识。",
      "keywords": "安全 合规 RLS JWT Argon2id 上传扫描 审核 SSRF AES-256-GCM 审计 AI 标识"
    },
    {
      "title": "技术栈与开源协议 Apache-2.0",
      "url": "about.html#stack",
      "section": "项目介绍",
      "text": "Python 3.12+、FastAPI、SQLAlchemy 2、psycopg3、Celery、RabbitMQ、PostgreSQL 18、Redis、MinIO / oss、nginx、Docker Compose；Apache License 2.0，商业授权联系 erik@erik.xyz。",
      "keywords": "技术栈 开源协议 Apache-2.0 Python FastAPI PostgreSQL Redis Docker Compose erik@erik.xyz"
    },
    {
      "title": "v1.3.7 版本发布",
      "url": "changelog.html#v137",
      "section": "版本日志",
      "text": "v1.3.7（2026-12-28）：安全、计费、可靠性与运维加固——安全、计费、可靠性与运维加固：关闭 nginx /upload/ 免签读取旁路（上传代理 :8090 仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按实际用量与成本结算并接入预扣 / 结算 / 释放，直接扣费补齐租户冻结、每日上限、三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502；脚本 / 分镜入队失败补偿与 503，并发脚本导入标记旧任务 stale 且不覆盖新剧本，废弃上传定时清理并删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖；Compose 重启 / 日志 / 资源限制，CI 在 push / PR 运行并纳入站点与 Compose / shell 校验，移动导航无 JS 与焦点顺序修复，站点披露不含前端工作台。无数据库迁移，OpenAPI 91 paths / 120 operations（info.version 1.3.7），14 个 Compose 服务不变。",
      "keywords": "版本 v1.3.7 2026-12-28 安全 计费 运维 媒体网关 上传代理 SMTP 限流 租约 上传清理 media gateway billing hardening"
    },
    {
      "title": "v1.3.6 版本发布",
      "url": "changelog.html#v136",
      "section": "版本日志",
      "text": "v1.3.6（2026-12-28）：大数据分析链路规划（文档发布）——Flink 直写 Doris（doris_direct）与 Flink + Paimon + Doris（lakehouse）两种模式，三层默认关闭（ANALYTICS_MODE=off、analytics_warehouse 开关、独立 Compose analytics profile），只读 erik_ro、租户隔离与无 PII；13 项 / ≈14.5 人日，P2 backlog；无后端运行时 / 迁移 / API 契约变更，OpenAPI info.version 1.3.6。",
      "keywords": "版本 v1.3.6 2026-12-28 大数据分析 Flink Doris Paimon 湖仓 默认关闭 ANALYTICS_MODE analytics_warehouse erik_ro T9 P2 backlog"
    },
    {
      "title": "v1.3.5 版本发布",
      "url": "changelog.html#v135",
      "section": "版本日志",
      "text": "v1.3.5（2026-12-27）：账号恢复、SMTP 邮件投递与可复现构建加固——新增 POST /api/v1/auth/verify-email/bootstrap 管理员恢复（X-Admin-Bootstrap-Token，写入 auth.admin_bootstrap_verified 审计）、可选 SMTP_* 适配器（未配置时 ConsoleMailer 仅记录主题）、/readyz 失败日志与数据库 3 秒连接超时、backend/uv.lock 入库与 uv sync --frozen、静态站点 CSP 与 53 项 check_ui.py 无障碍检查；无新增迁移、worker 或破坏性 API 变更。",
      "keywords": "版本 v1.3.5 2026-12-27 账号恢复 verify-email/bootstrap X-Admin-Bootstrap-Token SMTP SMTPMailer uv.lock uv sync --frozen /readyz check_ui.py CSP 无障碍"
    },
    {
      "title": "v1.3.4 版本发布",
      "url": "changelog.html#v134",
      "section": "版本日志",
      "text": "v1.3.4（2026-12-27）：安全、就绪检查与文档 / 站点无障碍加固——管理员注册令牌 X-Admin-Bootstrap-Token 与邮箱验证、TRUSTED_PROXIES 默认与 nginx X-Forwarded-For 覆写、/readyz 数据库就绪检查、文档修正与 axe-core WCAG A/AA 审计；无新增迁移、worker 或破坏性 API 变更。",
      "keywords": "版本 v1.3.4 2026-12-27 安全加固 管理员令牌 X-Admin-Bootstrap-Token TRUSTED_PROXIES X-Forwarded-For /readyz 就绪检查 axe-core WCAG 无障碍 文档修正"
    },
    {
      "title": "v1.3.3 版本发布",
      "url": "changelog.html#v133",
      "section": "版本日志",
      "text": "v1.3.3（2026-12-27）：修复一键安装运行链路（ClamAV 加入 app 网络更新病毒库并修正健康检查路径、PgBouncer LISTEN_PORT=6432、nginx /api/ 反代至 api:8000），CI 改为仅手动触发；真实一键安装验证通过（14 服务健康、迁移 0006、存储桶与模型种子、注册/登录/管理端接口）。",
      "keywords": "版本 v1.3.3 2026-12-27 安装链路修复 ClamAV PgBouncer 6432 nginx API 反代 CI 手动触发 真实安装验证"
    },
    {
      "title": "v1.3.2 版本发布",
      "url": "changelog.html#v132",
      "section": "版本日志",
      "text": "v1.3.2（2026-12-27）：新增一键安装脚本与一键安装教程，同步文档、OpenAPI 与静态站点；静态站点聚焦已发布能力与版本记录。无新增迁移、worker 或必填环境变量。",
      "keywords": "版本 v1.3.2 2026-12-27 一键安装 安装脚本 文档 静态站点 发布"
    },
    {
      "title": "v1.3.1 版本发布",
      "url": "changelog.html#v131",
      "section": "版本日志",
      "text": "v1.3.1（2026-12-26）：8 个运行时业务开关、管理端 / 租户控制接口与迁移 0006_feature_switches；关闭后返回 503 FEATURE_DISABLED，worker 记 feature_disabled；OpenAPI 90 条路径。",
      "keywords": "版本 v1.3.1 业务开关 FEATURE_DISABLED 0006_feature_switches 运行时开关"
    },
    {
      "title": "v1.3.0 版本发布",
      "url": "changelog.html#v130",
      "section": "版本日志",
      "text": "v1.3.0（2026-12-26）：视频导出（20 个平台预设、1080p–8k、7 种画幅、帧率与帧区间调整、文字叠加烧录、AI 标识）与语音字幕 / 文字叠加，迁移 0005_video_export_captions。",
      "keywords": "版本 v1.3.0 视频导出 平台预设 语音字幕 文字叠加 ASR 0005_video_export_captions"
    },
    {
      "title": "v1.2.1 版本发布",
      "url": "changelog.html#v121",
      "section": "版本日志",
      "text": "v1.2.1（2026-12-26）：缺陷修复、数据库表统一 erik_ 前缀、计费核心（credit hold / 三级预算 / 告警 / 估费）与文档同步。",
      "keywords": "版本 v1.2.1 缺陷修复 erik_ 前缀 计费 预扣 结算 释放 三级预算"
    },
    {
      "title": "v1.2.0 版本发布",
      "url": "changelog.html#v120",
      "section": "版本日志",
      "text": "v1.2.0（2026-12-26）：全局 API 限流与缓存加固、MinIO / oss 双对象存储、主流大模型适配与管理端配置、SVG 图表与文档。",
      "keywords": "版本 v1.2.0 限流 缓存 MinIO oss 大模型 Provider 管理端 文档"
    },
    {
      "title": "v1.1.0 版本发布",
      "url": "changelog.html#v110",
      "section": "版本日志",
      "text": "v1.1.0（2026-12-26）：后端生产内核第一阶段，包括认证与多租户、模型网关、项目与分镜、上传扫描、OpenAPI 与 CI 护栏。",
      "keywords": "版本 v1.1.0 后端 认证 多租户 模型网关 项目 分镜 上传扫描 OpenAPI CI"
    },
    {
      "title": "v1.0.0 版本发布",
      "url": "changelog.html#v100",
      "section": "版本日志",
      "text": "v1.0.0（2026-12-25）：首个发布，包含中英双语静态官网、Docker 部署支持、项目宠物「小剧灵」与 README。",
      "keywords": "版本 v1.0.0 首个发布 静态官网 Docker 小剧灵 README"
    },
    {
      "title": "安装前置条件",
      "url": "install.html#prerequisites",
      "section": "安装文档",
      "text": "Docker 与 Docker Compose v2、Python 3.12+ 与 uv（本地开发）；Compose 14 服务栈含 PostgreSQL 18、PgBouncer、RabbitMQ、Redis、MinIO、ClamAV、api、worker 系列、beat 与 nginx；默认发布 8080 与 8090。",
      "keywords": "安装 前置 依赖 Docker Compose PostgreSQL PgBouncer RabbitMQ Redis MinIO ClamAV nginx 8080 8090 Python uv"
    },
    {
      "title": "一键安装与快速开始步骤",
      "url": "install.html#quickstart",
      "section": "安装文档",
      "text": "一键安装：git clone … && cd ai-short-drama && ./deploy/scripts/install.sh（自动生成随机密钥 .env、构建启动服务、健康检查、迁移、存储初始化与模型种子；可选 HTTP_PORT / S3_PORT / ADMIN_EMAIL / APP_ENV / PYPI_INDEX_URL）。默认管理员邮箱注册需携带脚本打印的 X-Admin-Bootstrap-Token；另含手动安装步骤与环境变量说明。",
      "keywords": "一键安装 oneclick install.sh deploy.sh install 快速开始 quickstart 环境变量 ADMIN_EMAIL HTTP_PORT S3_PORT APP_ENV PYPI_INDEX_URL X-Admin-Bootstrap-Token PLATFORM_ADMIN_BOOTSTRAP_TOKEN TRUSTED_PROXIES readyz"
    },
    {
      "title": "对象存储：MinIO 或 erikwang2013/oss",
      "url": "install.html#storage",
      "section": "安装文档",
      "text": "S3 兼容协议（path-style SigV4）；S3_ENDPOINT 切换 MinIO 或 oss，浏览器经 nginx :8090 预签名直传（S3_PRESIGN_MODE=post|put），init_storage.py 幂等创建桶并配置匿名 GetObject。",
      "keywords": "对象存储 MinIO erikwang2013 oss S3 预签名 8090 init_storage S3_PRESIGN_MODE GET"
    },
    {
      "title": "大模型 Provider 配置与连通性探测",
      "url": "install.html#providers",
      "section": "安装文档",
      "text": "管理端配置国内外主流大模型：Provider 预设、base_url、适配器、AES-256-GCM 加密密钥、连通性探测，以及模型 / 路由 / 价格管理。",
      "keywords": "大模型 Provider 配置 预设 base_url 适配器 密钥 加密 连通性探测 模型 路由 价格"
    },
    {
      "title": "环境变量说明",
      "url": "install.html#env",
      "section": "安装文档",
      "text": "后端 Settings 与 Compose / nginx 关键环境变量：APP_ENV、DATABASE_URL、REDIS_URL、RABBITMQ_URL、S3_*、MEDIA_SIGN_SECRET、JWT_*、CREDENTIAL_ENC_KEY、PLATFORM_ADMIN_EMAILS、限流与渲染参数。",
      "keywords": "环境变量 Settings APP_ENV DATABASE_URL REDIS_URL RABBITMQ_URL S3 MEDIA_SIGN_SECRET JWT CREDENTIAL_ENC_KEY PLATFORM_ADMIN_EMAILS 限流 渲染"
    },
    {
      "title": "项目目录结构",
      "url": "install.html#structure",
      "section": "安装文档",
      "text": "仓库布局：backend（app / core / modules/v1 / providers / workers / tests / scripts）、deploy（compose / nginx / scripts / site）、docs 与 site 静态站点。",
      "keywords": "目录结构 仓库 layout backend modules providers workers deploy compose scripts docs site"
    },
    {
      "title": "常见问题排查",
      "url": "install.html#troubleshooting",
      "section": "安装文档",
      "text": "端口占用、Alembic head / 数据库连接、Celery worker、导出与字幕任务排队、/media/ 403、预签名上传失败、429 RATE_LIMITED、503 FEATURE_DISABLED 与模型路由 / KMS_UNAVAILABLE 的排查。",
      "keywords": "排障 故障 端口 Alembic Celery 队列 /media/ 403 上传 429 RATE_LIMITED 503 FEATURE_DISABLED KMS_UNAVAILABLE"
    },
    {
      "title": "生产流程总览",
      "url": "usage.html#workflow",
      "section": "使用说明",
      "text": "已交付的后端生产流程：建租户与项目、导入剧本并结构化分镜、上传素材与配置模型网关、视频导出 / 语音字幕 / 文字叠加；接口统一位于 /api/v1。AI 视频生成（图生视频）为 v1.4–v1.6 规划主线（G5a–G5c、G7、G12、L3），当前仅视频导出与字幕已交付。",
      "keywords": "使用 流程 workflow 建项目 剧本 分镜 上传 模型网关 视频导出 字幕 文字叠加 AI 视频生成 图生视频 G5a G5b G5c G7 G12 L3"
    },
    {
      "title": "角色与权限",
      "url": "usage.html#roles",
      "section": "使用说明",
      "text": "六种租户角色（owner / admin / producer / editor / reviewer / viewer）与对象级授权、每表 RLS 兜底；令牌 15 分钟、刷新轮换与复用检测、auth_version 即时失效。",
      "keywords": "角色 权限 RBAC owner admin producer editor reviewer viewer RLS 令牌 auth_version"
    },
    {
      "title": "计费与预算",
      "url": "usage.html#billing",
      "section": "使用说明",
      "text": "credit_hold 预扣 / 结算 / 释放、三级预算与每日上限、80% / 100% 告警、单位估费与计费 / 用量端点；余额为负时阻断新提交。",
      "keywords": "计费 credits 预算 预扣 hold credit_hold 结算 settle 释放 release 三级预算 每日上限 告警 估费 billing ledger pricing estimate costs usage"
    },
    {
      "title": "视频导出与平台预设",
      "url": "usage.html#export",
      "section": "使用说明",
      "text": "20 个国内外平台预设、1080p / 2k / 4k / 5k / 8k、7 种画幅、1–120 fps、源帧区间裁剪、cover / contain、码率、文字叠加烧录、显式 AI 标识与隐式元数据；render.export / worker-render。",
      "keywords": "视频导出 平台预设 1080p 2k 4k 5k 8k 画幅 fps 帧区间 cover contain 码率 AI 标识 render.export worker-render"
    },
    {
      "title": "语音字幕与文字叠加",
      "url": "usage.html#captions",
      "section": "使用说明",
      "text": "purpose=video 上传就绪后异步 ASR 转写（asr_mock / asr_openai），生成 source=\"asr\" 文字叠加；CRUD 与 PATCH 编辑文字、时间、样式与归一化 x/y + anchor。",
      "keywords": "语音字幕 ASR asr_mock asr_openai 文字叠加 text-overlays captions 转写 拖拽 x y anchor worker-audio"
    },
    {
      "title": "后端接口一览",
      "url": "usage.html#endpoints",
      "section": "使用说明",
      "text": "91 条 OpenAPI 路径：认证 / 租户、项目 / 剧本 / 分镜、上传扫描、模型网关、计费 / 用量、视频导出、语音字幕与文字叠加、运行时业务开关；迁移 0006_feature_switches，38 张逻辑表 + 2 个审计分区、29 张 RLS 表。",
      "keywords": "接口 endpoints API OpenAPI 认证 租户 项目 剧本 分镜 上传 模型网关 计费 视频导出 字幕 业务开关 91 条路径"
    },
    {
      "title": "API 版本化说明",
      "url": "usage.html#api",
      "section": "使用说明",
      "text": "统一 /api/v1 前缀；v1 仅向后兼容增量，破坏性变更开 /api/v2；响应头 X-API-Version: v1；统一错误体与安全头、游标分页、幂等键；/healthz、/readyz 无版本前缀（/readyz 检查数据库依赖）。",
      "keywords": "API 版本化 /api/v1 /api/v2 X-API-Version 错误体 安全头 分页 幂等 /healthz /readyz"
    },
    {
      "title": "常见问题 FAQ",
      "url": "usage.html#faq",
      "section": "使用说明",
      "text": "生成失败与扣费、客户端不指定模型、镜头锁定、余额为负、画幅分辨率、AI 内容标识、企业 SSO 与私有化、429 RATE_LIMITED、503 FEATURE_DISABLED、开源协议与运行方式（管理员注册需 X-Admin-Bootstrap-Token）。",
      "keywords": "FAQ 常见问题 扣费 模型 锁定 余额 画幅 分辨率 AI 标识 SSO 私有化 429 503 开源协议 运行"
    },
    {
      "title": "运行时业务开关",
      "url": "usage.html#switches",
      "section": "使用说明",
      "text": "8 个平台级运行时业务开关：registration、tenant_creation、member_invite、file_upload、llm_generation、asr_captions、video_export、billing_hold；管理端 GET/PATCH /api/v1/admin/switches，租户 GET /api/v1/system/switches；关闭返回 503 FEATURE_DISABLED，worker 记 feature_disabled。",
      "keywords": "运行时业务开关 registration tenant_creation member_invite file_upload llm_generation asr_captions video_export billing_hold FEATURE_DISABLED feature_disabled admin switches system switches"
    }
  ],
  "en": [
    {
      "title": "AI Short Drama Production System",
      "url": "en/index.html#top",
      "section": "Home",
      "text": "One production kernel and three workbench skins: structured shots drive generation, assets keep consistency, state machines and task queues keep runs retryable, review and versions make output deliverable, and multi-tenancy with billing serves three customer types. Current version v1.3.7 (2026-12-28).",
      "keywords": "AI short drama production system home v1.3.7 one-click install structured shots assets model gateway billing multi-tenant RLS"
    },
    {
      "title": "Six-stage production pipeline",
      "url": "en/index.html#pipeline",
      "section": "Home",
      "text": "Script → storyboard → assets → generate → review → render: structured shots are the aggregate root, with input snapshots, versions and state machines keeping runs retryable and deliverable. AI video generation (two-phase image-to-video, generation endpoints / rerun / batch, callback webhooks, real video adapter) is on the v1.4–v1.6 mainline; only mock / default video adapters exist today.",
      "keywords": "pipeline workflow script storyboard assets generate review render state machine input snapshot AI video generation image-to-video two-phase video.submit video.finalize G5a G5b G5c G7 G12 L3"
    },
    {
      "title": "Three workbench modes",
      "url": "en/index.html#modes",
      "section": "Home",
      "text": "Quick Creation, Studio Production and Enterprise Projects share one API and data model, configured through plan + tenant.settings for checkpoints, quotas and billing.",
      "keywords": "modes quick creation studio production enterprise projects plan tenant.settings quota billing"
    },
    {
      "title": "Get started",
      "url": "en/index.html#start",
      "section": "Home",
      "text": "v1.3.7 (2026-12-28) is a security, billing, reliability and operations hardening: closes the unsigned nginx /upload/ media bypass (the :8090 upload proxy accepts only POST/PUT and rejects anonymous reads); real LLM/ASR adapters settle from usage / cost with credit holds / settlement / release, direct charges enforce frozen tenants, daily caps, three-level budgets and alerts, exports reject frozen tenants, and insufficient credits roll back and fail the task; dedicated register rate limiting (20 / 15 min / IP), allowlisted admins always require the bootstrap token, SMTP failures return 502; script / storyboard enqueue compensation with 503, concurrent script import marks stale without overwriting the new script, abandoned upload cleanup with object deletion / quota refund, caption duration / audio-size caps, a 2400s render lease with claim-token stale protection; Compose restart / logging / resource limits, CI on push / PR with site / Compose / shell checks, no-JS mobile nav and focus-order fixes, and a clear no-frontend-workbench disclosure. No database migration; OpenAPI 91 paths / 120 operations (info.version 1.3.7), still 14 Compose services. The v1.3.6 analytics warehouse plan, v1.3.5 account recovery / SMTP / reproducible builds, v1.3.4 security and readiness hardening, v1.3.3 install-path fixes, v1.3.2 installer, v1.3.1 runtime switches and v1.3.0 video export / captions remain available.",
      "keywords": "get started one-click install.sh Docker Compose install launch v1.3.7 security billing operations media gateway upload proxy v1.3.6 analytics Flink Doris Paimon v1.3.5 account recovery SMTP uv.lock frozen CSP a11y v1.3.4 hardening readiness"
    },
    {
      "title": "Launch Film",
      "url": "en/index.html#film",
      "section": "Home",
      "text": "A 21.5 s launch film: EP01 · SC03 · SH07 from script to final cut, rendered frame by frame with an original synthesized score; editable source and storyboard included.",
      "keywords": "launch film Cinetic video storyboard score final cut"
    },
    {
      "title": "Positioning & target users",
      "url": "en/about.html#positioning",
      "section": "About",
      "text": "A production state management system for short dramas: for individual creators, MCNs / small studios and enterprise teams, connecting script, shots, assets, generation, review and export into a traceable, retryable, deliverable loop.",
      "keywords": "about positioning target users creators MCN studio enterprise production state management"
    },
    {
      "title": "Design principles & key trade-offs",
      "url": "en/about.html#principles",
      "section": "About",
      "text": "Six design principles: structured shots, state machines and task queues, modular monolith, hold-before-call and idempotency, security and compliance on by default, and four layers of consistency.",
      "keywords": "principles trade-offs structured shots state machine modular monolith idempotency security consistency"
    },
    {
      "title": "Core production objects & data model",
      "url": "en/about.html#objects",
      "section": "About",
      "text": "Shot as the aggregate root: Tenant / Project / Episode / Scene / Shot / Asset / generation_task / shot_version / review / render_job; 38 core logical tables (erik_ prefix, plus 2 audit partitions) with RLS enabled on all tenant tables. Two-phase video (video.submit → providers.poll_jobs → video.finalize) and the AI video generation plan (G5a–G5c / G7 / G12 / L3, mock / default video adapters only today).",
      "keywords": "production objects data model shot tenant project episode scene asset aggregate root erik_ RLS 38 tables two-phase video AI video generation image-to-video"
    },
    {
      "title": "Compare the three modes",
      "url": "en/about.html#modes",
      "section": "About",
      "text": "How Quick Creation, Studio Production and Enterprise Projects differ across target users, workbench skin, exposed objects, checkpoints, concurrency and billing, and model routing.",
      "keywords": "modes comparison quick creation studio production enterprise projects checkpoints billing routing"
    },
    {
      "title": "System architecture",
      "url": "en/about.html#architecture",
      "section": "About",
      "text": "Modular monolith FastAPI /api/v1 + independent Celery workers + nginx as the only entry, media gateway and S3 upload proxy; PostgreSQL 18 + PgBouncer + Redis + RabbitMQ + MinIO / erikwang2013/oss.",
      "keywords": "architecture FastAPI Celery nginx media gateway PostgreSQL PgBouncer Redis RabbitMQ MinIO oss"
    },
    {
      "title": "Four layers of consistency",
      "url": "en/about.html#consistency",
      "section": "About",
      "text": "Asset ID binding, reference image injection, axis / blocking constraints, post-generation rule checks and human review; input_snapshot, shot_versions and shot.rev + locked prevent version drift.",
      "keywords": "consistency asset binding reference images axis blocking rule checks review input_snapshot shot_versions locked"
    },
    {
      "title": "Model gateway & routing",
      "url": "en/about.html#gateway",
      "section": "About",
      "text": "DB-driven provider → provider_model → model_route → model_price routing and pricing, server-side resolve_candidates(), encrypted credentials / BYOK, transient fallback (max 2) and circuit breaking.",
      "keywords": "model gateway routing provider provider_model model_route model_price BYOK fallback circuit breaker resolve_candidates"
    },
    {
      "title": "Security & compliance baseline",
      "url": "en/about.html#security",
      "section": "About",
      "text": "Tenant RLS and cross-tenant 404, Argon2id + JWT rotation and reuse detection, upload scanning, moderation, SSRF / DNS-rebinding protection, AES-256-GCM credential encryption, audit and AI labels.",
      "keywords": "security compliance RLS JWT Argon2id upload scan moderation SSRF AES-256-GCM audit AI label"
    },
    {
      "title": "Tech stack & license Apache-2.0",
      "url": "en/about.html#stack",
      "section": "About",
      "text": "Python 3.12+, FastAPI, SQLAlchemy 2, psycopg3, Celery, RabbitMQ, PostgreSQL 18, Redis, MinIO / oss, nginx and Docker Compose; Apache License 2.0, commercial licensing: erik@erik.xyz.",
      "keywords": "tech stack license Apache-2.0 Python FastAPI PostgreSQL Redis Docker Compose erik@erik.xyz"
    },
    {
      "title": "v1.3.7 release",
      "url": "en/changelog.html#v137",
      "section": "Changelog",
      "text": "v1.3.7 (2026-12-28): security, billing, reliability and operations hardening — security, billing, reliability and operations hardening: closes the unsigned nginx /upload/ media bypass (the :8090 upload proxy accepts only POST/PUT and rejects anonymous reads); real LLM/ASR adapters settle from usage / cost with credit holds / settlement / release, direct charges enforce frozen tenants, daily caps, three-level budgets and alerts, exports reject frozen tenants, and insufficient credits roll back and fail the task; dedicated register rate limiting (20 / 15 min / IP), allowlisted admins always require the bootstrap token, SMTP failures return 502; script / storyboard enqueue compensation with 503, concurrent script import marks stale without overwriting the new script, abandoned upload cleanup with object deletion / quota refund, caption duration / audio-size caps, a 2400s render lease with claim-token stale protection; Compose restart / logging / resource limits, CI on push / PR with site / Compose / shell checks, no-JS mobile nav and focus-order fixes, and a clear no-frontend-workbench disclosure. No database migration; OpenAPI 91 paths / 120 operations (info.version 1.3.7), still 14 Compose services.",
      "keywords": "release v1.3.7 2026-12-28 security billing operations media gateway upload proxy SMTP rate limit lease upload cleanup"
    },
    {
      "title": "v1.3.6 release",
      "url": "en/changelog.html#v136",
      "section": "Changelog",
      "text": "v1.3.6 (2026-12-28): analytics warehouse planning (docs release) — Flink direct to Doris (doris_direct) and Flink + Paimon + Doris (lakehouse) modes, three default-off layers (ANALYTICS_MODE=off, analytics_warehouse switch, separate Compose analytics profile), read-only erik_ro, tenant isolation and no PII; 13 tasks / ~14.5 person-days, P2 backlog; no backend runtime / migration / API contract changes, OpenAPI info.version 1.3.6.",
      "keywords": "release v1.3.6 2026-12-28 analytics Flink Doris Paimon lakehouse default off ANALYTICS_MODE analytics_warehouse erik_ro T9 P2 backlog"
    },
    {
      "title": "v1.3.5 release",
      "url": "en/changelog.html#v135",
      "section": "Changelog",
      "text": "v1.3.5 (2026-12-27): account recovery, SMTP mail delivery and reproducible builds — POST /api/v1/auth/verify-email/bootstrap recovers existing unverified admins with X-Admin-Bootstrap-Token (audited as auth.admin_bootstrap_verified), optional SMTP_* adapter (ConsoleMailer logs subjects only when unset), /readyz failure logging with a 3-second DB timeout, committed backend/uv.lock with uv sync --frozen, static-site CSP and 53 check_ui.py accessibility checks; no new migrations, workers or breaking API changes.",
      "keywords": "release v1.3.5 2026-12-27 account recovery verify-email/bootstrap X-Admin-Bootstrap-Token SMTP SMTPMailer uv.lock uv sync --frozen /readyz check_ui.py CSP accessibility"
    },
    {
      "title": "v1.3.4 release",
      "url": "en/changelog.html#v134",
      "section": "Changelog",
      "text": "v1.3.4 (2026-12-27): security, readiness and docs / static-site hardening — X-Admin-Bootstrap-Token admin bootstrap token and verified email, TRUSTED_PROXIES defaults and nginx X-Forwarded-For overwrite, /readyz database readiness check, docs fixes and an axe-core WCAG A/AA audit; no new migrations, workers or breaking API changes.",
      "keywords": "release v1.3.4 2026-12-27 security hardening admin bootstrap token X-Admin-Bootstrap-Token TRUSTED_PROXIES X-Forwarded-For /readyz readiness axe-core WCAG accessibility docs fixes"
    },
    {
      "title": "v1.3.3 release",
      "url": "en/changelog.html#v133",
      "section": "Changelog",
      "text": "v1.3.3 (2026-12-27): fixes the one-click install runtime path (ClamAV joins the app network for virus-database updates with the corrected healthcheck path, PgBouncer LISTEN_PORT=6432, nginx /api/ proxy to api:8000), makes CI manual-only, and was verified by a real one-click install (14 healthy services, migration 0006, storage bucket and model seed, register/login/admin APIs).",
      "keywords": "release v1.3.3 2026-12-27 install-path fixes ClamAV PgBouncer 6432 nginx API proxy manual-only CI verified install"
    },
    {
      "title": "v1.3.2 release",
      "url": "en/changelog.html#v132",
      "section": "Changelog",
      "text": "v1.3.2 (2026-12-27): adds the one-click installer and installation tutorial, syncs docs, OpenAPI and the static site; the static site focuses on released capabilities and release notes. No new migrations, workers or required env vars.",
      "keywords": "release v1.3.2 2026-12-27 one-click installer docs static site"
    },
    {
      "title": "v1.3.1 release",
      "url": "en/changelog.html#v131",
      "section": "Changelog",
      "text": "v1.3.1 (2026-12-26): 8 runtime business switches, admin / tenant control endpoints and migration 0006_feature_switches; disabled requests return 503 FEATURE_DISABLED and workers record feature_disabled; 90 OpenAPI paths.",
      "keywords": "release v1.3.1 business switches FEATURE_DISABLED 0006_feature_switches runtime switches"
    },
    {
      "title": "v1.3.0 release",
      "url": "en/changelog.html#v130",
      "section": "Changelog",
      "text": "v1.3.0 (2026-12-26): video export (20 platform presets, 1080p–8k, 7 aspect ratios, fps and frame-range adjustment, burned text overlays, AI labels) and speech captions / text overlays; migration 0005_video_export_captions.",
      "keywords": "release v1.3.0 video export platform presets speech captions text overlays ASR 0005_video_export_captions"
    },
    {
      "title": "v1.2.1 release",
      "url": "en/changelog.html#v121",
      "section": "Changelog",
      "text": "v1.2.1 (2026-12-26): defect fixes, erik_ table prefix, billing core (credit holds / three-level budgets / alerts / estimates) and documentation sync.",
      "keywords": "release v1.2.1 fixes erik_ prefix billing hold settle release three-level budgets"
    },
    {
      "title": "v1.2.0 release",
      "url": "en/changelog.html#v120",
      "section": "Changelog",
      "text": "v1.2.0 (2026-12-26): global API rate limiting and cache hardening, MinIO / oss dual object storage, mainstream LLM adapters and admin configuration, SVG diagrams and docs.",
      "keywords": "release v1.2.0 rate limits cache MinIO oss LLM providers admin docs"
    },
    {
      "title": "v1.1.0 release",
      "url": "en/changelog.html#v110",
      "section": "Changelog",
      "text": "v1.1.0 (2026-12-26): first stage of the backend production core, including auth and multi-tenancy, model gateway, projects and storyboards, upload scanning, OpenAPI and CI guardrails.",
      "keywords": "release v1.1.0 backend auth multi-tenant model gateway projects storyboards upload scanning OpenAPI CI"
    },
    {
      "title": "v1.0.0 release",
      "url": "en/changelog.html#v100",
      "section": "Changelog",
      "text": "v1.0.0 (2026-12-25): first release with the bilingual static site, Docker deployment support, the Drama Sprite mascot and README.",
      "keywords": "release v1.0.0 first release static site Docker Drama Sprite README"
    },
    {
      "title": "Install prerequisites",
      "url": "en/install.html#prerequisites",
      "section": "Install",
      "text": "Docker and Docker Compose v2, Python 3.12+ and uv for local development; the 14-service Compose stack includes PostgreSQL 18, PgBouncer, RabbitMQ, Redis, MinIO, ClamAV, api, workers, beat and nginx; ports 8080 and 8090 are published by default.",
      "keywords": "install prerequisites Docker Compose PostgreSQL PgBouncer RabbitMQ Redis MinIO ClamAV nginx 8080 8090 Python uv"
    },
    {
      "title": "One-click install and quick start steps",
      "url": "en/install.html#quickstart",
      "section": "Install",
      "text": "One-click install: git clone … && cd ai-short-drama && ./deploy/scripts/install.sh (generates a random-secret .env, builds and starts services, waits for health, runs migrations, initializes storage and seeds models; optional HTTP_PORT / S3_PORT / ADMIN_EMAIL / APP_ENV / PYPI_INDEX_URL). Admin email registration requires the X-Admin-Bootstrap-Token printed by the installer; manual steps and environment variables are included.",
      "keywords": "one-click install oneclick install.sh deploy.sh install quick start environment ADMIN_EMAIL HTTP_PORT S3_PORT APP_ENV PYPI_INDEX_URL X-Admin-Bootstrap-Token PLATFORM_ADMIN_BOOTSTRAP_TOKEN TRUSTED_PROXIES readyz"
    },
    {
      "title": "Object storage: MinIO or erikwang2013/oss",
      "url": "en/install.html#storage",
      "section": "Install",
      "text": "S3-compatible protocol (path-style SigV4); S3_ENDPOINT switches MinIO or oss, browsers upload via the nginx :8090 presigned proxy (S3_PRESIGN_MODE=post|put), and init_storage.py idempotently creates the bucket with anonymous GetObject.",
      "keywords": "object storage MinIO erikwang2013 oss S3 presigned 8090 init_storage S3_PRESIGN_MODE GET"
    },
    {
      "title": "LLM provider configuration and connectivity probe",
      "url": "en/install.html#providers",
      "section": "Install",
      "text": "Admin configuration for mainstream domestic and international LLMs: provider presets, base_url, adapters, AES-256-GCM encrypted keys, connectivity probes, and model / route / price management.",
      "keywords": "LLM provider config presets base_url adapters key encryption connectivity probe models routes prices"
    },
    {
      "title": "Environment variables",
      "url": "en/install.html#env",
      "section": "Install",
      "text": "Backend Settings and key Compose / nginx environment variables: APP_ENV, DATABASE_URL, REDIS_URL, RABBITMQ_URL, S3_*, MEDIA_SIGN_SECRET, JWT_*, CREDENTIAL_ENC_KEY, PLATFORM_ADMIN_EMAILS, rate limits and render settings.",
      "keywords": "environment variables Settings APP_ENV DATABASE_URL REDIS_URL RABBITMQ_URL S3 MEDIA_SIGN_SECRET JWT CREDENTIAL_ENC_KEY PLATFORM_ADMIN_EMAILS rate limit render"
    },
    {
      "title": "Repository layout",
      "url": "en/install.html#structure",
      "section": "Install",
      "text": "Repository layout: backend (app / core / modules/v1 / providers / workers / tests / scripts), deploy (compose / nginx / scripts / site), docs and the site static website.",
      "keywords": "repository layout structure backend modules providers workers deploy compose scripts docs site"
    },
    {
      "title": "Troubleshooting",
      "url": "en/install.html#troubleshooting",
      "section": "Install",
      "text": "Troubleshooting port conflicts, Alembic heads / database connectivity, Celery workers, export and caption job queues, /media/ 403, presigned uploads, 429 RATE_LIMITED, 503 FEATURE_DISABLED and model routing / KMS_UNAVAILABLE.",
      "keywords": "troubleshooting port Alembic Celery queues /media/ 403 upload 429 RATE_LIMITED 503 FEATURE_DISABLED KMS_UNAVAILABLE"
    },
    {
      "title": "Production workflow",
      "url": "en/usage.html#workflow",
      "section": "Usage",
      "text": "Delivered backend production flow: create tenant and project, import and structure scripts and storyboards, upload media and configure the model gateway, video export / speech captions / text overlays; all APIs live under /api/v1. AI video generation (image-to-video) is on the v1.4–v1.6 plan (G5a–G5c, G7, G12, L3); only video export and captions are delivered today.",
      "keywords": "usage workflow create project script storyboard upload model gateway video export captions text overlays AI video generation image-to-video G5a G5b G5c G7 G12 L3"
    },
    {
      "title": "Roles & permissions",
      "url": "en/usage.html#roles",
      "section": "Usage",
      "text": "Six tenant roles (owner / admin / producer / editor / reviewer / viewer) with object-level authorization and per-table RLS; 15-minute tokens, refresh rotation and reuse detection, auth_version instant revocation.",
      "keywords": "roles permissions RBAC owner admin producer editor reviewer viewer RLS tokens auth_version"
    },
    {
      "title": "Billing & budgets",
      "url": "en/usage.html#billing",
      "section": "Usage",
      "text": "credit_hold hold / settle / release, three-level budgets and daily cap, 80% / 100% alerts, unit-aware estimates and billing / usage endpoints; a negative balance blocks new submissions.",
      "keywords": "billing credits budgets hold credit_hold settle release three-level budgets daily cap alerts estimates billing ledger pricing estimate costs usage"
    },
    {
      "title": "Video export and platform presets",
      "url": "en/usage.html#export",
      "section": "Usage",
      "text": "20 domestic and international platform presets, 1080p / 2k / 4k / 5k / 8k, 7 aspect ratios, 1–120 fps, source frame-range trimming, cover / contain, bitrate, burned text overlays, explicit AI labels and implicit metadata; render.export / worker-render.",
      "keywords": "video export platform presets 1080p 2k 4k 5k 8k aspect ratio fps frame range cover contain bitrate AI label render.export worker-render"
    },
    {
      "title": "Speech captions and text overlays",
      "url": "en/usage.html#captions",
      "section": "Usage",
      "text": "After a ready purpose=video upload, async ASR transcription (asr_mock / asr_openai) creates source=\"asr\" text overlays; CRUD and PATCH edit text, timing, style and normalized x/y + anchor.",
      "keywords": "speech captions ASR asr_mock asr_openai text overlays text-overlays captions transcribe drag x y anchor worker-audio"
    },
    {
      "title": "Backend API overview",
      "url": "en/usage.html#endpoints",
      "section": "Usage",
      "text": "91 OpenAPI paths: auth / tenants, projects / scripts / storyboards, upload scanning, model gateway, billing / usage, video export, speech captions and text overlays, and runtime business switches; migrations through 0006_feature_switches, 38 logical tables + 2 audit partitions, 29 RLS tables.",
      "keywords": "endpoints API OpenAPI auth tenants projects scripts storyboards upload model gateway billing video export captions switches 91 paths"
    },
    {
      "title": "API versioning",
      "url": "en/usage.html#api",
      "section": "Usage",
      "text": "Unified /api/v1 prefix; v1 allows backward-compatible additions only and breaking changes open /api/v2; X-API-Version: v1 response header; unified error envelope and security headers, cursor pagination, idempotency keys; /healthz and /readyz have no version prefix (/readyz checks the database dependency).",
      "keywords": "API versioning /api/v1 /api/v2 X-API-Version error envelope security headers pagination idempotency /healthz /readyz"
    },
    {
      "title": "FAQ",
      "url": "en/usage.html#faq",
      "section": "Usage",
      "text": "Generation failures and billing, why clients cannot pick models, locked shots, negative balances, output formats, AI labels, enterprise SSO and private deployment, 429 RATE_LIMITED, 503 FEATURE_DISABLED, license and how to run the project (admin registration requires X-Admin-Bootstrap-Token).",
      "keywords": "FAQ failures billing models locked shots balance resolution AI label SSO private deployment 429 503 license run"
    },
    {
      "title": "Runtime business switches",
      "url": "en/usage.html#switches",
      "section": "Usage",
      "text": "8 platform-level runtime business switches: registration, tenant_creation, member_invite, file_upload, llm_generation, asr_captions, video_export, billing_hold; admin GET/PATCH /api/v1/admin/switches, tenant GET /api/v1/system/switches; disabled calls return 503 FEATURE_DISABLED, workers record feature_disabled.",
      "keywords": "runtime business switches registration tenant_creation member_invite file_upload llm_generation asr_captions video_export billing_hold FEATURE_DISABLED feature_disabled admin switches system switches"
    }
  ]
};
