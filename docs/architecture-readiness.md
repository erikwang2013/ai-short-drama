# 架构就绪清单（第三轮评审结论：不重新设计）

> 状态：实现约定、PoC、扩容阈值与架构护栏已合入 `plan.md` / `celery-tasks.md` / `docs/adr/0004`。保留作为评审记录。
>
> 日期：2026-12-25
> 结论：**架构、功能设计、开发语言与技术选型都不需要再改。** 前两轮架构评审（A1–A5、B1–B6）、模型网关与范围冻结已经把关键决策定完；现在继续"重新设计"只会制造返工。本文只列 **W1 必须落地的实现级决定**、**先做的 PoC**、**扩容阈值（什么时候才需要改架构）** 与 **架构护栏**。

## 1. 为什么不再改

- 模块化单体 + 显式状态机 + Celery/RabbitMQ：匹配 30 镜头单集规模，拆微服务/工作流引擎没有收益。
- PG18 + RLS + `tenant_id` 双保险、`credit_hold`、`generation_attempt`、快照：一致性/资损问题已闭环。
- 两段式 provider 任务 + 模型网关（provider/provider_model/route/price/credential）：多模型与 fallback 已可配置。
- 媒体网关 + 派生媒体：私有化可达与浏览器可播已考虑。
- 语言/框架（Python+FastAPI+SQLAlchemy 2 / Vue3+TS+TanStack Query）选型冻结，无性能或生态理由更换。

## 2. W1 必须落地的实现级决定（默认建议）

| 项 | 默认决定（W1 直接采用，除非发现问题） |
|---|---|
| 仓库结构 | `backend/app/{main.py, core/, modules/<m>/{router,service,models,schemas}, providers/{base,registry,adapters}, workers/{celery_app,tasks}}`；`backend/{tests,alembic}`；`frontend/src/{views,components,api,stores,composables,i18n}`；`deploy/{compose,nginx}`；`docs/adr` |
| 依赖与工具 | 后端 uv + pyproject、ruff、mypy、pytest；前端 pnpm + vite + eslint；pre-commit；`orjson`、`httpx`、`structlog`、`Testcontainers` |
| 配置与权益 | pydantic-settings；`PlanFeatures`/`PlanLimits` 用 Pydantic 模型校验写入；`entitlements.resolve(tenant)` 统一读（Redis 短缓存 + 版本号失效） |
| Entitlements / 路由解析 | 只在 service 层解析一次，结果写任务快照；router/worker 不各自解释 JSONB |
| DB 约定 | 所有租户表带 `tenant_id` + RLS；统一 `with_tenant(tenant_id)` 上下文（`SET LOCAL`）；迁移一 PR 一版，autogenerate 必须人工审阅；`statement_timeout` |
| 任务约定 | Celery task 只做薄封装（参数只有 id）；业务逻辑在 service；每次 provider 调用建 `generation_attempt`；`claim_task` CAS |
| API 约定 | 统一错误体 `{code, message, request_id}`、cursor 分页、`X-Request-Id`、Idempotency middleware；OpenAPI 导出进 CI 并生成 TS client |
| 前端 | 组件库 W1 定死一个（默认 Naive UI）；TanStack Query 管服务器状态；SSE 客户端（ticket 重连 + 事件 id 去重 + REST 兜底）；`runtime config.js` 支持私有化配置 |
| 测试分层 | 单元（状态机/规则）→ 集成（Testcontainers：PG/RabbitMQ/Redis/MinIO）→ 安全套件（跨租户/RLS/限流/幂等/预扣并发）→ provider 契约（录制 fixture + mock adapter）→ E2E 冒烟（登录→分镜→mock 生成→审片→导出） |

## 3. W1 头两天的 PoC（各 0.5–1 天，失败则走备选）

| PoC | 验收 | 备选 |
|---|---|---|
| PG18 + PgBouncer + asyncpg | `uuidv7()`；`audit_log` 分区表上的 RLS 生效；GIN / 部分唯一索引 / `SKIP LOCKED` 正常；transaction pool 下 asyncpg `statement_cache_size=0` 压测无 prepared statement 报错 | 降级 PG17：应用层生成 UUIDv7/ULID |
| nginx 媒体网关 | `secure_link` 调 key+exp+method 通过、篡改 403；internal redirect 到 MinIO；presigned POST 经同域代理上传成功；Range 拖动视频 | 临时 API 流式代理（仅作 PoC 回退，不用于生产） |
| Celery + RabbitMQ 两段式 | `acks_late` 断 worker 后任务重投；`poll_jobs` 用 `SKIP LOCKED` 并发轮询且 `next_poll_at` 生效；beat 单实例锁；SSE ticket 重连 | 独立 poller 容器 + provider webhook |
| 迁移与 RLS 上下文 | 迁移建策略/函数；异常回滚后下个请求无 `app.tenant_id` 残留 | 强制每请求 `SET LOCAL` + 连接池重置 |

## 4. 扩容阈值（到这些点才需要改架构）

| 指标 | 阈值（触发演进） | 动作 |
|---|---|---|
| 并发异步 provider 作业 | > 200 或 poll 延迟 > 30s | 独立 poller 容器；优先接 provider webhook |
| 单集镜头数 / 渲染时长 | > 80 镜头 或单次渲染 > 10 min | `render.normalize_shot` 按镜头并行 fan-out（`render_job.stages`） |
| `generation_attempt` / `generation_task` 体量 | 单表 > 5000 万行或查询变慢 | 按月分区 + 归档（同 audit_log） |
| API p95 | > 300ms（读报表类） | 报表/成本看板走只读副本 |
| SSE 长连接 | 单 API 实例 > 2k 连接 | 独立 SSE 网关 / Redis Streams 重放 |
| 供应商数量 / 路由复杂度 | 多区域、多租户私有端点成为主诉求 | 仅此时把模型网关拆独立服务（保持接口不变） |
| 外部集成 / Webhook | 需要对外可靠投递 | 引入 outbox 表 |
| 租户与数据量 | 单库备份/恢复窗口不可接受 | 按租户分库/分 schema（最后手段） |

**原则：先加 worker/加队列、再分区/读副本、最后才拆服务。**

## 5. 架构护栏（fitness functions，进 CI）

- `import-linter`：模块边界（禁止跨模块 import models / 直接写对方表）；无循环依赖；`providers/` 不 import modules；`modules/` 不 import provider SDK。
- schema 校验：所有带 `tenant_id` 的表必须有 RLS enable + policy（测试扫描 `pg_class`/`pg_policy`）；所有 `generation_task` 相关表有幂等唯一约束。
- API 契约：OpenAPI 变更需显式确认；生成的 TS client 与后端 diff 为空。
- 安全套件（PR 必跑 + 夜间全量，见 `celery-tasks.md` 测试门禁）。
- 迁移检查：Alembic 单头、可 upgrade/downgrade；迁移在含 RLS 的测试库跑通。
- 发布：compose 一键起；`docker compose config` 无明文密钥；镜像非 root。

## 6. 遗留风险与观察点

- PG18 可用性（PoC 1）、nginx 媒体网关配置（PoC 2）、RabbitMQ 运维（PoC 3）——W1 第一天验证。
- 供应商能力差异（时长/画幅/参考图）——adapter `capabilities` + 契约测试兜底。
- 合规口径（`plan.md` §10）与种子客户试点是产品侧最大不确定项，不动架构。
