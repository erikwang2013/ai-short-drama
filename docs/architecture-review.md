# 架构评审（资深架构师视角）

> 状态：A1–A5 与工程化约束已合入基线文档，并落为 `docs/adr/0001–0005`。保留作为评审记录。
>
> 评审对象：`docs/plan.md`、`schema.sql`、`api.md`、`celery-tasks.md`、`mode-config.md`。
> 结论：**语言与框架选型不用重选**（Python/FastAPI/PostgreSQL/Vue3 是对的），需要重新设计的是 5 个架构决策 + 一批工程化补强。这些决定应在 W1 写代码前定下（写代码后改成本翻倍），总增量约 3–5 人天，可吃进 W10 buffer。

## 1. 需要重新设计的（架构级，P0）

| # | 现状 | 问题 | 建议 |
|---|---|---|---|
| A1 | `video.generate` 在一个 Celery 任务里 submit → 轮询 25 分钟 | worker 并发槽被 sleep 占死（4 并发 = 同时只能跑 4 条视频）；崩溃/发版丢进度；无法取消/超时控制 | **两段式模型**：`video.submit`（快，拿 `provider_job_id` 落库）→ `poll_provider_jobs`（每 5–10s 扫 `next_poll_at <= now()` 的轻量任务）→ `video.finalize`（下载、审核、写版本）。支持 webhook 的供应商走回调端点（验签）优先。图片/TTS 单次 <60s 可保持同步调用。`ProviderAdapter` 接口改为 `submit/poll/fetch`（同步类内部封装成立即完成） |
| A2 | Celery broker 用 Redis（同时做缓存/限流/pubsub/锁） | Redis 一旦 `allkeys-lru` 淘汰 key 会**静默丢任务**；AOF 关闭丢队列；acks_late 下长任务受 `visibility_timeout` 重复投递陷阱 | **broker 换 RabbitMQ**（compose 多一个服务，成本低，现在换最省）；Redis 专职缓存/限流/SSE pubsub/信号量/锁。若坚持 Redis：独立实例 + `noeviction` + AOF + `visibility_timeout` > 最长任务 |
| A3 | 预签名 URL 直连 MinIO | 私有化/内网部署时浏览器到不了 MinIO；MinIO 暴露公网扩大攻击面；URL 泄漏即下载 | **媒体网关**：对外统一 `/media/{key}`（API 签发短时 HMAC/JWT token 或 nginx `secure_link`/`auth_request` 内部代理到 MinIO），支持 Range（视频拖动）、下载审计；MinIO 只在内网两个应用里访问 |
| A4 | 31 张表主键 `gen_random_uuid()`（UUIDv4）；`cost_amount numeric(14,2)` | 随机 UUID 让高写入表（`generation_task`/`audit_log`/`credit_ledger`）B-tree 页分裂、索引膨胀；供应商成本按 token/秒计价，2 位小数精度不够；单价是代码常量，估费/预扣/对账会漂 | 主键改 **UUIDv7**（PG18 原生 `uuidv7()` 或应用生成）；`cost_amount numeric(18,6)`；新增 **`model_price`** 表（provider/model/kind/unit/unit_price/credit_rate/currency/effective_from），估费、hold、对账、毛利全部读它 |
| A5 | `character_ids` 等 `uuid[]` + 应用校验；同一镜头可并发建多个任务 | 引用查询（删资产/换版 affected_shots）全表扫；同一镜头 keyframe 被重复点击/批量+单镜头同时触发 → 两个任务写版本、重复扣费、状态乱跳 | ① 数组列加 **GIN 索引**（或 Phase 2 改 join 表）；② 加**部分唯一索引** `generation_task (shot_id, kind) where status in ('queued','running')`；③ 版本号生成（`shot_version`/`asset_version`）在行锁内取号 |

### 其他要写进架构约束的

- **大对象不进 PG**：`generation_task.output` 只存摘要 + storage_key；provider 原始响应、`moderation_record.raw` 落 MinIO（可设 TTL），DB 只留判定结果。
- **RLS 连接三分**：app 角色（非 owner、RLS 生效、事务内 `SET LOCAL app.tenant_id`，API 与 worker 共用）、platform 角色（BYPASSRLS，只给 `/admin/*` 与 break-glass，独立审计）、migration 角色。规定每请求/每任务单事务；PgBouncer 用 transaction pool；RLS policy/函数写进 Alembic 迁移。
- **通知先落库再投递**：`notification` 落库后入队 `notifications.send_email`，按 id 幂等；SSE 只是「尽力推送」，丢失由客户端重连 + REST 拉快照兜底（事件带递增 id 去重）。
- **Preflight 单一校验器**：`validate_episode(episode, action)` 一个函数同时服务 `POST /preflight`、generate、render、batch-rerun，避免校验逻辑四处漂移。
- **流程策略集中**：`flow_policy.py` 统一读 `plan.features` + `tenant.settings`，输出「是否停等人工 / 是否 auto_advance / 审批级数」，router 与 task 都只调它。

## 2. 功能设计的架构级调整

- **Provider 能力声明**：每个 adapter 暴露 capability（支持的时长/画幅/参考图数量/是否 webhook/成本单位），路由前校验参数；入参/出参媒体统一归一（图片尺寸格式、视频编码容器、音频采样率 48k）。
- **渲染分阶段**：`normalize_shots`（逐镜头统一分辨率/帧率/编码，可缓存复用）→ `concat` → `mix_audio`（loudnorm）→ `subtitles` → `label`（水印+元数据）→ `upload`。中间产物落 MinIO，支持断点续跑、局部重渲染；`render_job` 记录 `ffmpeg_version`/字体/模板版本，保证可复现。
- **版本号分配**：`shot_version`/`asset_version` 在 `SELECT ... FOR UPDATE` 锁父行后 `version_no = max + 1`，同时更新 `current_version_id`。
- **状态一致性**：episode.status 由 service 规则统一维护（或读时计算），不要在多处任务里散写。
- **可观测性**：request_id 从 HTTP → 写入 task → worker 日志全链路透传（Celery headers）；OpenTelemetry（FastAPI/SQLAlchemy/Celery/httpx）+ Prometheus 指标（队列深度、任务时长/失败率、provider 延迟与错误率、hold/consume、SSE 连接数）+ Sentry。MVP 至少：structlog JSON + trace id + 关键指标 + 告警。
- **仓库结构**：monorepo：`backend/`（api、workers、providers、modules 同一 Python 包，两个入口）、`frontend/`、`deploy/`、`docs/adr/`；用 import-linter 强制模块边界（禁止跨模块 import models/表直接写）。

## 3. 开发语言与技术选型确认

| 层 | 现状 | 结论 | 具体建议 |
|---|---|---|---|
| 后端语言 | Python + FastAPI | **保持**（AI 生态、FFmpeg 胶水、团队速度，性能不是瓶颈） | Python 3.12+，uv 管依赖，ruff + mypy，Pydantic v2，SQLAlchemy 2（API 用 async + asyncpg，worker 用 sync 同一套 models），Alembic |
| 前端 | Vue3 + TS + Pinia | **保持 + 增补** | Vite、Vue Router；**服务器状态用 TanStack Query（vue-query）**，Pinia 只管会话/UI；组件库定一个（Naive UI 或 Element Plus，B 端表格型优先）；**OpenAPI 生成 TS client**（orval / openapi-typescript）防手写类型漂移；vue-i18n 从第一天接；分镜表虚拟滚动 |
| 数据库 | PostgreSQL 16+ | **保持 + 升级** | PG 17/18 + `uuidv7()`；GIN 索引；大表（audit_log/generation_task）预留按月分区 |
| 任务队列 | Celery + Redis broker | **改 broker** | Celery + RabbitMQ；worker 按队列分容器（已有）；beat 单实例（leader 锁）；不用 canvas/chord，DB 状态机驱动 |
| 模型网关 | ProviderAdapter 同步 | **改两段式** | submit/poll/fetch + 可选 webhook；`model_price` 表；原始报文进对象存储 |
| 对象存储 | MinIO + 预签名 | **改访问链路** | 加媒体网关；私有桶；生命周期规则；备份用 restic/版本化 |
| 实时 | SSE + Redis pub/sub | 保持 | 每个 API 实例一条 Redis 订阅 + 本地 fan-out（不要每连接一个订阅）；事件 id + REST 兜底 |
| 部署 | Docker Compose | 保持 | 网络分段（edge/app/data）、nginx/Caddy TLS、worker 分池与资源限额；PG 用 pgBackRest/WAL-G 做 PITR；后续 K8s 只换编排层 |
| 配置/密钥 | env | 保持 + 补 | pydantic-settings；compose 用 SOPS/age 管密钥；provider key 可轮换 |

## 4. 不要改（避免过度设计）

保持模块化单体，不上微服务、不上 K8s、不上 Kafka/ES/向量库/GraphQL、不引 LangChain 等 agent 框架（httpx + 结构化输出 + Pydantic 校验即可）、不自研任务队列/工作流引擎、不拆读写库/分库分表。新选型只允许：RabbitMQ、媒体网关（n/a 或自写小中间层）、TanStack Query、OpenAPI codegen、OTel/Prometheus。

## 5. 建议的决策顺序（W1 前写成 ADR）

1. ADR-001 进程与队列：Celery + RabbitMQ + 两段式 provider 任务模型（影响 celery-tasks、ProviderAdapter、`generation_task` 字段）
2. ADR-002 存储与媒体访问：媒体网关 + 大对象不进 PG
3. ADR-003 数据层：PG18 + UUIDv7 + GIN + 单镜头单活跃任务唯一约束 + `model_price`
4. ADR-004 前端工程：Vue Query + 组件库 + OpenAPI codegen
5. ADR-005 可观测性与部署拓扑

## 6. 对现有文档的增量（若合入）

### 6.1 DDL 片段

```sql
-- A1 两段式：provider 作业号 / 下次轮询 / 截止时间
alter table generation_task
  add column provider_job_id text,
  add column next_poll_at timestamptz,
  add column deadline_at timestamptz;
create index generation_task_poll_idx on generation_task (next_poll_at)
  where status = 'running' and provider_job_id is not null;

-- A5 同一镜头同一阶段只允许一个活跃任务
create unique index generation_task_one_active_uq
  on generation_task (shot_id, kind)
  where status in ('queued','running') and shot_id is not null;

-- A5 数组引用 GIN 索引
create index shot_character_ids_gin on shot using gin (character_ids);
create index shot_prop_ids_gin on shot using gin (prop_ids);
create index shot_costume_ids_gin on shot using gin (costume_ids);
create index shot_ref_image_ids_gin on shot using gin (ref_image_ids);

-- A4 模型单价（估费 / 预扣 / 对账 / 毛利共用）
create table model_price (
  id             uuid primary key default gen_random_uuid(),
  provider       text not null,
  model          text not null,
  kind           text not null check (kind in ('llm','keyframe','video','tts')),
  unit           text not null,             -- request / second / 1k_tokens / image
  unit_price     numeric(18,6) not null,    -- 供应商成本
  credit_rate    numeric(18,6) not null,    -- 1 单位成本 = 多少 credits
  currency       text not null default 'CNY',
  effective_from timestamptz not null default now(),
  created_at     timestamptz not null default now()
);

-- A4 成本精度
alter table generation_task alter column cost_amount type numeric(18,6);

-- 渲染可复现元数据
alter table render_job add column render_meta jsonb not null default '{}'; -- ffmpeg_version/字体/模板版本
```

### 6.2 Celery 任务增量（A1）

- 替换 `video.generate` 为：
  - `video.submit(shot_id, task_id)` — 调 adapter.submit，写 `provider_job_id`/`next_poll_at`/`deadline_at`
  - `providers.poll_jobs` — beat 每 5–10s 扫 `next_poll_at <= now()`，轻量轮询；有结果入队 `video.finalize`
  - `video.finalize(shot_id, task_id)` — 下载、审核、写 shot_version、结算 hold、publish
- 取消：`POST /tasks/{id}/cancel` 置 canceled，poll 任务检查并按 adapter 能力尝试 provider 取消
- reaper 增加 `deadline_at < now()` 的 job → failed(transient) / 释放 hold

### 6.3 部署增量

- compose 服务：`rabbitmq`、`media-gateway`（nginx 或 API 路由）；网络分段 edge / app / data；MinIO 不对宿主机映射公网端口
- 观测：`otel-collector`（可选）+ Prometheus + Sentry；日志 JSON 带 request_id/trace_id

### 6.4 文档影响

- `plan.md` §2/§3/§4/§6；`celery-tasks.md` 队列/任务/Beat；`api.md` 媒体 URL 与 provider 字段；`schema.sql` 上述 DDL；新增 `docs/adr/` 目录。
