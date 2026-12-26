// Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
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
      "title": "开始使用",
      "url": "index.html#start",
      "section": "首页",
      "text": "v1.3.1（2026-12-26）新增 8 个运行时业务开关（registration / tenant_creation / member_invite / file_upload / llm_generation / asr_captions / video_export / billing_hold，管理端 PATCH 启停 + 租户只读查询，关闭后 503 FEATURE_DISABLED、worker 记 feature_disabled），新增迁移 0006_feature_switches（erik_feature_switch 仅授予 app_rls SELECT；最终 38 张逻辑表 + 2 个审计分区，29 张 RLS 表），14 个 Compose 服务不变、无新增 worker / 环境变量，OpenAPI 共 90 条路径；v1.3.0 的视频导出（20 个平台预设、1080p–8k、7 种画幅、1–120 fps 与源帧区间裁剪、cover/contain、码率、文字叠加烧录、AI 显式标识与隐式元数据、render.export 与 worker-render）以及语音字幕与文字叠加（purpose=video 上传、异步 ASR 默认 asr_mock / asr_openai、文字叠加 CRUD 与 PATCH 拖拽定位、worker-audio）继续可用；v1.2.1 的 G1 计费核心、v1.2.0 的限流与双存储继续可用；前端工作台、资产库、镜头合成、审片与运营后台仍在进行中。可照安装文档启动当前后端栈，或先读使用说明了解已交付接口与后续规划。",
      "keywords": "开始 入口 安装 使用 下载 快速开始 start v1.3.1 业务开关 视频导出 字幕 文字叠加 FEATURE_DISABLED 0006_feature_switches"
    },
    {
      "title": "发布影片 Launch Film",
      "url": "index.html#film",
      "section": "首页",
      "text": "21.5 秒发布短片：EP01 · SC03 · SH07 走过剧本 → 分镜 → 资产 → 生成 → 审片 → 导出全流程；1920×1080 · 30 fps · 原创合成配乐，Cinetic Studio 代码渲染，源码与分镜见 docs/media/cinetic。",
      "keywords": "发布影片 launch film 视频 video 短片 mp4 cinetic 配乐 片花 sh07"
    },
    {
      "title": "项目定位与目标用户",
      "url": "about.html#positioning",
      "section": "项目介绍",
      "text": "面向 MCN / 小工作室、企业项目团队与个人创作者，用一套生产内核支撑快速创作、工作室生产、企业项目三类客户；当前版本 v1.3.1（2026-12-26）新增 8 个运行时业务开关（管理端启停 + 租户只读查询，关闭后 503 FEATURE_DISABLED），v1.3.0 的视频导出（20 个平台预设、1080p–8k、7 种画幅、1–120 fps、文字叠加烧录、AI 显式标识与隐式元数据）以及语音字幕与文字叠加（purpose=video 上传、异步 ASR、文字叠加 CRUD 与拖拽定位）继续保留，v1.2.1 的 G1 计费、v1.2.0 的限流与双对象存储、v1.1.0 后端生产内核继续保留，前端工作台、资产库、镜头合成与审片等仍在推进中。",
      "keywords": "定位 目标用户 客户 MCN 工作室 企业 创作者 项目介绍 v1.3.1 业务开关 FEATURE_DISABLED"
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
      "text": "Tenant → Project → Episode → Scene → Shot → Asset / asset_version → generation_task / generation_attempt → shot_version → review → render_job。Shot 是聚合根，共 38 张核心逻辑表（v1.2.1 起全部 erik_ 前缀，另有 2 个审计分区，29 张 RLS 表；v1.3.0 新增 erik_video_text_overlay，v1.3.1 新增全局 erik_feature_switch 且仅授予 app_rls SELECT）；所有租户表启用 RLS。",
      "keywords": "对象 数据模型 shot asset render_job 聚合根 38 张表 erik_ 表前缀 erik_video_text_overlay erik_feature_switch 29 RLS 0005_video_export_captions 0006_feature_switches tenant project episode scene"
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
      "text": "模块化单体 FastAPI /api/v1，Celery Workers + RabbitMQ 两段式任务，模型网关 ProviderAdapter（openai_compatible / anthropic / gemini + asr_mock / asr_openai），nginx 唯一入口，媒体网关 /media/{key} 与 :8090 S3 上传代理，PostgreSQL 18 + Redis + MinIO（v1.2.0 可选 erikwang2013/oss）；v1.2.1 起全部数据表统一 erik_ 前缀；v1.3.0 新增 worker-audio（ASR 字幕）与 worker-render（视频导出，-c 1），Compose 共 14 个服务。",
      "keywords": "架构 模块化单体 celery rabbitmq nginx fastapi 媒体网关 postgresql redis minio oss 两段式 worker-audio worker-render 14 服务 asr_openai"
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
      "text": "erik_provider、erik_provider_model、erik_model_route、erik_model_price、erik_provider_credential；服务端 resolve_candidates 选路，客户端不能指定 provider / model；仅 transient 错误 fallback ≤ 2 次，content / moderation_blocked / invalid 永不 fallback。v1.2.0 支持 openai_compatible / anthropic / gemini 适配器、10 个 Provider 预设、管理端平台密钥与连通性探测，租户 BYOK 继续可用；v1.3.0 新增 kind=asr、purpose=captions 路由（默认 seed asr_mock，可切换 asr_openai Whisper 兼容）；v1.2.1 修复 NO_PRICE 跳过、参数合并校验、单位估费、structured_output 能力、base_url allowlist、注册表探测、消费幂等与 attempt CAS。",
      "keywords": "模型网关 erik_provider erik_model_route erik_model_price fallback 路由 熔断 BYOK 快照 credential openai anthropic gemini 预设 asr asr_mock asr_openai captions whisper"
    },
    {
      "title": "安全与合规基线",
      "url": "about.html#security",
      "section": "项目介绍",
      "text": "nginx 唯一入口、Argon2id、JWT 轮换与重用检测、auth_version 即时失效、RLS + 对象级授权、跨租户一律 404、上传 magic bytes 与 ClamAV、SSRF 防护、双向内容审核、显式 + 隐式 AI 标识、授权留痕；v1.3.0 视频导出默认烧录显式 AI 标识（include_ai_label 默认开启，ai_label_text 默认「AI 生成」）并始终写入隐式元数据（mp4 元数据：工具、render_job_id、平台/分辨率）。",
      "keywords": "安全 合规 rls 审核 水印 授权 jwt argon2id 跨租户 上传 ssrf AI 标识 导出 元数据"
    },
    {
      "title": "技术栈与开源协议 Apache-2.0",
      "url": "about.html#stack",
      "section": "项目介绍",
      "text": "后端 Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL 18 + PgBouncer + Redis + RabbitMQ + MinIO 或 erikwang2013/oss + Celery；前端 Vue 3 + TypeScript + Naive UI + TanStack Query + Pinia；部署 Docker Compose + nginx。本项目基于 Apache License 2.0 开源，Copyright 2026 erikwang2013；完整协议文本见仓库 LICENSE 文件（https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE），使用说明 FAQ 亦有说明。",
      "keywords": "技术栈 python vue fastapi postgresql redis rabbitmq minio oss celery typescript nginx 开源协议 license apache apache-2.0 许可 版权 copyright erikwang2013 商用"
    },
    {
      "title": "v1.3.1 交付状态",
      "url": "roadmap.html#status",
      "section": "功能迭代",
      "text": "已交付（v1.1.0 生产内核 + v1.2.0 + v1.2.1 + v1.3.0 + v1.3.1）：地基 F1–F12、模型网关 M1–M6、项目与分镜 P1–P7、上传与扫描 A1–A2、限流与安全加固、双对象存储、三类大模型适配与管理端配置、P1 遗留缺陷修复、erik_ 表前缀（38 张逻辑表 + 2 个审计分区，29 张 RLS 表）、G1 计费核心、v1.3.0 视频导出（20 个平台预设、1080p–8k、7 种画幅、1–120 fps 与源帧区间裁剪、cover/contain、码率、文字叠加烧录、AI 显式标识与隐式元数据、render.export 与 worker-render、租约回收/入队补偿/配额复核/并发加固）与语音字幕 / 文字叠加（purpose=video 上传、异步 ASR 默认 asr_mock / asr_openai、文字叠加 CRUD 与 PATCH 拖拽定位、worker-audio），以及 v1.3.1 业务运行时开关（registration / tenant_creation / member_invite / file_upload / llm_generation / asr_captions / video_export / billing_hold，管理端启停 + 租户只读查询，503 FEATURE_DISABLED、worker feature_disabled、非可关入口、0006_feature_switches）；进行中/规划中：剩余 125 项任务按 v1.4–v1.6 计划实施（v1.6 主线 102 项 + Phase 2/3 backlog 23 项；候选池冻结）——Iter 0 前置 X1 Walking Skeleton/技术验证、X2 治理与 X3 客户验证/成本定价，资产库 A3–A12、生成流水线 G2–G12、审片/多镜头渲染/SRT/通知/视觉一致性/多候选/时间线/协作/通知渠道/实时协作 R1–R15、运营/运维/数据导出/数据生命周期/告警/模板/客户成功/试点运营/审批流 O1–O15、前端工作台 FE1–FE11、前端交付基座 Px7、UX 设计系统 Px9、法务合规 Px10、多语言 Px11、白标 Px12、开发者门户 Px13、安全/服务账号/AI 合规/SSO与数据驻留 S1–S11、适配器/真实审核/模型评估/模型生命周期 L1–L8、基础设施/HA/媒体播放/公平调度/BI T1–T9、文档站点/产品分析 Px1–Px13、债务/幂等 outbox/渐进发布/质量与发布工程 D1–D9、商业化/商业运营/财务自动化 B1–B5；第五/六轮新增 X1/X2/X3 与 Px11/A12/R15/Px12/O15/Px13/B5/T9。",
      "keywords": "交付状态 status v1.3.1 v1.3.0 v1.2.1 v1.2.0 v1.1.0 已完成 进行中 规划中 业务开关 运行时开关 FEATURE_DISABLED 0006_feature_switches erik_feature_switch 视频导出 字幕 文字叠加 erik_ G1 G2 A3 A8 G11 R9 O8 FE11 render.export worker-render worker-audio asr_mock"
    },
    {
      "title": "v1.4–v1.6 执行计划（125 项任务）",
      "url": "roadmap.html#phase1",
      "section": "功能迭代",
      "text": "2026-12-28 → 2027-04-02：Iter 0 + 6 个两周迭代 + 春节缓冲，125 项任务（v1.6 主线 102 项 + 23 项 Phase 2/3 backlog；候选池冻结）；Iter 0 先做 X1 Walking Skeleton/8K 实测、X2 范围冻结/治理与 X3 客户验证/成本定价；v1.4.0 可生成（资产库/大文件分片 + 生成流水线 + 真实审核适配器 + 前端交付基座/CI + 设计系统）、v1.5.0 可交付（审片/多镜头渲染/Provider 回调/运营/告警/安全/E2E）、v1.6.0 可试点（真实适配器/数据生命周期/HA-DR/计费运营/AI 合规备案/媒体播放/公平调度/法务治理/试点运营/通知渠道/备份演练/SLO）。完整计划见 docs/development-plan.md。",
      "keywords": "路线图 v1.4 v1.5 v1.6 125项 剩余任务 迭代 phase1 Iter0 X1 WalkingSkeleton X2 治理 X3 客户验证 成本定价 候选池冻结 资产库 大文件 生成流水线 真实审核 前端交付 设计系统 审片 多镜头渲染 Provider回调 数据生命周期 告警 计费运营 AI合规 媒体播放 公平调度 法务合规 试点运营 通知渠道 视觉一致性 多候选 时间线 客户成功 企业SSO 渐进发布 质量工程 导入迁移 实时协作 白标 审批流 开发者门户 财务自动化 BI 可生成 可交付 可试点"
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
      "title": "优先级 P0 / P1 / P2 与范围冻结规则",
      "url": "roadmap.html#priorities",
      "section": "功能迭代",
      "text": "P0 为已冻结的 MVP 基线，只接受缺陷 / 安全 / 合规 / 试点阻塞；P1 进入 Phase 2；P2 进入 Phase 3 或 backlog。2026-12-25 第五轮评审冻结 P0：只接受线上缺陷、P0 安全漏洞、合规硬要求、种子试点阻塞项；新增需求须写明替换的已排期项并经负责人确认；W6 末复核，W7 起种子试点。",
      "keywords": "优先级 P0 P1 P2 范围 排期 backlog 范围冻结 freeze 变更控制 第五轮 2026-12-25 W6 W7 试点"
    },
    {
      "title": "v1.3.0 版本发布",
      "url": "changelog.html#v130",
      "section": "版本日志",
      "text": "2026-12-26 v1.3.0：视频导出（20 个国内外平台预设、1080p/2k/4k/5k/8k、9:16/16:9/1:1/4:5/4:3/21:9/16:10、fps 1–120 与源帧区间裁剪、cover/contain、码率、文字叠加烧录、AI 显式标识与隐式元数据、render.export 与 worker-render、租约回收/入队补偿/配额复核/并发 -c 1 加固；/api/v1/render/platforms、/render/presets、/episodes/{id}/exports、/render-jobs/{id}、/render-jobs/{id}/download 302 600s）与语音字幕 / 文字叠加（purpose=video 上传、POST /episodes/{id}/captions/transcribe 异步 ASR 默认 asr_mock / asr_openai、/episodes/{id}/text-overlays CRUD 与 PATCH /text-overlays/{id} 归一化 x/y + anchor 拖拽定位、worker-audio）；迁移 0005_video_export_captions（erik_video_text_overlay、asr kind 校验、37 张逻辑表 + 2 个审计分区、29 张 RLS 表）、14 个 Compose 服务与 87 条 OpenAPI 路径；前端编辑器、镜头合成、平台直传 API 与真实 ASR 供应商配置仍规划。",
      "keywords": "版本 日志 v1.3.0 2026-12-26 发布 视频导出 平台预设 render.export worker-render 字幕 ASR asr_mock asr_openai text-overlays 文字叠加 worker-audio 0005_video_export_captions erik_video_text_overlay AI 标识 RENDER_ENQUEUE_FAILED CAPTION_ENQUEUE_FAILED RENDER_NOT_READY"
    },
    {
      "title": "v1.2.1 版本发布",
      "url": "changelog.html#v121",
      "section": "版本日志",
      "text": "2026-12-26 v1.2.1：修复全部已识别 P1 遗留缺陷（refresh CAS、跨租户登出、密码重置作废改邮箱 token、邮件正文脱敏、设置字段合并、邀请清理与补偿、项目软删级联、回收站分页、结构化幂等与失败清理、锁定镜头禁重排、对白递增 rev、order_no 唯一、替换并发、直接调用配额锁、If-Match 400、上传配额复核/回收/入队补偿/扩展名修正、NO_PRICE 跳过、参数合并校验、单位估费、structured_output 能力、base_url allowlist、注册表探测、消费幂等、attempt CAS、目录 N+1、审计 UPDATE/DELETE 权限回收、生产 MEDIA_SIGN_SECRET/ClamAV 校验）；迁移 0003_fix_hardening + 0004_prefix_erik 将全部 36 张逻辑表与 2 个审计分区统一 erik_ 前缀（lookup_invite_by_hash 同步）；交付 G1 计费核心（create_hold / settle_hold / release_hold、项目/剧集/镜头三级预算、每日上限、80%/100% 告警、单位估费、billing/summary、billing/ledger、pricing/estimate、projects/{id}/costs、usage 端点）；同步文档与备份 PITR、数据增长指南。",
      "keywords": "版本 日志 v1.2.1 2026-12-26 发布 P1 修复 erik_ 前缀 0004_prefix_erik G1 计费 预扣 结算 释放 三级预算 每日上限 告警 估费 billing ledger pricing estimate costs usage"
    },
    {
      "title": "v1.3.1 版本发布",
      "url": "changelog.html#v131",
      "section": "版本日志",
      "text": "2026-12-26 v1.3.1：新增 8 个运行时业务开关（registration 新用户注册、tenant_creation 创建团队/企业租户、member_invite 成员邀请、file_upload 文件上传、llm_generation LLM 剧本/分镜生成、asr_captions 语音识别字幕、video_export 视频导出渲染、billing_hold 计费预扣）；管理端 GET /api/v1/admin/switches 与 PATCH /api/v1/admin/switches/{key}（写审计 system.switch.update，未知 key 404 SWITCH_NOT_FOUND），租户成员 GET /api/v1/system/switches；关闭后受控请求返回 503 FEATURE_DISABLED（details.switch），worker 任务记 feature_disabled 且不调用 Provider / FFmpeg；billing_hold 仅阻断新的 create_hold，video_export 关闭仍可下载已完成导出；审核 / 审计 / 登录 / 读取 API 不可关闭，租户冻结与 Provider / Model / Route enabled 独立；迁移 0006_feature_switches 新增全局 erik_feature_switch（仅授予 app_rls SELECT；38 张逻辑表 + 2 个审计分区，29 张 RLS 表）；14 个 Compose 服务不变、无新增 worker / 环境变量，OpenAPI 90 条路径；文档同步。基于 v1.3.0 视频导出 / 字幕与 v1.2.x 修复 / G1 / erik_ 前缀。",
      "keywords": "版本 日志 v1.3.1 2026-12-26 发布 业务开关 运行时开关 kill switch registration tenant_creation member_invite file_upload llm_generation asr_captions video_export billing_hold FEATURE_DISABLED SWITCH_NOT_FOUND feature_disabled admin/switches system/switches system.switch.update 0006_feature_switches erik_feature_switch 38 张表 90 条 API"
    },
    {
      "title": "v1.2.0 / v1.1.0 / v1.0.0 历史版本",
      "url": "changelog.html#v110",
      "section": "版本日志",
      "text": "2026-12-26 v1.2.0：全局 API 限流（每 IP 3000 次/分钟 + 租户 api_rpm，429 RATE_LIMITED + Retry-After）与缓存/安全加固；MinIO 或 erikwang2013/oss 对象存储，post|put 预签名上传与 nginx :8090 代理；openai_compatible / anthropic / gemini 适配器、10 个 Provider 预设与管理端配置；架构、请求周期与生命周期图表文档。2026-12-26 v1.1.0：后端生产内核第一阶段交付——PostgreSQL 18 基线迁移与 RLS、认证/会话与多租户 RBAC、模型网关与模型目录、项目/剧集/剧本/分镜与 Preflight、上传扫描（ClamAV）、CI 护栏与 OpenAPI 快照。2026-12-25 v1.0.0：规划基线（4 轮 PM 评审、2 轮架构评审、模型网关、范围冻结、67 项任务拆解）+ 中英双语静态官网 + Docker 部署支持 + 项目宠物「小剧灵」与 README；此前五个规划期里程碑不单独发版。",
      "keywords": "版本 日志 v1.2.0 v1.1.0 v1.0.0 2026-12-26 2026-12-25 限流 429 MinIO oss 大模型 anthropic gemini Provider 预设 后端 生产内核 模型网关 RLS 分镜 上传扫描 CI OpenAPI 规划基线 静态官网 Docker 部署 宠物 里程碑 范围冻结"
    },
    {
      "title": "安装前置条件",
      "url": "install.html#prerequisites",
      "section": "安装文档",
      "text": "Docker Compose 14 服务栈（PostgreSQL 18、PgBouncer、RabbitMQ 4-management、Redis、MinIO（默认）或 erikwang2013/oss、ClamAV、api、worker-orch、worker-llm、worker-moderation、worker-audio、worker-render、beat、nginx）、Python 3.12 + uv；本地建议 4 核 8GB 以上，视频导出与字幕需要 FFmpeg / ffprobe；Node.js + pnpm 属规划中的前端工作台（FE1–FE11）。nginx 对外发布 8080 与 8090（S3 上传代理）。",
      "keywords": "安装 前置 依赖 docker postgres python node pnpm uv ffmpeg ffprobe 环境 minio oss 8090 worker-audio worker-render 14 服务"
    },
    {
      "title": "快速开始步骤",
      "url": "install.html#quickstart",
      "section": "安装文档",
      "text": "获取仓库 https://github.com/erikwang2013/ai-short-drama → 复制 deploy/compose/.env.example 为 .env（生产必填 CREDENTIAL_ENC_KEY，可选 S3_PRESIGN_MODE / S3_UPSTREAM / S3_PORT；.env.example 可能缺少 v1.2+ / v1.3.0 键如 PROVIDER_BASE_URL_ALLOWLIST、FFMPEG_BIN / FFPROBE_BIN / RENDER_FONT_PATH / RENDER_JOB_LEASE_S / RENDER_MAX_SOURCE_DURATION_S，按 docs/deploy/docker.md 补齐；v1.3.1 无新增环境变量）→ docker compose up -d --build 启动 14 服务栈并校验 /healthz → cd backend && uv sync → uv run alembic upgrade head（单头链 0001_baseline → 0002_invite_lookup_fn → 0003_fix_hardening → 0004_prefix_erik → 0005_video_export_captions → 0006_feature_switches，38 张逻辑表 + 2 个审计分区，29 张 RLS 表，全部 erik_ 前缀；erik_feature_switch 仅授予 app_rls SELECT）→ uv run python scripts/init_storage.py 与 scripts/seed_models.py（5 provider / 5 provider_model / 8 route / 5 price，含默认 ASR mock 路由）；前端工作台仍在规划中。",
      "keywords": "快速开始 quickstart git clone github compose alembic 0004_prefix_erik 0005_video_export_captions 0006_feature_switches erik_feature_switch erik_ init_storage seed asr_mock 14 服务 38 张表 29 RLS 前端"
    },
    {
      "title": "对象存储：MinIO 或 erikwang2013/oss",
      "url": "install.html#storage",
      "section": "安装文档",
      "text": "默认内置 MinIO；切换 erikwang2013/oss 时设置 S3_ENDPOINT=http://oss:9000、S3_UPSTREAM=oss:9000、S3_PRESIGN_MODE=put；S3 预签名支持 post|put，浏览器经 nginx :8090 上传代理直传（S3_PORT、S3_PUBLIC_ORIGIN=http://localhost:8090）；上传用途（purpose）自 v1.3.0 起支持 video，作为视频导出与 ASR 字幕的来源；init_storage.py 幂等创建桶并写入匿名 GetObject 策略（--no-public-read 可关闭）。",
      "keywords": "对象存储 storage MinIO oss S3 预签名 presign post put nginx 8090 init_storage bucket 桶 purpose video"
    },
    {
      "title": "大模型 Provider 配置与连通性探测",
      "url": "install.html#providers",
      "section": "安装文档",
      "text": "OpenAI 兼容（OpenAI / DeepSeek / 通义千问 / 智谱 GLM / Moonshot Kimi / 豆包 / MiniMax / 百度文心）、Anthropic Claude、Google Gemini 三类适配器；GET /api/v1/admin/provider-presets 返回 10 个预设；POST/PATCH /api/v1/admin/providers 配置 base_url / adapter / credential_ref / config，/admin/credentials 保存平台密钥，POST /admin/providers/{id}/test 探测连通性（v1.2.1 起外部 base_url 可用 PROVIDER_BASE_URL_ALLOWLIST 限制，探测走适配器注册表）；v1.3.0 起在管理端配置 kind=asr、purpose=captions 的 ASR 模型与路由，默认 seed 为 asr_mock，可切换 asr_openai（OpenAI 兼容 /audio/transcriptions，如 Whisper）。",
      "keywords": "大模型 LLM provider 预设 presets adapter openai anthropic gemini credentials 密钥 探测 test 配置 PROVIDER_BASE_URL_ALLOWLIST asr asr_mock asr_openai captions whisper"
    },
    {
      "title": "环境变量说明",
      "url": "install.html#env",
      "section": "安装文档",
      "text": "APP_ENV、DATABASE_URL（psycopg3 + PgBouncer 6432）、REDIS_URL、RABBITMQ_URL、S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET / S3_PUBLIC_ORIGIN（:8090）/ S3_PRESIGN_MODE（post|put）/ S3_UPSTREAM / S3_PORT、MEDIA_SIGN_SECRET（≥32 字符，仅 [A-Za-z0-9._~-]）、JWT_SECRET / JWT_ISSUER / JWT_AUDIENCE、TRUSTED_PROXIES、CREDENTIAL_ENC_KEY（base64 32 字节，生产必填）、PLATFORM_ADMIN_EMAILS、APP_BASE_URL、PROVIDER_BASE_URL_ALLOWLIST（外部 base_url 允许主机，逗号分隔精确主机或 .suffix，空=不限制）、API_RATE_LIMIT_ENABLED / API_RATE_LIMIT_PER_MINUTE（3000）/ RATE_LIMIT_FAIL_CLOSED、CLAMAV_HOST / CLAMAV_PORT / CLAMAV_ENABLED（生产非 dev/test 必须为 true）、MODERATION_POLICY_VERSION / MODERATION_BLOCKLIST、MAX_UPLOAD_MB_DEFAULT、MAX_REQUEST_BODY_BYTES、FFMPEG_BIN（ffmpeg）/ FFPROBE_BIN（ffprobe）/ RENDER_FONT_PATH（镜像内 Noto CJK 字体路径）/ RENDER_JOB_LEASE_S（1900）/ RENDER_MAX_SOURCE_DURATION_S（7200）；v1.3.1 无新增环境变量，运行时业务开关走 erik_feature_switch 表；生产会校验 JWT_SECRET 长度、CREDENTIAL_ENC_KEY 格式、MEDIA_SIGN_SECRET 与 CLAMAV_ENABLED。",
      "keywords": "环境变量 env MEDIA_SIGN_SECRET CLAMAV_ENABLED PROVIDER_BASE_URL_ALLOWLIST JWT_SECRET TRUSTED_PROXIES API_RATE_LIMIT_ENABLED S3_PRESIGN_MODE S3_UPSTREAM S3_PORT RATE_LIMIT_FAIL_CLOSED FFMPEG_BIN FFPROBE_BIN RENDER_FONT_PATH RENDER_JOB_LEASE_S RENDER_MAX_SOURCE_DURATION_S v1.3.1 无新增"
    },
    {
      "title": "项目目录结构",
      "url": "install.html#structure",
      "section": "安装文档",
      "text": "v1.3.1 实际布局：backend/（app 含 core/switches.py 运行时业务开关、alembic 含 0006_feature_switches、scripts 含 init_storage.py、tests）、deploy/compose/（14 服务与 nginx 媒体网关 :8080 + S3 上传代理 :8090，worker-orchestration / llm / moderation / audio / render）、docs/（含 openapi.json 与 assets 图表）与 site/；frontend/ 列入 FE1–FE11 规划尚未创建；compose 仅由 nginx 发布 HTTP_PORT（默认 8080）与 S3_PORT（默认 8090），网络分 edge / app / data。",
      "keywords": "目录结构 repo backend frontend deploy compose docs api worker 端口 8080 8090 14 服务 worker-audio worker-render 0005_video_export_captions 0006_feature_switches switches.py"
    },
    {
      "title": "常见问题排查",
      "url": "install.html#troubleshooting",
      "section": "安装文档",
      "text": "端口被占用（nginx 发布 8080 / 8090）、Alembic 迁移失败（psycopg3 单头链 0001 → 0002 → 0003_fix_hardening → 0004_prefix_erik → 0005_video_export_captions → 0006_feature_switches，38 张逻辑表 + 2 个审计分区）、worker 队列（worker-orch / worker-llm / worker-moderation / worker-audio / worker-render）与媒体队列规划、导出 / 字幕任务长期排队（render.export → worker-render、captions.transcribe → worker-audio，检查 FFMPEG_BIN / FFPROBE_BIN / RENDER_FONT_PATH 与 RENDER_JOB_LEASE_S 租约回收）、媒体 403 secure_link、init_storage 建桶与匿名读策略、浏览器上传 403 SignatureDoesNotMatch 或大小不符、429 RATE_LIMITED、503 FEATURE_DISABLED（8 个运行时业务开关，管理端 GET/PATCH /api/v1/admin/switches 启停，租户 GET /api/v1/system/switches 查询）、worker feature_disabled、Provider 连通性探测失败、seed_models 计数（5 provider / 5 provider_model / 8 route / 5 price，含默认 asr_mock 路由）、CREDENTIAL_ENC_KEY 缺失导致 503 KMS_UNAVAILABLE、MEDIA_SIGN_SECRET / CLAMAV_ENABLED 生产校验失败等常见问题的排查方式。",
      "keywords": "排查 troubleshooting 常见问题 端口 迁移 0004_prefix_erik 0005_video_export_captions 0006_feature_switches erik_ worker 队列 导出 字幕 render.export captions.transcribe 媒体 403 minio init_storage 上传 429 FEATURE_DISABLED 业务开关 provider asr_mock"
    },
    {
      "title": "生产流程总览",
      "url": "usage.html#workflow",
      "section": "使用说明",
      "text": "七步生产闭环并标注交付状态：建项目与导入剧本、结构化确认（已交付）；资产绑定（规划 A3–A8）；模型路由与预览（已交付）、关键帧/视频/配音生成（规划 G4–G10）；Preflight 校验（已交付）、连续性与审片（规划）；渲染导出（v1.3.0 已交付基于已就绪源视频的视频导出；基于 approved 快照的镜头合成规划 R5–R6 / G10）；v1.2.1 已交付 G1 计费核心（预扣/结算/释放、三级预算、每日上限与告警），v1.3.0 交付语音字幕（异步 ASR）与文字叠加，v1.3.1 新增 8 个运行时业务开关（运维熔断，见「运行时业务开关」）。",
      "keywords": "使用 流程 workflow 建项目 剧本 分镜 资产 关键帧 视频 配音 审片 导出 视频导出 字幕 文字叠加 G1 计费 v1.3.0 v1.3.1 业务开关"
    },
    {
      "title": "角色与权限",
      "url": "usage.html#roles",
      "section": "使用说明",
      "text": "六种租户角色：owner / admin / producer / editor / reviewer / viewer；RBAC 与 Entitlements 已在 v1.1.0 交付（plan + tenant.settings 白名单覆盖）。对象级授权 + 租户 RLS（app_rls + FORCE RLS），跨租户与软删资源一律 404，审计同事务写入；v1.2.0 起 /api/v1/* 启用全局 API 限流（默认每 IP 3000 次/分钟，叠加租户 api_rpm），超限返回 429 RATE_LIMITED + Retry-After；v1.2.1 修复 refresh 并发 CAS、跨租户登出与密码重置作废改邮箱 token。",
      "keywords": "角色 权限 owner admin producer editor reviewer viewer rbac 对象级授权"
    },
    {
      "title": "计费与预算",
      "url": "usage.html#billing",
      "section": "使用说明",
      "text": "v1.2.1 交付 G1 计费核心：create_hold / settle_hold / release_hold（erik_credit_hold + erik_credit_ledger）、项目/剧集/镜头三级预算（超预算 409 BUDGET_EXCEEDED，force=true 需 producer+ 并写审计）、每日上限与租户冻结（TENANT_FROZEN）、80%/100% 告警、按 unit 估费与 5 个端点（billing/summary、billing/ledger、pricing/estimate、projects/{id}/costs、usage）；v1.1.0 的 consume_direct 直接扣费继续保留，并补齐消费幂等、attempt CAS 与 NO_PRICE 跳过；v1.3.1 的 billing_hold 开关只阻断新的 create_hold，已有预扣结算与释放不受影响。",
      "keywords": "计费 credits 预算 预扣 hold credit_hold 结算 settle 释放 release 三级预算 每日上限 告警 估费 并发 配额 余额 幂等 erik_ G1 billing_hold v1.3.1"
    },
    {
      "title": "视频导出与平台预设",
      "url": "usage.html#export",
      "section": "使用说明",
      "text": "v1.3.0 交付 render.export 异步导出（worker-render，-c 1）：20 个平台预设（抖音/快手/微信视频号/小红书/B站/西瓜/优酷/腾讯视频/爱奇艺/芒果TV；YouTube、YouTube Shorts、TikTok、Instagram Reels/Feed、Facebook、X/Twitter、Vimeo、LinkedIn、Pinterest）；分辨率 1080p/2k/4k/5k/8k，画幅 9:16/16:9/1:1/4:5/4:3/21:9/16:10，fps 1–120，源帧区间 start_frame/end_frame 裁剪，fit=cover|contain，video_bitrate_kbps 100–200000；burn_overlays 默认 true 烧录文字叠加；include_ai_label 默认 true（ai_label_text 默认「AI 生成」）烧录显式标识，隐式 mp4 元数据始终写入；端点 GET /api/v1/render/platforms、GET /api/v1/render/presets、POST /api/v1/episodes/{id}/exports（202，Idempotency-Key 可选）、GET /api/v1/episodes/{id}/export-jobs、GET /api/v1/render-jobs/{id}、GET /api/v1/render-jobs/{id}/download（302 预签名 600s）；错误码 RENDER_ENQUEUE_FAILED（503，入队补偿置 failed）、RENDER_NOT_READY（409）、VALIDATION_ERROR（422 非视频源）、QUOTA_EXCEEDED（409 上传配额）、duration_too_long / quota_exceeded（作业失败）。",
      "keywords": "视频导出 导出 render.export worker-render 平台预设 抖音 快手 视频号 小红书 B站 YouTube TikTok 1080p 2k 4k 5k 8k 9:16 16:9 fps 帧区间 cover contain 码率 文字叠加烧录 AI 标识 隐式元数据 render/platforms render/presets exports render-jobs download RENDER_ENQUEUE_FAILED RENDER_NOT_READY QUOTA_EXCEEDED duration_too_long quota_exceeded"
    },
    {
      "title": "语音字幕与文字叠加",
      "url": "usage.html#captions",
      "section": "使用说明",
      "text": "v1.3.0 流程：上传（purpose=video）→ POST /api/v1/episodes/{id}/captions/transcribe（202，{upload_id, language?, replace_existing?}，默认替换 AI 字幕保留手动文字）→ GET /api/v1/episodes/{id}/captions/jobs 与 GET /api/v1/captions/jobs/{task_id} → 文字叠加 CRUD（GET/POST /api/v1/episodes/{id}/text-overlays、PATCH /api/v1/text-overlays/{id} 改文字/起止时间/样式与归一化 x/y 0–1 + 9 种 anchor 拖拽定位、DELETE /api/v1/text-overlays/{id}）→ 导出烧录。ASR 走 kind=asr、purpose=captions 路由，默认 seed asr_mock，可切 asr_openai（Whisper 兼容）；worker-audio 消费 captions.transcribe；错误码 CAPTION_ENQUEUE_FAILED（503）、VALIDATION_ERROR（422）、UPLOAD_NOT_READY（409）、QUOTA_EXCEEDED（409）、duration_too_long / quota_exceeded（作业侧失败）。",
      "keywords": "字幕 ASR 语音字幕 文字叠加 text-overlays captions transcribe worker-audio captions.transcribe asr_mock asr_openai Whisper purpose=video 拖拽 anchor 归一化 CAPTION_ENQUEUE_FAILED UPLOAD_NOT_READY QUOTA_EXCEEDED duration_too_long quota_exceeded"
    },
    {
      "title": "v1.3.1 已交付后端接口",
      "url": "usage.html#endpoints",
      "section": "使用说明",
      "text": "认证 /api/v1/auth/* 与 /me；租户/成员/邀请/套餐；项目、剧集、剧本结构化与确认、场景/镜头/对白 CRUD（rev + If-Match）、分镜生成与 Preflight；上传预签名（S3_PRESIGN_MODE=post|put，经 nginx :8090，purpose 支持 video）与扫描；模型目录与 Provider 管理（v1.2.0 新增 provider-presets、providers、credentials、test 与租户 BYOK，全局限流 429 RATE_LIMITED + Retry-After）；v1.2.1 新增 G1 计费与用量：GET /api/v1/billing/summary、GET /api/v1/billing/ledger、GET /api/v1/pricing/estimate?shot_id=&kind=、GET /api/v1/projects/{id}/costs?group_by=episode|shot|day、GET /api/v1/usage；v1.3.0 新增视频导出（GET /api/v1/render/platforms、GET /api/v1/render/presets、POST /api/v1/episodes/{id}/exports、GET /api/v1/episodes/{id}/export-jobs、GET /api/v1/render-jobs/{id}、GET /api/v1/render-jobs/{id}/download）与语音字幕 / 文字叠加（POST /api/v1/episodes/{id}/captions/transcribe、GET /api/v1/episodes/{id}/captions/jobs、GET /api/v1/captions/jobs/{task_id}、/api/v1/episodes/{id}/text-overlays、PATCH /api/v1/text-overlays/{id}、DELETE /api/v1/text-overlays/{id}）；v1.3.1 新增运行时业务开关：GET /api/v1/admin/switches、PATCH /api/v1/admin/switches/{key}（写审计 system.switch.update，未知 key 404 SWITCH_NOT_FOUND）、GET /api/v1/system/switches（租户成员只读）；数据库 38 张逻辑表 + 2 个审计分区（29 张 RLS 表），全部 erik_ 前缀（含 erik_feature_switch）；OpenAPI 90 条路径，完整契约见 docs/openapi.json。",
      "keywords": "接口 endpoints API 认证 租户 项目 剧本 分镜 镜头 上传 扫描 模型目录 provider-presets credentials test 429 RATE_LIMITED billing summary ledger pricing estimate costs usage 视频导出 render/platforms render/presets exports render-jobs 字幕 captions transcribe text-overlays 文字叠加 admin/switches system/switches FEATURE_DISABLED SWITCH_NOT_FOUND 业务开关 erik_feature_switch erik_ openapi v1.3.1 90"
    },
    {
      "title": "API 版本化说明",
      "url": "usage.html#api",
      "section": "使用说明",
      "text": "所有业务接口位于 /api/v1；v1 内只做兼容增量，破坏性变更开 /api/v2；声明 X-API-Version，/healthz、/readyz、/metrics 例外；统一错误体 {code,message,request_id,details?}、X-Request-Id、安全头与 413 限制、cursor 分页、docs/openapi.json 快照；v1.2.0 新增全局 /api/v1/* 限流（每 IP 滑动窗口 3000 次/分钟，可叠加租户 api_rpm），超限 429 + Retry-After + RATE_LIMITED；v1.2.1 已交付结构化幂等（剧本结构化等接口支持 Idempotency-Key 重放，同键不同载荷 409 IDEMPOTENCY_CONFLICT），其余写请求统一幂等中间件随 G2–G12 完善；v1.3.0 的视频导出（render.export）与字幕转写（captions.transcribe）为异步任务，通过任务端点轮询状态；Bearer 15 分钟。",
      "keywords": "API 版本 v1 v2 X-API-Version healthz readyz metrics openapi idempotency 幂等 IDEMPOTENCY_CONFLICT cursor 分页 SSE 限流 429 Retry-After RATE_LIMITED render.export captions.transcribe 异步任务"
    },
    {
      "title": "常见问题 FAQ",
      "url": "usage.html#faq",
      "section": "使用说明",
      "text": "这个项目现在能运行吗（v1.3.1 后端可运行，含 8 个运行时业务开关、v1.3.0 视频导出 / 语音字幕与文字叠加、G1 计费与 erik_ 表前缀；前端规划中）？接口返回 503 FEATURE_DISABLED 是什么原因（8 个运行时业务开关关闭，details.switch 标明 key，管理端启停 + 租户查询）？画幅和分辨率是什么规格（1080p–8k、7 种画幅、20 个平台预设）？AI 生成内容如何标识（导出默认烧录显式标识并始终写入隐式元数据）？为什么客户端不能指定模型？接口返回 429 RATE_LIMITED 怎么办？余额为何会变负（credit_hold 预扣/结算/释放，billing_hold 仅阻断新 create_hold）？锁定镜头能否修改？审核能否关闭（不可被业务开关关闭）？",
      "keywords": "FAQ 常见问题 503 FEATURE_DISABLED 业务开关 运行时开关 下载 模型 供应商 429 RATE_LIMITED 限流 一致性 审核 模式 迁移 credit_hold v1.3.1 v1.3.0 视频导出 平台预设 分辨率 画幅 AI 标识 字幕"
    },
    {
      "title": "运行时业务开关",
      "url": "usage.html#switches",
      "section": "使用说明",
      "text": "v1.3.1 新增 8 个平台级运行时业务开关，落库全局表 erik_feature_switch（迁移 0006_feature_switches，仅授予 app_rls SELECT）：registration 新用户注册、tenant_creation 创建团队/企业租户、member_invite 成员邀请、file_upload 文件上传、llm_generation LLM 剧本/分镜生成、asr_captions 语音识别字幕、video_export 视频导出渲染、billing_hold 计费预扣。管理端 GET /api/v1/admin/switches 列出状态，PATCH /api/v1/admin/switches/{key} 提交 enabled 与可选 reason（≤200 字符），写审计 system.switch.update，未知 key 404 SWITCH_NOT_FOUND；租户成员 GET /api/v1/system/switches 只读查询。关闭后受控入口返回 503 FEATURE_DISABLED（details.switch），worker 任务记 feature_disabled 不调用 Provider / FFmpeg；billing_hold 仅阻断新的 create_hold，video_export 关闭仍可下载已完成导出；审核 / 审计 / 登录 / 读取 API 不可关闭，租户冻结与 Provider / Model / Route enabled 独立。无新增 worker / 环境变量，14 个 Compose 服务不变；迁移后 38 张逻辑表 + 2 个审计分区、29 张 RLS 表，OpenAPI 90 条路径。",
      "keywords": "运行时业务开关 业务开关 kill switch FEATURE_DISABLED SWITCH_NOT_FOUND feature_disabled erik_feature_switch 0006_feature_switches registration tenant_creation member_invite file_upload llm_generation asr_captions video_export billing_hold admin/switches system/switches system.switch.update app_rls 38 张表 90 条 API v1.3.1"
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
      "title": "Get started",
      "url": "en/index.html#start",
      "section": "Home",
      "text": "v1.3.1 (2026-12-26) adds eight runtime business kill switches (registration, tenant_creation, member_invite, file_upload, llm_generation, asr_captions, video_export and billing_hold; admin PATCH toggle + tenant read-only lookup; disabled calls return 503 FEATURE_DISABLED and worker tasks record feature_disabled) and migration 0006_feature_switches (erik_feature_switch granted SELECT only to app_rls; 38 logical tables plus 2 audit partitions, 29 RLS tables), with 14 Compose services unchanged, no new workers or environment variables, and 90 OpenAPI paths; the v1.3.0 video export (20 platform presets, 1080p–8k, 7 aspect ratios, 1–120 fps with source frame-range trimming, cover/contain, bitrate, text overlay burn-in, explicit AI label and implicit metadata, render.export and worker-render) plus speech captions and text overlays (purpose=video uploads, async ASR with default asr_mock / asr_openai, overlay CRUD and PATCH drag positioning, worker-audio) remain available; the v1.2.1 G1 billing core and v1.2.0 rate limiting and dual storage remain available; the frontend workbench, asset library, shot composition, review and admin are still in progress. Start the current backend stack via the install guide, or read the usage guide for delivered APIs and what comes next.",
      "keywords": "start get started install usage download quick start v1.3.1 business switches video export captions text overlays FEATURE_DISABLED 0006_feature_switches"
    },
    {
      "title": "Launch Film",
      "url": "en/index.html#film",
      "section": "Home",
      "text": "A 21.5 s launch film: EP01 · SC03 · SH07 travels Script → Storyboard → Assets → Generate → Review → Render; 1920×1080 · 30 fps · original synthesized score, code-rendered with Cinetic Studio; source and storyboard in docs/media/cinetic.",
      "keywords": "launch film video mp4 cinetic trailer short film score sh07"
    },
    {
      "title": "Positioning & target users",
      "url": "en/about.html#positioning",
      "section": "About",
      "text": "Built for MCNs and small studios, enterprise production teams and individual creators: one production kernel serving Quick Creation, Studio Production and Enterprise Projects. The current v1.3.1 release (2026-12-26) adds eight runtime business kill switches (admin toggle + tenant read-only lookup; disabled calls return 503 FEATURE_DISABLED), while the v1.3.0 video export (20 platform presets, 1080p–8k, 7 aspect ratios, 1–120 fps, text overlay burn-in, explicit AI label and implicit metadata) plus speech captions and text overlays (purpose=video uploads, async ASR, overlay CRUD with drag positioning) remain, and the v1.2.1 G1 billing core, the v1.2.0 rate limiting and dual object storage and the v1.1.0 backend production core remain; the frontend workbench, asset library, shot composition and review remain in progress.",
      "keywords": "positioning target users customers MCN studio enterprise creators about v1.3.1 business switches FEATURE_DISABLED"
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
      "text": "Tenant → Project → Episode → Scene → Shot → Asset / asset_version → generation_task / generation_attempt → shot_version → review → render_job. The shot is the aggregate root; 38 core logical tables in total (all erik_-prefixed since v1.2.1, plus 2 audit partitions and 29 RLS tables; v1.3.0 adds erik_video_text_overlay, v1.3.1 adds the global erik_feature_switch granted SELECT only to app_rls); RLS is enabled on every tenant table.",
      "keywords": "objects data model shot asset render_job aggregate root 38 tables erik_ prefix erik_video_text_overlay erik_feature_switch 29 RLS 0005_video_export_captions 0006_feature_switches tenant project episode scene"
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
      "text": "Modular monolith FastAPI /api/v1, Celery Workers + RabbitMQ two-phase tasks, model gateway ProviderAdapter (openai_compatible / anthropic / gemini plus asr_mock / asr_openai), nginx as the only entry, media gateway /media/{key} and :8090 S3 upload proxy, PostgreSQL 18 + Redis + MinIO (v1.2.0 optionally erikwang2013/oss); since v1.2.1 every database table uses the erik_ prefix; v1.3.0 adds worker-audio (ASR captions) and worker-render (video export, -c 1), for 14 Compose services in total.",
      "keywords": "architecture modular monolith celery rabbitmq nginx fastapi media gateway postgresql redis minio oss two-phase worker-audio worker-render 14 services asr_openai"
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
      "text": "erik_provider, erik_provider_model, erik_model_route, erik_model_price and erik_provider_credential. Server-side resolve_candidates picks models; clients never specify provider / model. Only transient errors fall back (≤ 2); content, moderation_blocked and invalid never fall back. v1.2.0 supports openai_compatible / anthropic / gemini adapters, 10 provider presets, admin platform keys and connectivity probes, while tenant BYOK keeps working; v1.3.0 adds kind=asr, purpose=captions routing (default seeded asr_mock, switchable to asr_openai Whisper-compatible); v1.2.1 fixes NO_PRICE skipping, merged param validation, unit estimates, structured_output capability, base_url allowlist, registry-based probes, consume idempotency and attempt CAS.",
      "keywords": "model gateway erik_provider erik_model_route erik_model_price fallback routing circuit breaker BYOK snapshot credential openai anthropic gemini presets asr asr_mock asr_openai captions whisper"
    },
    {
      "title": "Security & compliance baseline",
      "url": "en/about.html#security",
      "section": "About",
      "text": "nginx as the only entry, Argon2id, JWT rotation and reuse detection, instant auth_version revocation, RLS + object-level authorization, cross-tenant always 404, upload magic bytes and ClamAV, SSRF guards, two-way moderation, explicit + hidden AI labels, consent trail; v1.3.0 video export burns in an explicit AI label by default (include_ai_label on by default, ai_label_text default AI 生成) and always writes implicit metadata (mp4 metadata: tool, render_job_id, platform/resolution).",
      "keywords": "security compliance rls moderation watermark consent jwt argon2id cross-tenant upload ssrf AI label export metadata"
    },
    {
      "title": "Tech stack & license Apache-2.0",
      "url": "en/about.html#stack",
      "section": "About",
      "text": "Backend: Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL 18 + PgBouncer + Redis + RabbitMQ + MinIO or erikwang2013/oss + Celery. Frontend: Vue 3 + TypeScript + Naive UI + TanStack Query + Pinia. Deploy: Docker Compose + nginx. Open source under the Apache License 2.0, Copyright 2026 erikwang2013; the full text is in the repository LICENSE file (https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE), and the usage FAQ covers it too.",
      "keywords": "tech stack python vue fastapi postgresql redis rabbitmq minio oss celery typescript nginx license apache apache-2.0 open source copyright erikwang2013 commercial use"
    },
    {
      "title": "v1.3.1 delivery status",
      "url": "en/roadmap.html#status",
      "section": "Roadmap",
      "text": "Delivered (v1.1.0 production core + v1.2.0 + v1.2.1 + v1.3.0 + v1.3.1): foundation F1–F12, model gateway M1–M6, projects and storyboards P1–P7, uploads and scanning A1–A2, rate limiting and security hardening, dual object storage, three LLM adapter families with admin configuration, P1 legacy defect fixes, the erik_ table prefix (38 logical tables plus 2 audit partitions, 29 RLS tables), the G1 billing core, the v1.3.0 release: video export (20 platform presets, 1080p–8k, 7 aspect ratios, 1–120 fps with source frame-range trimming, cover/contain, bitrate, text overlay burn-in, explicit AI label and implicit metadata, render.export and worker-render, lease recovery / enqueue compensation / quota recheck / concurrency hardening) and speech captions / text overlays (purpose=video uploads, async ASR with default asr_mock / asr_openai, overlay CRUD and PATCH drag positioning, worker-audio), and v1.3.1 runtime business switches (registration / tenant_creation / member_invite / file_upload / llm_generation / asr_captions / video_export / billing_hold, admin toggle + tenant read-only lookup, 503 FEATURE_DISABLED, worker feature_disabled, non-switchable endpoints, 0006_feature_switches). In progress / planned: 125 tasks proceed under the v1.4–v1.6 plan (102 v1.6 mainline + 23 Phase 2/3 backlog; candidate pool frozen) — Iter 0 X1 walking skeleton/tech validation, X2 governance & X3 customer validation/cost-pricing, asset library A3–A12, generation pipeline G2–G12, review/multi-shot render/SRT/notifications/visual consistency/multi-candidate/timeline/collaboration/notification channels/real-time collaboration R1–R15, admin/ops/data export/lifecycle/alerting/templates/customer success/pilot ops/approval workflow O1–O15, frontend workbench FE1–FE11, frontend delivery base Px7, UX design system Px9, legal compliance Px10, i18n Px11, white-label Px12, developer portal Px13, security/service accounts/AI compliance/SSO & data residency S1–S11, adapters/real moderation/model eval/model lifecycle L1–L8, infrastructure/HA/media delivery/fairness/BI T1–T9, docs/site/product analytics Px1–Px13, debt/idempotency outbox/progressive delivery/quality & release engineering D1–D9, commercialisation/business ops/finance automation B1–B5; fifth/sixth-round additions X1/X2/X3 and Px11/A12/R15/Px12/O15/Px13/B5/T9.",
      "keywords": "delivery status v1.3.1 v1.3.0 v1.2.1 v1.2.0 v1.1.0 delivered in progress planned business switches kill switch FEATURE_DISABLED 0006_feature_switches erik_feature_switch video export captions text overlays erik_ G1 G2 A3 A8 G11 R9 O8 FE11 render.export worker-render worker-audio asr_mock"
    },
    {
      "title": "v1.4–v1.6 execution plan (125 tasks)",
      "url": "en/roadmap.html#phase1",
      "section": "Roadmap",
      "text": "2026-12-28 → 2027-04-02: Iter 0 + 6 two-week iterations + Spring Festival buffer, 125 tasks (102 v1.6 mainline + 23 Phase 2/3 backlog; candidate pool frozen); Iter 0 runs X1 walking skeleton/8K benchmark, X2 scope freeze/governance and X3 customer validation/cost-pricing; v1.4.0 Can Generate (assets/large-file multipart + generation pipeline + real moderation adapter + frontend delivery/CI base + design system), v1.5.0 Deliverable (review/multi-shot render/provider webhook/ops/alerting/security/E2E), v1.6.0 Pilot-ready (real adapters/data lifecycle/HA-DR/billing ops/AI compliance filing/media delivery/fairness/legal governance/pilot ops/notification channels/backup drills/SLO). Full plan in docs/development-plan.md.",
      "keywords": "roadmap v1.4 v1.5 v1.6 125 tasks remaining iterations phase1 Iter0 X1 walking skeleton X2 governance X3 customer validation cost pricing candidate pool frozen assets large file generation pipeline real moderation frontend delivery design system review multi-shot render provider webhook data lifecycle alerting billing ops AI compliance media delivery fairness legal governance pilot ops notification channels visual consistency multi-candidate timeline customer success enterprise SSO progressive delivery quality engineering import migration real-time collaboration white-label approval workflow developer portal finance automation BI can generate deliverable pilot ready"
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
      "title": "Priorities P0 / P1 / P2 and scope freeze rules",
      "url": "en/roadmap.html#priorities",
      "section": "Roadmap",
      "text": "P0 is the frozen MVP baseline and only accepts defects, security, compliance and pilot blockers; P1 moves to Phase 2; P2 moves to Phase 3 or the backlog. The fifth review on 2026-12-25 froze P0: only production bugs, P0 security issues, hard compliance requirements and seed-pilot blockers are accepted; new asks must name the scheduled item they replace and get owner sign-off. Re-check at end of W6; pilot from W7.",
      "keywords": "priorities P0 P1 P2 scope schedule backlog scope freeze change control fifth review 2026-12-25 W6 W7 pilot"
    },
    {
      "title": "v1.3.0 release",
      "url": "en/changelog.html#v130",
      "section": "Changelog",
      "text": "2026-12-26 v1.3.0: video export (20 domestic and international platform presets, 1080p/2k/4k/5k/8k, 9:16/16:9/1:1/4:5/4:3/21:9/16:10, fps 1–120 with source frame-range trimming, cover/contain, bitrate, text overlay burn-in, explicit AI label and implicit metadata, render.export and worker-render, lease recovery / enqueue compensation / quota recheck / concurrency -c 1 hardening; /api/v1/render/platforms, /render/presets, /episodes/{id}/exports, /render-jobs/{id}, /render-jobs/{id}/download 302 600s) and speech captions / text overlays (purpose=video uploads, POST /episodes/{id}/captions/transcribe async ASR defaulting to asr_mock with asr_openai switch, /episodes/{id}/text-overlays CRUD and PATCH /text-overlays/{id} normalized x/y + anchor drag positioning, worker-audio); migration 0005_video_export_captions (erik_video_text_overlay, asr kind checks, 37 logical tables plus 2 audit partitions, 29 RLS tables), 14 Compose services and 87 OpenAPI paths; frontend editor, shot composition, direct platform upload APIs and real ASR provider configuration remain planned.",
      "keywords": "release changelog v1.3.0 2026-12-26 video export platform presets render.export worker-render captions ASR asr_mock asr_openai text-overlays worker-audio 0005_video_export_captions erik_video_text_overlay AI label RENDER_ENQUEUE_FAILED CAPTION_ENQUEUE_FAILED RENDER_NOT_READY"
    },
    {
      "title": "v1.2.1 release",
      "url": "en/changelog.html#v121",
      "section": "Changelog",
      "text": "2026-12-26 v1.2.1: all identified P1 legacy defects fixed (refresh CAS, cross-tenant logout, password reset invalidating email-change tokens, mail body redaction, settings field merge, invite cleanup/compensation, project soft-delete cascade, trash pagination, structured idempotency/failure cleanup, locked shot reorder guard, dialogue rev bump, order_no uniqueness, replace concurrency, direct quota lock, If-Match 400, upload quota recheck/reclaim/enqueue compensation/extension fix, NO_PRICE skip, merged param validation, unit estimates, structured_output capability, base_url allowlist, registry-based probe, consume idempotency, attempt CAS, catalog N+1, audit UPDATE/DELETE grants revoked, production MEDIA_SIGN_SECRET/ClamAV validation); migrations 0003_fix_hardening + 0004_prefix_erik prefix all 36 logical tables and 2 audit partitions with erik_ (lookup_invite_by_hash updated); G1 billing core delivered (create_hold / settle_hold / release_hold, project / episode / shot three-level budgets, daily cap, 80% / 100% alerts, unit-aware estimates, billing/summary, billing/ledger, pricing/estimate, projects/{id}/costs and usage endpoints); docs, backup PITR and data-growth guidance synced.",
      "keywords": "release changelog v1.2.1 2026-12-26 P1 fixes erik_ prefix 0004_prefix_erik G1 billing credit_hold settle release three-level budgets daily cap alerts estimates billing ledger pricing estimate costs usage"
    },
    {
      "title": "v1.3.1 release",
      "url": "en/changelog.html#v131",
      "section": "Changelog",
      "text": "2026-12-26 v1.3.1: eight runtime business kill switches (registration, tenant_creation, member_invite, file_upload, llm_generation, asr_captions, video_export and billing_hold); admin GET /api/v1/admin/switches and PATCH /api/v1/admin/switches/{key} (audit system.switch.update, unknown key 404 SWITCH_NOT_FOUND), tenant members GET /api/v1/system/switches; disabled requests return 503 FEATURE_DISABLED (details.switch) and worker tasks fail feature_disabled without calling providers / FFmpeg; billing_hold blocks only new create_hold, disabled video_export still allows downloading completed jobs; moderation / audit / login / read APIs cannot be switched off, tenant freeze and Provider / Model / Route enabled remain independent; migration 0006_feature_switches adds the global erik_feature_switch table (SELECT only to app_rls; 38 logical tables plus 2 audit partitions, 29 RLS tables); 14 Compose services unchanged, no new workers or env vars, 90 OpenAPI paths; docs synced. Builds on v1.3.0 video export / captions and v1.2.x fixes / G1 / erik_ prefix.",
      "keywords": "release changelog v1.3.1 2026-12-26 business switches runtime kill switch registration tenant_creation member_invite file_upload llm_generation asr_captions video_export billing_hold FEATURE_DISABLED SWITCH_NOT_FOUND feature_disabled admin/switches system/switches system.switch.update 0006_feature_switches erik_feature_switch 38 tables 90 API"
    },
    {
      "title": "v1.2.0 / v1.1.0 / v1.0.0 history",
      "url": "en/changelog.html#v110",
      "section": "Changelog",
      "text": "2026-12-26 v1.2.0: global API rate limiting (3000 requests/min per IP plus tenant api_rpm, 429 RATE_LIMITED + Retry-After) and cache/security hardening; MinIO or erikwang2013/oss object storage with post|put presigned uploads through nginx :8090; openai_compatible / anthropic / gemini adapters, 10 provider presets and admin configuration; architecture, request-cycle and lifecycle diagram docs. 2026-12-26 v1.1.0: the first backend production-core milestone — PostgreSQL 18 baseline migration and RLS, auth/sessions and multi-tenant RBAC, the model gateway and model catalog, projects/episodes/scripts/storyboards and Preflight, upload scanning (ClamAV), CI guardrails and the OpenAPI snapshot. 2026-12-25 v1.0.0: planning baseline (4 PM review rounds, 2 architecture review rounds, the model gateway, scope freeze and a 67-task breakdown) + bilingual static site + Docker deployment support + the Drama Sprite mascot and README; the five earlier planning milestones were never released separately.",
      "keywords": "release changelog v1.2.0 v1.1.0 v1.0.0 2026-12-26 2026-12-25 rate limit 429 cache MinIO oss S3 presigned LLM anthropic gemini provider presets backend production core model gateway RLS storyboard upload scan CI OpenAPI baseline static site Docker deployment mascot milestones scope freeze"
    },
    {
      "title": "Install prerequisites",
      "url": "en/install.html#prerequisites",
      "section": "Install",
      "text": "The 14-service Docker Compose stack (PostgreSQL 18, PgBouncer, RabbitMQ 4-management, Redis, MinIO by default or erikwang2013/oss, ClamAV, api, worker-orch, worker-llm, worker-moderation, worker-audio, worker-render, beat, nginx) and Python 3.12 + uv. Locally, 4 cores and 8 GB RAM or more is recommended; video export and captions need FFmpeg / ffprobe; Node.js + pnpm belongs to the planned frontend workbench (FE1–FE11). nginx publishes ports 8080 and 8090 (S3 upload proxy).",
      "keywords": "install prerequisites dependencies docker postgres python node pnpm uv ffmpeg ffprobe environment minio oss 8090 worker-audio worker-render 14 services"
    },
    {
      "title": "Quick start steps",
      "url": "en/install.html#quickstart",
      "section": "Install",
      "text": "Get the repo at https://github.com/erikwang2013/ai-short-drama → copy deploy/compose/.env.example to .env (CREDENTIAL_ENC_KEY required in production; optional S3_PRESIGN_MODE / S3_UPSTREAM / S3_PORT; .env.example may miss v1.2+ / v1.3.0 keys such as PROVIDER_BASE_URL_ALLOWLIST, FFMPEG_BIN / FFPROBE_BIN / RENDER_FONT_PATH / RENDER_JOB_LEASE_S / RENDER_MAX_SOURCE_DURATION_S, add them per docs/deploy/docker.md; v1.3.1 adds no env vars) → docker compose up -d --build to start the 14-service stack and check /healthz → cd backend && uv sync → uv run alembic upgrade head (single-head chain 0001_baseline → 0002_invite_lookup_fn → 0003_fix_hardening → 0004_prefix_erik → 0005_video_export_captions → 0006_feature_switches, 38 logical tables plus 2 audit partitions, 29 RLS tables, all erik_-prefixed; erik_feature_switch granted SELECT only to app_rls) → uv run python scripts/init_storage.py and scripts/seed_models.py (5 providers / 5 provider_models / 8 routes / 5 prices, including the default ASR mock route). The frontend workbench is still planned.",
      "keywords": "quick start quickstart git clone github compose alembic 0004_prefix_erik 0005_video_export_captions 0006_feature_switches erik_feature_switch erik_ init_storage seed asr_mock 14 services 38 tables 29 RLS frontend"
    },
    {
      "title": "Object storage: MinIO or erikwang2013/oss",
      "url": "en/install.html#storage",
      "section": "Install",
      "text": "MinIO is built in by default; to switch to erikwang2013/oss set S3_ENDPOINT=http://oss:9000, S3_UPSTREAM=oss:9000 and S3_PRESIGN_MODE=put. S3 presigned uploads support post|put and browsers upload through the nginx :8090 proxy (S3_PORT, S3_PUBLIC_ORIGIN=http://localhost:8090); since v1.3.0 the upload purpose also supports video as the source for video export and ASR captions; init_storage.py idempotently creates the bucket and applies an anonymous GetObject policy (--no-public-read disables it).",
      "keywords": "object storage storage MinIO oss S3 presigned presign post put nginx 8090 init_storage bucket purpose video"
    },
    {
      "title": "LLM provider configuration and connectivity probe",
      "url": "en/install.html#providers",
      "section": "Install",
      "text": "Three adapter families: OpenAI-compatible (OpenAI / DeepSeek / Qwen / Zhipu GLM / Moonshot Kimi / Doubao / MiniMax / Baidu ERNIE), Anthropic Claude and Google Gemini. GET /api/v1/admin/provider-presets returns 10 presets; POST/PATCH /api/v1/admin/providers configures base_url / adapter / credential_ref / config; /admin/credentials stores platform keys; POST /admin/providers/{id}/test probes connectivity (since v1.2.1 external base_url hosts can be constrained by PROVIDER_BASE_URL_ALLOWLIST and probes resolve through the adapter registry). Since v1.3.0 admins can configure ASR models and routes with kind=asr, purpose=captions; the seeded default is asr_mock, switchable to asr_openai (OpenAI-compatible /audio/transcriptions, e.g. Whisper).",
      "keywords": "LLM provider presets adapter openai anthropic gemini credentials key probe test config PROVIDER_BASE_URL_ALLOWLIST asr asr_mock asr_openai captions whisper"
    },
    {
      "title": "Environment variables",
      "url": "en/install.html#env",
      "section": "Install",
      "text": "APP_ENV, DATABASE_URL (psycopg3 + PgBouncer 6432), REDIS_URL, RABBITMQ_URL, S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET / S3_PUBLIC_ORIGIN (:8090) / S3_PRESIGN_MODE (post|put) / S3_UPSTREAM / S3_PORT, MEDIA_SIGN_SECRET (≥32 chars, only [A-Za-z0-9._~-]), JWT_SECRET / JWT_ISSUER / JWT_AUDIENCE, TRUSTED_PROXIES, CREDENTIAL_ENC_KEY (base64 32 bytes, required in production), PLATFORM_ADMIN_EMAILS, APP_BASE_URL, PROVIDER_BASE_URL_ALLOWLIST (allowed external base_url hosts, comma-separated exact hosts or .suffix, empty = unrestricted), API_RATE_LIMIT_ENABLED / API_RATE_LIMIT_PER_MINUTE (3000) / RATE_LIMIT_FAIL_CLOSED, CLAMAV_HOST / CLAMAV_PORT / CLAMAV_ENABLED (must be true in production outside dev/test), MODERATION_POLICY_VERSION / MODERATION_BLOCKLIST, MAX_UPLOAD_MB_DEFAULT, MAX_REQUEST_BODY_BYTES, FFMPEG_BIN (ffmpeg) / FFPROBE_BIN (ffprobe) / RENDER_FONT_PATH (bundled Noto CJK font path in the image) / RENDER_JOB_LEASE_S (1900) / RENDER_MAX_SOURCE_DURATION_S (7200); v1.3.1 adds no environment variables and runtime business switches live in the erik_feature_switch table; production validates JWT_SECRET length, CREDENTIAL_ENC_KEY format, MEDIA_SIGN_SECRET and CLAMAV_ENABLED.",
      "keywords": "environment variables env MEDIA_SIGN_SECRET CLAMAV_ENABLED PROVIDER_BASE_URL_ALLOWLIST JWT_SECRET TRUSTED_PROXIES S3_PRESIGN_MODE S3_UPSTREAM S3_PORT API_RATE_LIMIT_ENABLED API_RATE_LIMIT_PER_MINUTE RATE_LIMIT_FAIL_CLOSED FFMPEG_BIN FFPROBE_BIN RENDER_FONT_PATH RENDER_JOB_LEASE_S RENDER_MAX_SOURCE_DURATION_S v1.3.1 no new env"
    },
    {
      "title": "Repository layout",
      "url": "en/install.html#structure",
      "section": "Install",
      "text": "Actual v1.3.1 layout: backend/ (app including core/switches.py runtime business switches, alembic including 0006_feature_switches, scripts including init_storage.py, tests), deploy/compose/ (14 services plus the nginx media gateway :8080 and S3 upload proxy :8090; worker-orchestration / llm / moderation / audio / render), docs/ (including openapi.json and assets diagrams) and site/. frontend/ is planned under FE1–FE11 and not created yet; compose publishes HTTP_PORT (default 8080) and S3_PORT (default 8090) through nginx only and separates edge / app / data networks.",
      "keywords": "directory structure repo backend frontend deploy compose docs api worker ports 8080 8090 14 services worker-audio worker-render 0005_video_export_captions 0006_feature_switches switches.py"
    },
    {
      "title": "Troubleshooting",
      "url": "en/install.html#troubleshooting",
      "section": "Install",
      "text": "Fixes for port conflicts (nginx publishes 8080 / 8090), failed Alembic migrations (psycopg3 single-head chain 0001 → 0002 → 0003_fix_hardening → 0004_prefix_erik → 0005_video_export_captions → 0006_feature_switches, 38 logical tables plus 2 audit partitions), worker queues (worker-orch / worker-llm / worker-moderation / worker-audio / worker-render) and planned media queues, export / caption jobs stuck queued (render.export → worker-render, captions.transcribe → worker-audio; check FFMPEG_BIN / FFPROBE_BIN / RENDER_FONT_PATH and RENDER_JOB_LEASE_S lease recovery), 403 secure_link media responses, init_storage bucket and anonymous-read policy, browser upload 403 SignatureDoesNotMatch or size mismatch, 429 RATE_LIMITED, 503 FEATURE_DISABLED (eight runtime business switches toggled via admin GET/PATCH /api/v1/admin/switches; tenant GET /api/v1/system/switches), worker feature_disabled, failed provider connectivity probes, seed_models counts (5 providers / 5 provider_models / 8 routes / 5 prices including the default asr_mock route), 503 KMS_UNAVAILABLE when CREDENTIAL_ENC_KEY is missing, and production MEDIA_SIGN_SECRET / CLAMAV_ENABLED validation failures.",
      "keywords": "troubleshooting common issues ports migrations 0004_prefix_erik 0005_video_export_captions 0006_feature_switches erik_ worker queue export captions render.export captions.transcribe media 403 minio init_storage upload 429 FEATURE_DISABLED business switches provider asr_mock"
    },
    {
      "title": "Production workflow",
      "url": "en/usage.html#workflow",
      "section": "Usage",
      "text": "The seven-step production loop with delivery status marked: create project and import script, structure confirmation (delivered); asset binding (planned A3–A8); model routing and preview (delivered), keyframes/video/voice (planned G4–G10); Preflight (delivered), continuity and review (planned); render and export (v1.3.0 ships video export from a ready source video; shot-based composition from approved snapshots remains planned R5–R6 / G10); v1.2.1 ships the G1 billing core, v1.3.0 adds speech captions (async ASR) and text overlays, and v1.3.1 adds eight runtime business kill switches (see Runtime Business Switches).",
      "keywords": "usage workflow create project script storyboard assets keyframe video voice review render export video export captions text overlays G1 billing v1.3.0 v1.3.1 business switches"
    },
    {
      "title": "Roles & permissions",
      "url": "en/usage.html#roles",
      "section": "Usage",
      "text": "Six tenant roles: owner, admin, producer, editor, reviewer and viewer; RBAC and entitlements are delivered in v1.1.0 (plan plus tenant.settings whitelist override). Object-level authorization plus tenant RLS (app_rls with FORCE RLS); cross-tenant and soft-deleted resources always 404; audit in the same transaction. Since v1.2.0, /api/v1/* runs a global API rate limit (default 3000 requests/min per IP, stackable with tenant api_rpm) returning 429 RATE_LIMITED + Retry-After; v1.2.1 fixes refresh concurrency CAS, cross-tenant logout and password reset invalidating email-change tokens.",
      "keywords": "roles permissions owner admin producer editor reviewer viewer rbac object-level authz"
    },
    {
      "title": "Billing & budgets",
      "url": "en/usage.html#billing",
      "section": "Usage",
      "text": "v1.2.1 ships the G1 billing core: create_hold / settle_hold / release_hold (erik_credit_hold + erik_credit_ledger), project / episode / shot three-level budgets (over budget → 409 BUDGET_EXCEEDED; force=true needs producer+ and writes audit), daily cap and tenant freeze (TENANT_FROZEN), 80% / 100% alerts, unit-aware estimates and five endpoints (billing/summary, billing/ledger, pricing/estimate, projects/{id}/costs, usage); v1.1.0 consume_direct direct billing remains, with consume idempotency, attempt CAS and NO_PRICE skipping added; the v1.3.1 billing_hold switch blocks only new create_hold calls, leaving settlement and release of existing holds unaffected.",
      "keywords": "billing credits budget hold credit_hold settlement settle release three-level budgets daily cap alerts estimate concurrency quota balance idempotency erik_ G1 billing_hold v1.3.1"
    },
    {
      "title": "Video export and platform presets",
      "url": "en/usage.html#export",
      "section": "Usage",
      "text": "v1.3.0 ships render.export async export (worker-render, -c 1): 20 platform presets (抖音/快手/微信视频号/小红书/B站/西瓜/优酷/腾讯视频/爱奇艺/芒果TV; YouTube, YouTube Shorts, TikTok, Instagram Reels/Feed, Facebook, X/Twitter, Vimeo, LinkedIn, Pinterest); resolutions 1080p/2k/4k/5k/8k, aspect ratios 9:16/16:9/1:1/4:5/4:3/21:9/16:10, fps 1–120, source frame-range start_frame/end_frame trim, fit=cover|contain, video_bitrate_kbps 100–200000; burn_overlays default true burns text overlays; include_ai_label default true (ai_label_text default AI 生成) burns the explicit label, implicit mp4 metadata is always written; endpoints GET /api/v1/render/platforms, GET /api/v1/render/presets, POST /api/v1/episodes/{id}/exports (202, optional Idempotency-Key), GET /api/v1/episodes/{id}/export-jobs, GET /api/v1/render-jobs/{id}, GET /api/v1/render-jobs/{id}/download (302 presigned 600s); error codes RENDER_ENQUEUE_FAILED (503, compensation marks failed), RENDER_NOT_READY (409), VALIDATION_ERROR (422 non-video source), QUOTA_EXCEEDED (409 upload quota), duration_too_long / quota_exceeded (job failures).",
      "keywords": "video export render.export worker-render platform presets 抖音 快手 视频号 小红书 B站 YouTube TikTok 1080p 2k 4k 5k 8k 9:16 16:9 fps frame range cover contain bitrate text overlay burn-in AI label implicit metadata render/platforms render/presets exports render-jobs download RENDER_ENQUEUE_FAILED RENDER_NOT_READY QUOTA_EXCEEDED duration_too_long quota_exceeded"
    },
    {
      "title": "Speech captions and text overlays",
      "url": "en/usage.html#captions",
      "section": "Usage",
      "text": "v1.3.0 flow: upload (purpose=video) → POST /api/v1/episodes/{id}/captions/transcribe (202, {upload_id, language?, replace_existing?}, defaults to replacing AI captions and keeping manual overlays) → GET /api/v1/episodes/{id}/captions/jobs and GET /api/v1/captions/jobs/{task_id} → text overlay CRUD (GET/POST /api/v1/episodes/{id}/text-overlays, PATCH /api/v1/text-overlays/{id} for text/start-end time/style plus normalized x/y 0–1 + 9 anchor drag positioning, DELETE /api/v1/text-overlays/{id}) → burn-in on export. ASR routes via kind=asr, purpose=captions, default seeded asr_mock, switchable to asr_openai (Whisper-compatible); worker-audio consumes captions.transcribe; error codes CAPTION_ENQUEUE_FAILED (503), VALIDATION_ERROR (422), UPLOAD_NOT_READY (409), QUOTA_EXCEEDED (409), duration_too_long / quota_exceeded (worker-side failures).",
      "keywords": "captions ASR speech captions text overlays text-overlays captions transcribe worker-audio captions.transcribe asr_mock asr_openai Whisper purpose=video drag anchor normalized CAPTION_ENQUEUE_FAILED UPLOAD_NOT_READY QUOTA_EXCEEDED duration_too_long quota_exceeded"
    },
    {
      "title": "Backend APIs delivered in v1.3.1",
      "url": "en/usage.html#endpoints",
      "section": "Usage",
      "text": "Auth /api/v1/auth/* and /me; tenants/members/invites/plans; projects, episodes, script structuring and confirmation, scenes/shots/dialogues CRUD (rev + If-Match), storyboard generation and Preflight; upload presign (S3_PRESIGN_MODE=post|put through nginx :8090, purpose supports video) and scanning; model catalog and Provider admin (v1.2.0 adds provider-presets, providers, credentials, test and tenant BYOK, plus global rate limiting 429 RATE_LIMITED + Retry-After); v1.2.1 adds G1 billing and usage: GET /api/v1/billing/summary, GET /api/v1/billing/ledger, GET /api/v1/pricing/estimate?shot_id=&kind=, GET /api/v1/projects/{id}/costs?group_by=episode|shot|day, GET /api/v1/usage; v1.3.0 adds video export (GET /api/v1/render/platforms, GET /api/v1/render/presets, POST /api/v1/episodes/{id}/exports, GET /api/v1/episodes/{id}/export-jobs, GET /api/v1/render-jobs/{id}, GET /api/v1/render-jobs/{id}/download) and speech captions / text overlays (POST /api/v1/episodes/{id}/captions/transcribe, GET /api/v1/episodes/{id}/captions/jobs, GET /api/v1/captions/jobs/{task_id}, /api/v1/episodes/{id}/text-overlays, PATCH /api/v1/text-overlays/{id}, DELETE /api/v1/text-overlays/{id}); v1.3.1 adds runtime business switches: GET /api/v1/admin/switches, PATCH /api/v1/admin/switches/{key} (audit system.switch.update, unknown key 404 SWITCH_NOT_FOUND) and GET /api/v1/system/switches (tenant read-only); 38 logical tables plus 2 audit partitions (29 RLS tables), all erik_-prefixed (including erik_feature_switch); 90 OpenAPI paths, full contract in docs/openapi.json.",
      "keywords": "API endpoints auth tenants projects scripts storyboard shots upload scan model catalog provider-presets credentials test 429 RATE_LIMITED billing summary ledger pricing estimate costs usage video export render/platforms render/presets exports render-jobs captions transcribe text-overlays admin/switches system/switches FEATURE_DISABLED SWITCH_NOT_FOUND business switches erik_feature_switch erik_ openapi v1.3.1 90"
    },
    {
      "title": "API versioning",
      "url": "en/usage.html#api",
      "section": "Usage",
      "text": "All business APIs live under /api/v1; within v1 only backward-compatible additions are allowed and breaking changes open /api/v2. Responses declare X-API-Version, with /healthz, /readyz and /metrics as exceptions; unified error envelope {code,message,request_id,details?}, X-Request-Id, security headers and a 413 body limit, cursor pagination and the docs/openapi.json snapshot. Since v1.2.0, /api/v1/* has a global per-IP sliding-window limit (3000 requests/min, stackable with tenant api_rpm) returning 429 + Retry-After + RATE_LIMITED; v1.2.1 ships structured idempotency (script structuring and similar endpoints accept Idempotency-Key replay; same key with different payload returns 409 IDEMPOTENCY_CONFLICT), with a unified idempotency middleware for other writes landing with G2–G12; v1.3.0 video export (render.export) and caption transcription (captions.transcribe) run as async tasks polled via their job endpoints; Bearer 15 min.",
      "keywords": "API versioning v1 v2 X-API-Version healthz readyz metrics openapi idempotency IDEMPOTENCY_CONFLICT cursor pagination SSE rate limit 429 Retry-After RATE_LIMITED render.export captions.transcribe async tasks"
    },
    {
      "title": "FAQ",
      "url": "en/usage.html#faq",
      "section": "Usage",
      "text": "Can I run this project right now (v1.3.1 backend runs with eight runtime business switches, v1.3.0 video export / speech captions and text overlays, G1 billing core and erik_ table prefix; frontend planned)? Why does an API return 503 FEATURE_DISABLED (one of eight runtime business switches is off; details.switch names the key; admin toggle + tenant read lookup)? What are the output format and resolution (1080p–8k, 7 aspect ratios, 20 platform presets)? How is AI-generated content labelled (export burns in an explicit label by default and always writes implicit metadata)? Why can't clients pick a model? Why does the API return 429 RATE_LIMITED? How can my balance go negative (credit_hold hold/settle/release; billing_hold blocks only new create_hold)? Can a locked shot still be changed? Can moderation be disabled (not switchable)?",
      "keywords": "FAQ questions 503 FEATURE_DISABLED business switches runtime switches download models providers 429 RATE_LIMITED rate limit consistency moderation modes migration credit_hold v1.3.1 v1.3.0 video export platform presets resolution aspect ratio AI label captions"
    },
    {
      "title": "Runtime business switches",
      "url": "en/usage.html#switches",
      "section": "Usage",
      "text": "v1.3.1 adds eight platform-level runtime business kill switches stored in the global erik_feature_switch table (migration 0006_feature_switches, SELECT only to app_rls): registration, tenant_creation, member_invite, file_upload, llm_generation, asr_captions, video_export and billing_hold. Admin GET /api/v1/admin/switches lists state; PATCH /api/v1/admin/switches/{key} takes enabled plus optional reason (up to 200 chars), writes audit system.switch.update, and unknown keys return 404 SWITCH_NOT_FOUND; tenant members GET /api/v1/system/switches (read-only). Disabled covered entry points return 503 FEATURE_DISABLED (details.switch) and worker tasks fail feature_disabled without calling providers / FFmpeg; billing_hold blocks only new create_hold and disabled video_export still allows downloading completed exports; moderation / audit / login / read APIs cannot be switched off, while tenant freeze and Provider / Model / Route enabled remain independent. No new workers or env vars, still 14 Compose services; 38 logical tables plus 2 audit partitions, 29 RLS tables, 90 OpenAPI paths.",
      "keywords": "runtime business switches kill switch FEATURE_DISABLED SWITCH_NOT_FOUND feature_disabled erik_feature_switch 0006_feature_switches registration tenant_creation member_invite file_upload llm_generation asr_captions video_export billing_hold admin/switches system/switches system.switch.update app_rls 38 tables 90 API v1.3.1"
    }
  ]
};
