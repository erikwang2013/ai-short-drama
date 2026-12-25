# 架构评审 · 第二轮（资深架构师视角）

> 状态：B1–B6 与媒体/数据层补充已合入基线文档（`schema.sql` 36 表 + audit_log 月分区 + RLS、`api.md`、`celery-tasks.md`、`plan.md`、`model-gateway.md`）。保留作为评审记录。
>
> 范围：只列第一轮架构评审 + 多模型接入之后仍未覆盖的问题。第一轮的 A1–A5、ADR-0001–0005 与 `model-gateway.md` 不再重复。
> 结论：语言/框架选型**不需要再动**；需要补的是 5 个数据/一致性细节（attempt 记账、陈旧结果、hold 差额、并发配额真相源、PgBouncer 配置）和媒体派生/网关实现定型。总计约 2–3 人天，W1 前定完，不额外加周。

## 1. P0 架构修正（写代码前必须定，改动小但影响正确性）

| # | 现状 | 问题 | 建议 |
|---|---|---|---|
| B1 | 一个 `generation_task` 一行记一次调用；fallback / 重试会覆盖 `provider`/`model`/`cost_amount` | fallback 尝试 2 个候选、重试 3 次时，每次的供应商成本、耗时、provider_job_id、错误无法分别追踪；对账/毛利/排障失真 | 新增 **`generation_attempt`**（task_id + attempt_no 唯一，provider_model_id、provider_job_id、next_poll_at、deadline_at、cost_amount、duration_ms、error_code、raw_key）；`generation_task` 只留逻辑作业与汇总（最终 provider/model、总成本、hold 结算）；`poll_jobs` / `finalize` 按 attempt 的 `provider_job_id` 走 |
| B2 | 镜头编辑有 `rev` 乐观锁、任务有输入快照，但没有「结果回来时镜头已被改」的处理 | 用户改了镜头/重新绑定资产后，旧任务完成会把按旧输入生成的版本设为 `current_version` 并推进状态 | 任务快照记 `shot_rev`；`finalize` 时若 `shot.rev != 快照.rev` 或 `shot.locked`：输出仍存为 `shot_version` 但标 `stale=true`，**不更新 current_version、不推进状态**，通知用户；否则正常推进 |
| B3 | `credit_hold` 按估费预扣，但 LLM token / 视频时长取整可能使实际成本 > hold | 差额怎么记没定义：若按 hold 封顶结算 → 漏扣；若直接失败 → 已产生成本不记账 | 规则写死：**settle 以实际为准**，差额从 available 扣；允许本任务把余额扣到负值（仅限 hold 差额部分），随后阻断新任务并告警；ledger 记实际 consume，审计留痕 |
| B4 | 租户并发配额用 Redis 信号量 | Redis 重启/主从切换丢信号量 → 超并发或永久占位；与 `one_active` 的 DB 约束口径不一致 | **并发配额以 DB 为真相源**：创建任务事务内按租户 `count(generation_task where status in ('queued','running'))` + advisory lock 校验；Redis 只做限流和缓存，不承载配额 |
| B5 | PgBouncer transaction pool + asyncpg | asyncpg 默认缓存服务端 prepared statement，transaction 模式下换后端连接会报 prepared statement 已存在 / 失效 | 部署配置写明：asyncpg `statement_cache_size=0`（或 PgBouncer ≥1.21 开 `max_prepared_statements`）；`SET LOCAL app.tenant_id` 严格在事务内执行；连接池只做 transaction 模式 |
| B6 | 媒体网关只写了「nginx secure_link 或 auth_request」 | 未定型：`auth_request` 每请求回源 API，媒体流量会打 API；上传经网关的 Host/签名细节未定 | 定型：**nginx `secure_link`（无状态 HMAC，token 绑定 key + 过期 + 方法）** + internal redirect 到 MinIO；上传走同域 nginx 代理（presign 的 Host 用对外域名）；不采用每请求 `auth_request` |

## 2. 媒体链路与性能（设计现在定，实现可随 W4/W6）

- **派生媒体（derivatives）**：`asset_version.derivatives` 与 `shot_version.outputs` 增加 `thumb / poster / preview`。
  - 图片：上传/生成后出缩略图（列表/分镜网格用），参考图按目标模型能力预缩放。
  - 视频：finalize 时 ffprobe 探测；转一份 **H.264/AAC 预览 mp4 + 封面帧**（供应商输出编码不保证浏览器可播，HEVC 在部分浏览器放不了）；成片渲染只读原片。
  - 派生在 worker 里生成（低优先级队列），失败不阻塞主状态机。
- **`providers.poll_jobs` 扩展性**：单批不要串行 HTTP（50 个 × 3s 会超过 10s 周期）。用 asyncio + httpx 并发池（时间预算 ≤5s），按 `next_poll_at` 分批 + `FOR UPDATE SKIP LOCKED` 抢占；并发作业 > 200 时拆独立 poller 容器或优先接入 provider webhook（回调端点验签）。
- **渲染并行拓扑（Phase 2）**：`render.normalize_shot` 按镜头 fan-out（状态记在 `render_job.stages`），全部完成后 `render.concat`；MVP 单任务顺序跑，但中间产物已落盘，后续改并行不动模型。
- **缓存复用键**：`input_hash` 已含模型；派生媒体不参与缓存键。

## 3. 数据层与运维细节

- **分区**：`audit_log` 按月 RANGE 分区（主键改 `(id, created_at)`，分区键必须在 PK 内）；`generation_task` 量级大后同法。MVP 至少把 `audit_log` 分区写进迁移，避免一年后迁移痛苦。
- **任务入参只传 ID**：Celery 消息只带 `task_id` / `attempt_id`，worker 读 DB —— 已做对，保持（避免消息 schema 漂移）。
- **优雅停机**：worker `acks_late` + RabbitMQ requeue；两段式作业已持久化 `provider_job_id`，重启后 `poll_jobs` 能接上；部署设 terminationGracePeriod，beat 单实例加锁。
- **备份一致性**：PG PITR 与 MinIO 备份时间点不一致 → 恢复后跑 `storage.reconcile`（DB 有 key 无对象 / 对象无 DB 记录清单），顺序写进 runbook。
- **KMS 密钥轮换**：`provider_credential` 增加 `key_version`，轮换时后台批量重加密，旧版本保留到重加密完成。
- **API 层**：返回 `orjson`；httpx 统一超时与连接池（API async / worker sync）；OpenAPI 生成 TS client 已在 ADR-0004。

## 4. 选型确认（保持）

Python 3.12+ / FastAPI / Pydantic v2 / SQLAlchemy 2 / Alembic / uv、PG18+UUIDv7、Celery + RabbitMQ、Redis（缓存/限流/SSE/锁）、MinIO + 媒体网关、Vue3+TS+Vite+TanStack Query、OTel+Prometheus+Sentry —— **都不变**。补充具体库：`orjson`、`httpx`、`structlog`、`Testcontainers`（测试用真 PG/RabbitMQ/Redis/MinIO）、`jellyfin-ffmpeg` 固定 digest 镜像。

## 5. 现在不要做

outbox 事件表（SSE 已有 REST 兜底，Webhook 上线前再说）、读副本/分库、独立 poller 微服务、渲染调度框架、消息 schema 版本化、CDN、多区域部署。

## 6. 若合入的增量

### 6.1 DDL

```sql
-- B1 每次 provider 调用单独记账（重试 / fallback 可追踪）
create table generation_attempt (
  id                uuid primary key default uuidv7(),
  tenant_id         uuid not null references tenant(id) on delete cascade,
  task_id           uuid not null references generation_task(id) on delete cascade,
  attempt_no        integer not null,
  provider_model_id uuid not null references provider_model(id),
  provider_job_id   text,
  next_poll_at      timestamptz,
  deadline_at       timestamptz,
  status            text not null default 'running'
                    check (status in ('running','succeeded','failed','canceled')),
  cost_amount       numeric(18,6) not null default 0,
  cost_credits      numeric(14,2) not null default 0,
  duration_ms       integer,
  error_code        text,
  error             text,
  request_meta      jsonb not null default '{}',
  provider_raw_key  text,
  started_at        timestamptz,
  finished_at       timestamptz,
  created_at        timestamptz not null default now(),
  unique (task_id, attempt_no)
);
create index generation_attempt_poll_idx on generation_attempt (next_poll_at)
  where status = 'running' and provider_job_id is not null;
create unique index generation_attempt_job_uq
  on generation_attempt (provider_job_id) where provider_job_id is not null;

-- B2 陈旧结果：不覆盖 current_version
alter table shot_version add column stale boolean not null default false;

-- B6/§2 派生媒体
alter table asset_version add column derivatives jsonb not null default '{}';
-- shot_version.outputs 增加 thumb / poster / preview 键

-- §3 KMS 密钥版本
alter table provider_credential add column key_version integer not null default 1;

-- 说明：
-- * generation_task 的 provider_job_id/next_poll_at/deadline_at 迁到 generation_attempt，
--   task 保留最终 provider/model 与汇总 cost_amount/cost_credits/current_attempt_no
-- * audit_log 按月分区：PRIMARY KEY (id, created_at) + PARTITION BY RANGE (created_at)
```

### 6.2 排期

- B1–B6 约 2–3 人天：B1/B2 进 W4（任务与版本）、B3/B4 进 W5（账本）、B5 进 W1（compose/部署配置）、B6 进 W3（媒体网关）；派生媒体字段 W3 加、生成 W4/W6；分区进 W1 迁移。W10 buffer 仍够。

### 6.3 验收清单补充

- [ ] fallback/重试各候选的 cost、耗时、错误分别可在 `generation_attempt` 查到，任务汇总 = attempts 之和
- [ ] 生成期间修改镜头：结果落版本但 `stale=true`，不覆盖当前版本、不推进状态、通知用户
- [ ] 实际成本 > hold 时差额正确扣减，余额可为负并触发阻断告警
- [ ] Redis 重启后租户并发数仍由 DB 约束，不超并发、不永久占位
- [ ] PgBouncer transaction 模式下 asyncpg 压测无 prepared statement 报错
- [ ] 媒体 token 绑定 key + 过期 + 方法，换 key/改方法均 403；上传经网关成功、MinIO 不可直连
- [ ] 视频 finalize 产出 H.264 预览 + poster，浏览器可播；缩略图用于分镜表/资产库
