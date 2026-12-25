# AI 短剧生产系统 MVP Implementation Plan（总纲）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement each sub-plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 10 周交付 AI 短剧生产系统 MVP：剧本结构化 → 分镜表 → 资产绑定 → 关键帧/视频/配音生成 → 审片 → 合成导出，含计费预扣、模型网关、审核/授权/安全基线。

**Architecture:** 模块化单体（FastAPI + 同步 SQLAlchemy 2 / psycopg3，API 与 Celery 共用同一 service 层；FastAPI 同步路由由线程池执行，仅 SSE 用流式响应）+ Celery/RabbitMQ 两段式 provider 任务 + PostgreSQL 18（`uuidv7()`、RLS、审计月分区）+ MinIO + nginx 媒体网关 + Vue3 工作台（分镜表为主皮肤）。

> 实现决定（对架构文档的细化）：服务层统一 **sync SQLAlchemy + psycopg3**，避免 async/sync 两份 service；PgBouncer transaction pool 下 `prepare_threshold=None` 关闭服务端 prepared statements（对应文档里的 `statement_cache_size=0`）。PoC 从 asyncpg 改为 psycopg3，验证目标不变（PgBouncer + `SET LOCAL` + RLS）。

**Tech Stack:** Python 3.12 / FastAPI / Pydantic v2 / SQLAlchemy 2 (sync) / psycopg3 / Alembic / uv / ruff / mypy / pytest / Testcontainers / Celery / RabbitMQ / Redis / PostgreSQL 18 / MinIO / nginx / FFmpeg（固定 digest 镜像）/ Vue 3 + TypeScript + Vite + Pinia + TanStack Query + Naive UI / OpenAPI → TS client / OTel + Prometheus + Sentry。

**Spec:** `docs/plan.md`、`docs/schema.sql`、`docs/api.md`、`docs/celery-tasks.md`、`docs/mode-config.md`、`docs/model-gateway.md`、`docs/adr/0001–0005`、`docs/architecture-readiness.md`、`docs/scope-freeze.md`

## Global Constraints

- 数据库：PostgreSQL 18+；业务表主键 `uuid default uuidv7()`；时间 `timestamptz`；状态用 `text + CHECK`；删除用 `deleted_at`（列表/按 ID/引用一律当不存在 → 404，仅 `/trash` 与 `restore` 例外）。
- 多租户：`tenant_id` 只来自认证上下文；每张带 `tenant_id` 的表必须 `ENABLE ROW LEVEL SECURITY` + policy（`tenant_id = app_tenant_id()`）；每个事务 `SET LOCAL app.tenant_id`；跨租户一律 404；对象级授权（项目成员/角色）在 service 层校验。
- 金额：供应商成本 `numeric(18,6)`、credits `numeric(14,2)`；价格只由服务端从 `model_price` 读取；入队前写 `credit_hold`（校验 available = balance − held − 预算已占）；成功同事务 settle + 写 `credit_ledger(consume)`（`(task_id) where kind='consume'` 唯一）；实际 > hold 时差额从 available 扣，余额可为负并阻断后续任务；失败/取消/审核拦截/缓存命中释放 hold。
- 状态机：只能经 `transition_shot(shot_id, expect, to, **fields)` 的 CAS `UPDATE … WHERE status = ANY(:expect)` 流转；同镜头同阶段只允许一个活跃任务（`generation_task_one_active_uq`）；版本号在父行 `SELECT … FOR UPDATE` 锁内取号。
- 快照与陈旧结果：任务创建冻结 `input_snapshot`（prompt/参考图 asset_version ids/候选链/取定单价/`shot_rev`）；`render_job.shot_versions` 冻结渲染版本；完成时 `shot.rev` 已变或 `shot.locked` → `shot_version.stale=true`，不更新 `current_version_id`、不推进状态，仍按成功结算并通知。
- 调用记账：每次重试/fallback 的 provider 调用各写一行 `generation_attempt`；`generation_task` 只留逻辑作业与汇总（最终 provider/model、cost 汇总、`current_attempt_no`）；`poll_jobs`/`finalize` 按 attempt 走。
- 模型网关：`provider → provider_model → model_route（tenant? × kind × purpose × priority）→ model_price（effective_from）`；客户端不能指定 provider/model；params 先过 `params_schema` 白名单（未知参数 422）+ `capabilities` 校验；fallback 仅 `transient`/熔断（≤2 次），`content`/`moderation_blocked`/`invalid` 不 fallback。
- 审核与标识：输入（剧本/分镜/参考图/prompt）与输出（关键帧/视频/配音/成片）都写 `moderation_record`；blocked → 任务 failed `moderation_blocked` + 人工复核；成片强制显式水印 + 隐式元数据；独立生成产物写隐式元数据（工具、task/attempt id、内容编号）；真人肖像/声音克隆必须 `asset_consent` valid。
- 媒体：所有媒体 URL 为 `/media/{key}?t=...`（nginx `secure_link` HMAC，绑定 key + exp + method，TTL ≤ 600s，支持 Range）；MinIO 仅内网；大对象不进 PG（原始报文、`moderation_record.raw_key`）；派生媒体 `thumb/poster/preview`（H.264/AAC）由 `media.derive` 异步生成，不阻塞状态机。
- 异步：Celery broker = RabbitMQ；Redis 只做缓存/限流/SSE pubsub/锁；序列化仅 JSON（禁 pickle）；task 参数只有 id；入口 `with_tenant` + `claim_task` CAS；两段式视频 `video.submit → providers.poll_jobs → video.finalize`，worker 不 sleep 等长任务；并发配额以 DB 计数 + advisory lock 为准。
- API：**所有业务接口挂在 `/api/v1` 前缀下**（任务清单中的相对路径都相对 `/api/v1`）；`v1` 内只做兼容增量，破坏性变更开 `/api/v2`，响应头 `X-API-Version: v1`；`/healthz`、`/readyz`、`/metrics` 不带版本前缀；统一错误体 `{code, message, request_id, details?}`；cursor 分页 `{items, next_cursor}`；`X-Request-Id`；生成类 POST 支持 `Idempotency-Key`（同 key 不同 payload → 409 `IDEMPOTENCY_CONFLICT`，存 `idempotency_hash`）；Pydantic 白名单（`status`/`current_version_id`/`tenant_id`/`created_by` 客户端不可写）；软删/跨租户 404；限流 429 + `Retry-After`。
- 安全：密码 Argon2id；JWT 15min + refresh 轮换/重用检测 + `auth_version` 即时失效 + 校验 `alg/iss/aud/exp/kid`；token 只存哈希、单次、≥256-bit、按 IP 限流；改邮箱双验证（`pending_email` + `change_email` token + 旧邮箱通知）；所有变更写 `audit_log`（同事务）；SSE/notification/audit 只放实体 id 与状态（无签名 URL/token/PII）；真实 IP 只信 `forwarded-allow-ips` 可信代理的 XFF；`base_url`/结果 URL 解析后校验所有 IP 并固定连接 IP（防 DNS rebinding）、禁重定向；nginx 唯一入口，app/worker/PG/Redis/RabbitMQ/MinIO 不暴露公网。
- 前端：Naive UI；服务器状态 TanStack Query，Pinia 只管会话/UI；OpenAPI 生成 TS client；SSE 客户端（ticket、重连重新取 ticket、事件 id 去重、REST 兜底）；`runtime config.js` 支持私有化；`If-Match: <rev>` 处理 409 `STALE_WRITE`。
- 测试：每个任务 TDD（先写失败测试 → 跑失败 → 最小实现 → 跑通过 → commit）；集成测试用 Testcontainers（PG18、RabbitMQ、Redis、MinIO）；PR 必跑安全套件；`ruff check .`、`mypy app` 必须干净。
- 命令约定：`cd backend && uv run pytest <path> -v`、`uv run alembic upgrade head`、`uv run ruff check .`、`uv run mypy app`；前端 `cd frontend && pnpm <cmd>`。
- 仓库：`backend/app/{main.py, core/, modules/<m>/, providers/, workers/}`、`backend/{tests,alembic}`、`frontend/src/`、`deploy/{compose,nginx}`、`docs/`。当前目录尚未 `git init`（F1 做）。

## Review Focus

以下 5 个边界输入/失败模式规格隐含但单个任务测试最容易漏，已各自绑定到 owning task 的测试步骤：

1. **伪造 `X-Tenant-Id` / 跨租户对象访问**：请求头带其它租户 id 或访问别租户资源 → 必须 404，不能 403 泄漏存在性（owner：F9 + O5）。
2. **同镜头同阶段并发重复生成**：双击/批量+单独触发 → DB 唯一约束保证只有一个活跃任务，第二个 409 `TASK_ALREADY_ACTIVE`（owner：G2 + O5）。
3. **hold 差额**：实际 credits > hold（LLM token / 视频时长取整）→ 按实际结算、余额可负、后续任务阻断（owner：G1 + O5）。
4. **陈旧结果**：生成期间镜头被编辑或锁定 → 结果版本 `stale=true`、不更新 current、不推进状态、按成功结算并通知（owner：G3 + G4 + O5）。
5. **RLS 连接池上下文泄漏**：复用连接 + 事务异常回滚后，下个租户请求不能读到上个租户数据（owner：F6 + F12 + O5）。

## 子计划与执行顺序

全部文件位于 `docs/superpowers/plans/`。按顺序执行；`08-frontend.md` 可在 F9 之后与后端并行。

| 顺序 | 子计划 | 任务 | 覆盖周 | 依赖 |
|---|---|---|---|---|
| 1 | `2026-12-25-01-foundation.md` | F1–F12 | W1 | — |
| 2 | `2026-12-25-02-model-gateway.md` | M1–M6 | W1–W2 | F1–F12 |
| 3 | `2026-12-25-03-project-storyboard.md` | P1–P7 | W1–W2 | F*, M* |
| 4 | `2026-12-25-04-assets-media.md` | A1–A8 | W3 | F*, M*, P* |
| 5 | `2026-12-25-05-generation-billing.md` | G1–G10 | W4–W5 | F*, M*, P*, A* |
| 6 | `2026-12-25-06-review-render.md` | R1–R7 | W6–W7 | G*, A*, P* |
| 7 | `2026-12-25-08-frontend.md` | FE1–FE10 | W1–W7 | 对应后端任务完成即可开始 |
| 8 | `2026-12-25-07-admin-ops-security.md` | O1–O7 | W7–W9 | 全部后端 |

### 周次映射（对齐 `docs/plan.md` §6）

- **W1**：F1–F12（含 3 个 PoC：PG18+PgBouncer、媒体网关、Celery+RabbitMQ）、M1–M4、P1–P3、FE1–FE2
- **W2**：M5–M6、P4–P7、FE3–FE5
- **W3**：A1–A8、FE5–FE6
- **W4**：G1–G4、G8、FE7
- **W5**：G5–G7、G9–G10、FE7–FE8
- **W6**：R1–R7、FE8–FE9
- **W7**：O1–O2、G9 lifecycle 收尾、FE10、O6 种子客户压测准备
- **W8**：O5 安全套件全绿、O7 E2E 验收
- **W9**：O3–O4 可观测性/备份演练、O6 试运行、缺陷修复
- **W10**：buffer / 上线检查（不排新任务）

## 共享接口（所有子计划必须一致）

```python
# app/core/config.py
class Settings(BaseSettings): ...          # DATABASE_URL, REDIS_URL, RABBITMQ_URL, S3_*, MEDIA_SIGN_SECRET, JWT_*, TRUSTED_PROXIES
def get_settings() -> Settings: ...

# app/core/db.py
class Base(DeclarativeBase): ...
def with_tenant(tenant_id: UUID) -> Iterator[Session]: ...   # contextmanager: BEGIN; SET LOCAL app.tenant_id; yield; commit/rollback
def get_db(tenant_id: UUID = Depends(get_tenant_id)) -> Iterator[Session]: ...

# app/core/errors.py
class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400, details: dict | None = None): ...

# app/core/audit.py
def audit(session, *, tenant_id, actor_id, action: str, target_type: str,
          target_id: UUID | None = None, meta: dict | None = None) -> None: ...

# app/core/permissions.py
def require_permission(action: str): ...   # FastAPI dependency, raises 403 FORBIDDEN

# app/core/entitlements.py
def resolve_entitlements(session, tenant_id: UUID) -> Entitlements: ...
def invalidate_entitlements(tenant_id: UUID) -> None: ...

# app/core/storage.py
class Storage:
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def delete(self, keys: list[str]) -> None: ...
    def presign_post(self, key: str, content_type: str, max_size: int) -> dict: ...
def get_storage() -> Storage: ...

# app/core/media.py
def sign_media_url(storage_key: str, ttl_s: int = 600) -> str: ...   # /media/{key}?t=...
def verify_media_token(storage_key: str, exp: int, method: str, token: str) -> bool: ...

# app/core/events.py
def publish_event(project_id: UUID, event: dict) -> None: ...        # {type, project_id, entity_id, status, error?, ts}
def issue_sse_ticket(user_id: UUID, tenant_id: UUID, project_id: UUID) -> tuple[str, datetime]: ...
def consume_sse_ticket(ticket: str) -> SSETicket: ...

# app/modules/generation/state_machine.py
def transition_shot(session, shot_id: UUID, expect: set[str], to: str, **fields) -> bool: ...

# app/modules/billing/service.py
def estimate_credits(session, tenant_id: UUID, shot_id: UUID | None, kind: str, params: dict) -> Estimate: ...
def create_hold(session, *, tenant_id, task_id, amount, project_id, episode_id, shot_id) -> CreditHold: ...
def settle_hold(session, task_id: UUID, actual_credits: Decimal) -> None: ...
def release_hold(session, task_id: UUID) -> None: ...

# app/modules/generation/route_resolver.py
@dataclass
class RouteCandidate: provider_id: UUID; provider_model_id: UUID; provider_code: str; model_key: str
    # + adapter, provider_config, params, capabilities, unit_price, credit_rate, credential_id | None
def resolve_candidates(session, tenant_id: UUID, kind: str, purpose: str, request_params: dict) -> list[RouteCandidate]: ...

# app/providers/registry.py
ADAPTERS: dict[str, type[ProviderAdapter]]
class ProviderAdapter(Protocol):
    supported_kinds: set[str]
    def generate_text(self, req: TextReq) -> ProviderResult: ...
    def generate_image(self, req: ImageReq) -> ProviderResult: ...
    def generate_tts(self, req: TtsReq) -> ProviderResult: ...
    def submit_video(self, req: VideoReq) -> SubmitResult: ...
    def poll(self, job_id: str) -> PollResult: ...
    def fetch(self, job_id: str) -> ProviderResult: ...
    def cancel(self, job_id: str) -> None: ...
    def moderate(self, kind: str, content: bytes | str) -> ModerationResult: ...
```

Celery 任务名（`app/workers/tasks/*.py`）：`script.structure_episode`、`storyboard.generate_scene`、`upload.scan`、`keyframe.generate`、`video.submit`、`providers.poll_jobs`、`video.finalize`、`tts.generate`、`subtitle.generate_episode`、`continuity.check`、`render.episode`、`media.derive`、`notifications.send_email`、`batch.rerun_shots`、`storage.lifecycle_cleanup`、`storage.reconcile`、`workers.reap_stale_tasks`、`maintenance.purge_soft_deleted`、`billing.grant_monthly_credits`。

## 任务粒度总览（共 67 个）

- Foundation（12）：F1 脚手架 · F2 compose · F3 PG PoC · F4 媒体网关 PoC · F5 Celery PoC · F6 DB 基线+RLS · F7 Auth 核心 · F8 邮箱/重置/改邮箱 · F9 Tenant/RBAC/权益 · F10 API 约定 · F11 审计+软删基类 · F12 CI 护栏
- Model Gateway（6）：M1 Provider/Model/Price 后台 · M2 凭据/BYOK · M3 路由解析 · M4 Adapter 注册表+Mock+SSRF 客户端 · M5 文本调用+定价函数 · M6 目录 API+seed
- Project/Storyboard（7）：P1 项目 · P2 剧集+导入 · P3 场景/镜头+锁/rev · P4 对白行 · P5 审核服务+剧本结构化 · P6 分镜生成 · P7 预检框架
- Assets/Media（8）：A1 上传预签名 · A2 upload.scan · A3 媒体网关落地 · A4 资产/版本 · A5 授权 · A6 绑定资产 · A7 media.derive · A8 资产搜索/引用
- Generation/Billing（10）：G1 计费核心 · G2 任务+attempt · G3 状态机+版本写入 · G4 keyframe · G5 video 两段式 · G6 TTS · G7 生成端点+重跑+批量 · G8 SSE · G9 存储生命周期 · G10 preflight 接入
- Review/Render（7）：R1 审片 · R2 版本 API · R3 批注 · R4 连续性 · R5 字幕 · R6 渲染 · R7 通知
- Admin/Ops/Security（7）：O1 运营后台 API · O2 定时任务 · O3 可观测性 · O4 备份/恢复 runbook · O5 安全测试套件 · O6 seed/引导 · O7 E2E 验收
- Frontend（10）：FE1 脚手架 · FE2 认证页 · FE3 SSE 客户端 · FE4 项目/剧本页 · FE5 分镜表 · FE6 资产库 · FE7 镜头详情 · FE8 审片/导出 · FE9 通知/成本/回收站 · FE10 运营后台 UI
