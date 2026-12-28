# 大数据分析链路（Flink 直写 Doris / Flink + Paimon + Doris）实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为报表/成本/容量分析提供可选的大数据读写链路，支持「Flink 直写 Doris」与「Flink + Paimon + Doris」两种模式；**未启用时默认完全关闭**（配置、开关、Compose 三层都是 off），不影响现有 PostgreSQL 主链路。

**Architecture:** 应用只通过只读 Doris 客户端查询报表（`erik_ro`，仅 SELECT），不写 Doris。Mode A（`doris_direct`）：Flink CDC 读 PostgreSQL → Doris DWD 表 → Doris 物化视图生成 DWS。Mode B（`lakehouse`）：Flink CDC → Paimon（MinIO/S3 对象存储，保留全量历史）→ Flink 同步到 Doris DWD/DWS，支持按时间回补。切换与启用由 `ANALYTICS_MODE`（默认 `off`）+ 平台开关 `analytics_warehouse`（`default_enabled=False`）+ 独立 Compose override 控制。

**Tech Stack:** Flink CDC（PostgreSQL）、Apache Doris（3.x，主键模型 + 异步物化视图）、Apache Paimon（对象存储上的湖仓表）、MinIO/S3、PyMySQL、FastAPI/Pydantic、Alembic 无新迁移（开关缺行回退 `default_enabled`）。

**Spec:** `docs/architecture.md` §12（扩容阈值与演进）、§3（数据架构）；`docs/development-plan.md` T9（数据仓库/BI/成本预测）；`docs/feature-breakdown.md` T9（P2 backlog）。

## Global Constraints

- **默认关闭（必须同时满足三层）**：① `Settings.ANALYTICS_MODE` 默认 `"off"`；② `core/switches.py` 新增 `analytics_warehouse`，`default_enabled=False`（无 DB 行即关闭）；③ 分析组件放在独立 `deploy/compose/docker-compose.analytics.yml`，全部 `profiles: ["analytics"]`，默认 `docker compose up` 不启动、不发布任何端口。
- 关闭时后端启动不得依赖 Doris 配置，也不得发起任何到 Doris/Flink/Paimon 的连接；报表接口返回 503 `FEATURE_DISABLED`（`details.switch = "analytics_warehouse"`）；开关已开但 `ANALYTICS_MODE=off` 返回 503 `ANALYTICS_DISABLED`。
- 所有 Doris 访问只用只读账号 `erik_ro`（仅 `GRANT SELECT`）；SQL 必须参数化，`group_by` 等枚举走白名单，禁止字符串拼接用户输入。
- 不引入 PII：Doris 表与 API 响应不得包含 email、prompt、script、token、`raw_key`、审计 `meta` 原文；审计只存 id/状态/聚合值。租户端接口的 `tenant_id` 只能取自认证上下文；管理端接口仅 `require_platform_admin`，导出写审计 `analytics.export`。
- 项目既有约束：表/开关命名沿用 `erik_` 前缀与 existing 模块结构；单文件 < 500 行；边界输入校验；镜像 tag 必须固定、禁止 `:latest`；非 root；不提交密钥（SQL/Compose 用 `${VAR}` 占位，由脚本渲染）；Doris 单机 Compose 仅演示/验证用，生产按 HA 文档演进。
- 涉及后端改动后必须跑 `cd backend && uv run ruff check . && uv run mypy app && uv run pytest tests/unit tests/architecture -q`（集成测试需项目 Compose 的 PgBouncer/Redis）；接口变更后跑 `cd backend && uv run python scripts/export_openapi.py` 并提交 `docs/openapi.json`。

## Review Focus

1. **默认关闭路径**：未配置任何 `DORIS_*` / `ANALYTICS_MODE=off` 时，导入模块、启动应用、执行报表接口都不能尝试连接 Doris 或抛配置异常（应稳定返回 503 `FEATURE_DISABLED`/`ANALYTICS_DISABLED`）。
2. **Doris 不可用/超时**：开关开启但 Doris 宕机或查询超时，报表接口返回 503 `ANALYTICS_UNAVAILABLE`（不是 500），且不影响任何业务请求。
3. **租户隔离与越权**：普通用户访问 `/admin/analytics/*` 返回 403；租户接口只返回认证租户的数据，传入 `?tenant_id=` 不能越权；导出同样受作用域约束。
4. **输入注入与 PII**：`group_by`、日期、`tenant_id`、回填时间等输入非法时 422 拒绝；响应/CSV 不含 email/prompt/script/token/审计 meta。
5. **模式切换与回补幂等**：`doris_direct` ↔ `lakehouse` 切换后 job 不重复/不残留；Paimon 回填按主键幂等，重复执行不重复计数；开关/模式不一致时有明确状态与回退路径。

---

## 模式选择与启用阈值（写进 `docs/ops/analytics-warehouse.md`）

| 条件 | 保持 `off` | Mode A `doris_direct` | Mode B `lakehouse` |
|---|---|---|---|
| 报表 p95 | ≤ 300ms（PG 直查/只读副本足够） | > 300ms 或 OLAP 压主库 | 同左且需长期历史 |
| 单表行数 / 日增 | 远低于 5000 万行 | 千万级~亿级，日增 ≤ 1000 万行 | 十亿级或日增 > 1000 万行 |
| 历史与回补 | 不需要 | 仅实时指标，可从 PG/Kafka 重放 | 需保留 > 1 年原始明细、对账/回补/时间旅行 |
| 消费方 | 无 | 单一 BI/运营看板 | BI + 即席查询 + 成本预测 + 合规导出 |
| 运维 | 无新增 | 低（Flink + Doris） | 高（再加 Paimon 表 + 合并 + checkpoint） |

---

## Task 1: 配置项与默认关闭校验（0.5d）

**Files:**
- Modify: `backend/app/core/config.py`
- Create: `backend/tests/unit/test_config_analytics.py`

**Interfaces:**
- Consumes: 现有 `Settings`/`get_settings` 模式。
- Produces: `Settings.ANALYTICS_MODE: Literal["off", "doris_direct", "lakehouse"] = "off"`；`DORIS_FE_HOST: str = ""`；`DORIS_FE_PORT: int = 9030`；`DORIS_DB: str = "erik_analytics"`；`DORIS_QUERY_USER: str = "erik_ro"`；`DORIS_QUERY_PASSWORD: str = ""`；`ANALYTICS_QUERY_TIMEOUT_S: float = 5.0`；`ANALYTICS_S3_BUCKET: str = "analytics"`。

- [ ] **Step 1: 写失败测试** — `test_config_analytics.py`（复用现有 config 单测的必需环境变量 fixture）：
  - 未设置 `ANALYTICS_MODE` 时 `Settings()` 的 `ANALYTICS_MODE == "off"`，`DORIS_FE_HOST == ""`，`DORIS_QUERY_USER == "erik_ro"`。
  - `ANALYTICS_MODE=doris_direct` 缺 `DORIS_FE_HOST` 或 `DORIS_QUERY_PASSWORD` → `ValidationError`（提示开启分析模式必须配置 Doris 连接）。
  - `ANALYTICS_MODE=lakehouse` 且 `DORIS_FE_HOST=doris-fe`、`DORIS_QUERY_PASSWORD=sec` → 构造成功。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/unit/test_config_analytics.py -v`
- [ ] **Step 3: 实现** — 在 `Settings` 加上述字段与 `@model_validator(mode="after")` `_validate_analytics_settings`：仅当 `ANALYTICS_MODE != "off"` 时要求 `DORIS_FE_HOST` 与 `DORIS_QUERY_PASSWORD` 非空，错误文案明确指向环境变量名；`off` 时完全不校验 Doris 字段。
- [ ] **Step 4: 通过** — 同 Step 2 命令全部 PASS，再跑 `uv run mypy app/core/config.py`。
- [ ] **Step 5: 提交** — `git add backend/app/core/config.py backend/tests/unit/test_config_analytics.py && git commit -m "feat(analytics): add default-off analytics settings"`

## Task 2: 平台开关 `analytics_warehouse`（默认关闭）（0.5d）

**Files:**
- Modify: `backend/app/core/switches.py`
- Modify: `backend/tests/unit/test_switches.py`
- Modify: `backend/tests/integration/feature_switches_test_support.py`
- Modify: `backend/tests/integration/test_feature_switches_api.py`

**Interfaces:**
- Consumes: `SwitchDefinition`、`is_enabled`/`assert_enabled`（缺行返回 `default_enabled`）。
- Produces: `SWITCHES` 第 9 项定义，`key="analytics_warehouse"`，`name="数据仓库分析与报表"`，`name_en="Analytics warehouse reporting"`，`category="analytics"`，`description="允许查询数据仓库报表与导出分析数据（默认关闭）"`，`default_enabled=False`。

- [ ] **Step 1: 更新测试** — `test_switches.py`：`EXPECTED_KEYS` 追加 `"analytics_warehouse"`（9 项）；`test_registry_has_eight_unique_ordered_definitions` 改名 `..._nine_...`；逐个断言 `item.default_enabled is (item.key != "analytics_warehouse")`。`feature_switches_test_support.py` 的 `SWITCH_KEYS` 同步追加；`test_feature_switches_api.py`：`/system/switches` 期望 `{key: key != "analytics_warehouse" for key in SWITCH_KEYS}`，管理端列表断言 `(item["enabled"], item["default_enabled"]) == (item["default_enabled"], item["default_enabled"])` 且至少一项为 `(False, False)`。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/unit/test_switches.py -v`（断言 9 项失败）。
- [ ] **Step 3: 实现** — 在 `SWITCHES` 末尾追加该 `SwitchDefinition(default_enabled=False)`；不新增 Alembic 迁移（无行回退默认关闭；管理端 PATCH 时才写行）。
- [ ] **Step 4: 通过** — 单测通过；集成测试在项目 Compose 启动后 `uv run pytest tests/integration/test_feature_switches_api.py -q` 通过。
- [ ] **Step 5: 提交** — `git add backend/app/core/switches.py backend/tests && git commit -m "feat(analytics): add default-off analytics_warehouse feature switch"`

## Task 3: Doris 只读客户端与趋势预测纯函数（1.0d）

**Files:**
- Modify: `backend/pyproject.toml`（依赖加 `pymysql`，执行 `uv lock`）
- Create: `backend/app/modules/v1/analytics/__init__.py`
- Create: `backend/app/modules/v1/analytics/client.py`
- Create: `backend/app/modules/v1/analytics/forecast.py`
- Create: `backend/tests/unit/test_analytics_client.py`
- Create: `backend/tests/unit/test_analytics_forecast.py`

**Interfaces:**
- Consumes: `app.core.config.get_settings()`。
- Produces:
  - `client.py`: `class DorisUnavailable(RuntimeError)`；`class DorisClient`（`__init__(*, host: str, port: int, user: str, password: str, database: str, timeout_s: float)`；`ping() -> bool`；`fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]`）；`build_doris_client() -> DorisClient`；`get_doris_client() -> DorisClient`（FastAPI 依赖，可被 `dependency_overrides` 覆盖）。
  - `forecast.py`: `linear_growth_per_day(values: Sequence[float]) -> float`；`linear_forecast(values: Sequence[float], horizon_days: int) -> float`；`days_to_threshold(current: float, growth_per_day: float, threshold: float) -> int | None`。

- [ ] **Step 1: 写失败测试** — 
  - `test_analytics_client.py`：monkeypatch `app.modules.v1.analytics.client.pymysql.connect`，断言 `fetch_all("SELECT 1", ())` 用 `DictCursor`、`autocommit=True`、传入 `connect_timeout/read_timeout/write_timeout`，返回 list[dict]；连接抛 `pymysql.MySQLError` 或 `OSError` 时抛 `DorisUnavailable`；`ping()` 捕获后返回 `False`。
  - `test_analytics_forecast.py`：`linear_growth_per_day([10,20,30]) == 10.0`；`linear_growth_per_day([]) == 0.0`；`linear_forecast([10,20,30], 2) == 50.0`；`linear_forecast([], 3) == 0.0`；`linear_forecast([1], 2) == 1.0`；`horizon_days < 0` 抛 `ValueError`；`days_to_threshold(40_000_000, 1_000_000, 50_000_000) == 10`；`growth_per_day <= 0` 返回 `None`；`current >= threshold` 返回 `0`。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/unit/test_analytics_client.py tests/unit/test_analytics_forecast.py -v`
- [ ] **Step 3: 实现** — `DorisClient.fetch_all` 每次调用 `pymysql.connect(...)` 建短连接、`cursorclass=DictCursor`、`autocommit=True`，执行参数化 SQL，`finally` 关闭；异常统一包成 `DorisUnavailable`。`build_doris_client` 从 `get_settings()` 读 `DORIS_FE_HOST/PORT/USER_QUERY...` 字段；`get_doris_client` 返回它。`forecast.py` 用最小二乘拟合斜率/截距（`<2` 点斜率 0，空序列预测 0，单点预测原值）。
- [ ] **Step 4: 通过** — 单测 PASS；跑 `uv run ruff check app/modules/v1/analytics && uv run mypy app/modules/v1/analytics`。
- [ ] **Step 5: 提交** — `git add backend/pyproject.toml backend/app/modules/v1/analytics backend/tests/unit && git commit -m "feat(analytics): add read-only Doris client and forecast helpers"`

## Task 4: 报表服务、Schema 与门禁（1.5d）

**Files:**
- Create: `backend/app/modules/v1/analytics/schemas.py`
- Create: `backend/app/modules/v1/analytics/service.py`
- Create: `backend/tests/unit/test_analytics_service.py`

**Interfaces:**
- Consumes: Task 2 `switches.assert_enabled`、Task 3 `DorisClient`/`DorisUnavailable`/`forecast`、`app.core.audit.audit`、`app.core.errors.AppError`。
- Produces（`schemas.py`）：
  - `AnalyticsStatusOut(enabled: bool, mode: Literal["off","doris_direct","lakehouse"], doris_ok: bool, freshest_at: dict[str, datetime | None])`
  - `AnalyticsOverviewOut(from_date, to_date, task_count, failed_task_count, success_rate, credits_consumed, provider_cost, margin, p95_duration_ms: int | None)`
  - `CostRowOut(bucket: str, task_count: int, credits_consumed: Decimal, provider_cost: Decimal, margin: Decimal)`；`CostsOut(group_by: Literal["tenant","project","day"], rows: list[CostRowOut])`
  - `CapacityOut(horizon_days: int, generation_rows: int, generation_growth_per_day: float, days_to_50m_rows: int | None, breaches: list[str])`
  - `UsageDayOut(stat_date: date, task_count: int, failed_task_count: int, credits_consumed: Decimal, provider_cost: Decimal)`；`UsageOut(from_date, to_date, days: list[UsageDayOut])`
- Produces（`service.py`）：
  - 常量：`SWITCH_KEY = "analytics_warehouse"`；`MAX_RANGE_DAYS = 366`；`GENERATION_ROWS_THRESHOLD = 50_000_000`。
  - `status(session, *, client: DorisClient) -> AnalyticsStatusOut`
  - `overview(session, *, client, from_date: date, to_date: date, tenant_id: uuid.UUID | None = None) -> AnalyticsOverviewOut`
  - `costs(session, *, client, group_by: Literal["tenant","project","day"], from_date, to_date, tenant_id: uuid.UUID | None = None) -> CostsOut`
  - `capacity(session, *, client, horizon_days: int = 30) -> CapacityOut`
  - `tenant_usage(session, *, client, tenant_id: uuid.UUID, from_date: date, to_date: date) -> UsageOut`
  - `usage_csv(session, *, client, tenant_id: uuid.UUID | None, from_date: date, to_date: date) -> str`
  - `record_export(session, *, tenant_id: uuid.UUID, actor_id: uuid.UUID, scope: Literal["admin","tenant"], from_date: date, to_date: date, row_count: int) -> None`（调用 `audit(..., action="analytics.export", target_type="analytics_export", meta={"scope":..., "from_date":..., "to_date":..., "row_count":...})`，不提交事务）。

- [ ] **Step 1: 写失败测试** — `test_analytics_service.py` 用 `FakeDorisClient`（记录 `(sql, params)`、返回预置行、可抛 `DorisUnavailable`）：
  - 开关关闭（`switches.is_enabled` 返回 Fake 或 monkeypatch）→ 所有函数抛 `AppError` 且 `(code, status_code) == ("FEATURE_DISABLED", 503)`、`details["switch"] == "analytics_warehouse"`。
  - 开关开启但 `get_settings().ANALYTICS_MODE == "off"` → `("ANALYTICS_DISABLED", 503)`。
  - 日期区间 `from > to` 或跨度 > 366 天 → `("VALIDATION_ERROR", 422)`。
  - `overview` 聚合：`task_count=10, failed_task_count=2` → `success_rate == 0.8`；`margin == credits_consumed - provider_cost`；tenant 过滤时 SQL `params` 含 `tenant_id`。
  - `costs(group_by="tenant")` 查 `dws_tenant_daily_usage` 且 `bucket` 为 `CAST(tenant_id AS STRING)`；`project` 查 `dws_project_daily_cost`；`day` 按 `stat_date`。
  - `capacity`：`ops_daily_capacity` 值 `[40_000_000, 41_000_000]`（日增 1,000,000）→ `days_to_50m_rows == 9`；`horizon_days=30` 时 `breaches == ["generation_rows_50m"]`。
  - `usage_csv` 表头精确为 `stat_date,task_count,failed_task_count,credits_consumed,provider_cost`，且不出现 `email/prompt/script/token`。
  - `DorisUnavailable` → `("ANALYTICS_UNAVAILABLE", 503)`。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/unit/test_analytics_service.py -v`
- [ ] **Step 3: 实现** — `_require_enabled(session)` 先 `assert_enabled(session, SWITCH_KEY)` 再查 `get_settings().ANALYTICS_MODE`；`_validate_range`；查询模板常量 + 参数化 `%s`；`group_by` 用白名单字典映射表名/表达式（不拼用户输入）；`status` 用 `UNION ALL` 查 6 张 DWD 表的 `MAX(created_at)` + `client.ping()`；`overview` 分别从 `dws_tenant_daily_usage` 求和、从 `dwd_generation_task` 取 `PERCENTILE_APPROX(duration_ms, 0.95)`；`usage_csv` 用 `csv.writer` + `io.StringIO`；所有 `client.*` 调用包 `except DorisUnavailable` 转 `AppError`。
- [ ] **Step 4: 通过** — 单测 PASS；`uv run ruff check` / `uv run mypy`。
- [ ] **Step 5: 提交** — `git add backend/app/modules/v1/analytics backend/tests/unit/test_analytics_service.py && git commit -m "feat(analytics): implement gated report services"`

## Task 5: 管理端/租户路由、CSV 导出与集成测试（1.5d）

**Files:**
- Create: `backend/app/modules/v1/analytics/router.py`
- Modify: `backend/app/main.py`（import + `app.include_router(analytics_router, prefix="/api/v1")`）
- Modify: `docs/openapi.json`（由脚本生成）
- Create: `backend/tests/integration/test_analytics_api.py`

**Interfaces:**
- Consumes: Task 4 `service.*`、`core.permissions.require_platform_admin`/`get_tenant_id`、`core.deps.UserClaims`、`analytics.client.get_doris_client`。
- Produces: `router = APIRouter(tags=["analytics"])`，端点：
  - `GET /admin/analytics/status` → `AnalyticsStatusOut`
  - `GET /admin/analytics/overview?from_date&to_date&tenant_id=` → `AnalyticsOverviewOut`
  - `GET /admin/analytics/costs?group_by&from_date&to_date&tenant_id=` → `CostsOut`
  - `GET /admin/analytics/capacity?horizon_days=30` → `CapacityOut`
  - `GET /admin/analytics/export?from_date&to_date&tenant_id=` → `text/csv` `StreamingResponse` + `record_export(scope="admin")`
  - `GET /analytics/usage?from_date&to_date` → `UsageOut`（tenant 来自 `get_tenant_id`）
  - `GET /analytics/usage/export?from_date&to_date` → `text/csv` `StreamingResponse` + `record_export(scope="tenant")`

- [ ] **Step 1: 写失败集成测试** — `test_analytics_api.py`（复用 `project_test_support` 的 `register/login/headers/expect/audits` 与 `feature_switches_test_support` 的 admin 构造；通过 `client.app.dependency_overrides[get_doris_client] = lambda: FakeDorisClient(...)` 并测试后清理；启用模式用 monkeypatch 环境变量 + `get_settings.cache_clear()`）：
  - 默认关闭：普通用户登录后 `GET /api/v1/analytics/usage?from_date=2026-12-01&to_date=2026-12-07` 与管理员 `GET /api/v1/admin/analytics/status` 均 503 `FEATURE_DISABLED`，`details.switch == "analytics_warehouse"`；未鉴权 401。
  - 普通用户访问 `/api/v1/admin/analytics/overview` → 403 `FORBIDDEN`。
  - 开启开关 + 模式 `doris_direct` + Fake client：admin 各端点 200 且字段/聚合正确；`tenant_id` 过滤生效。
  - 租户隔离：租户接口返回行且 fake 收到的 SQL `params` 含当前 claims 的 `tenant_id`；URL 附加 `?tenant_id=<other>` 不改变结果。
  - 导出：`Content-Type: text/csv`，首行表头，`erik_audit_log` 出现 `action == "analytics.export"` 且 meta 不含 PII。
  - fake 抛 `DorisUnavailable` → 503 `ANALYTICS_UNAVAILABLE`。
  - 响应 JSON keys 与 CSV 表头白名单中不出现 `email/prompt/script/token`。
- [ ] **Step 2: 运行确认失败** — 启动项目 Compose（PgBouncer/Redis）后 `cd backend && uv run pytest tests/integration/test_analytics_api.py -q`
- [ ] **Step 3: 实现路由** — 用 `Depends(require_platform_admin)` / `Depends(get_tenant_id)`、`Depends(get_doris_client)`；日期/`group_by`/`horizon_days` 用 `Query` 与 `Literal` 校验；导出调用 service 后 `session.commit()` 再返回 `StreamingResponse(iter([csv_text]), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="analytics-usage.csv"'})`；在 `main.py` 注册。
- [ ] **Step 4: 通过** — 集成测试 PASS；`cd backend && uv run python scripts/export_openapi.py` 更新 `docs/openapi.json`；`uv run pytest tests/architecture/test_ci_workflow.py -q` 通过。
- [ ] **Step 5: 提交** — `git add backend/app/main.py backend/app/modules/v1/analytics/router.py backend/tests/integration/test_analytics_api.py docs/openapi.json && git commit -m "feat(analytics): add admin and tenant analytics APIs"`

## Task 6: Doris DDL、物化视图与只读账号模板（1.0d）

**Files:**
- Create: `deploy/analytics/sql/doris/001_schema.sql`
- Create: `deploy/analytics/sql/doris/002_dws_views.sql`
- Create: `deploy/analytics/sql/doris/003_readonly_user.sql.tpl`
- Create: `backend/scripts/apply_doris_sql.py`
- Create: `backend/tests/architecture/test_analytics_sql.py`
- Create: `backend/tests/unit/test_apply_doris_sql.py`

**Interfaces:**
- Consumes: Task 3 `pymysql`；Task 4 查询表/列命名。
- Produces: `apply_doris_sql.py` CLI `--host --port --user --password --database --file`（按 `;` 切分语句逐条执行，忽略空行/`--` 注释，任一失败退出非 0）；Doris 数据库 `erik_analytics` 表集合。

- [ ] **Step 1: 写 SQL 与测试** —
  - `001_schema.sql`：`CREATE DATABASE IF NOT EXISTS erik_analytics;` + 唯一主键表 `dwd_generation_task(task_id)`、`dwd_generation_attempt(attempt_id)`、`dwd_credit_ledger(ledger_id)`、`dwd_credit_hold(hold_id)`、`dwd_audit_log(id, created_at)`、`dwd_render_job(id)`（仅 id/tenant_id/状态/成本/耗时/时间等字段，**不含** `meta`/`prompt`/`script`/`email`/`token`/`raw_key`）；聚合表 `dws_tenant_daily_usage(tenant_id, stat_date)`、`dws_project_daily_cost(tenant_id, project_id, stat_date)`、`ops_daily_capacity(stat_date)`；按时间动态分区 + 分桶 4。
  - `002_dws_views.sql`：3 个异步物化视图 `mv_tenant_daily_usage`、`mv_project_daily_cost`、`mv_daily_capacity`（每小时刷新，从 DWD 计算 Task 4 所需列）。
  - `003_readonly_user.sql.tpl`：`CREATE USER IF NOT EXISTS '${DORIS_RO_USER}' IDENTIFIED BY '${DORIS_RO_PASSWORD}';` + 仅 `GRANT SELECT ON erik_analytics.* TO '${DORIS_RO_USER}';`（无任何写权限）。
  - `test_analytics_sql.py`：三文件存在；要求表名/列名齐全；断言禁用列名 `email|prompt|script|token|raw_key|meta` 不出现在 DDL；`003` 仅含 `GRANT SELECT` 且含 `${DORIS_RO_PASSWORD}`；无 `DROP DATABASE`、无 `:latest`、无硬编码密码。
  - `test_apply_doris_sql.py`：monkeypatch `pymysql.connect`，断言分句数、注释跳过、失败抛错/非 0。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/architecture/test_analytics_sql.py tests/unit/test_apply_doris_sql.py -v`
- [ ] **Step 3: 实现** — 补齐 SQL 与 `apply_doris_sql.py`（用 `argparse` + `pymysql`；不做多语句一次执行；打印执行语句序号，不打印密码）。
- [ ] **Step 4: 通过** — 测试 PASS；`uv run ruff check scripts/apply_doris_sql.py`。
- [ ] **Step 5: 提交** — `git add deploy/analytics/sql backend/scripts/apply_doris_sql.py backend/tests && git commit -m "feat(analytics): add Doris schema, materialized views and readonly tooling"`

## Task 7: Compose 分析覆盖文件、Flink 镜像与版本固定（1.25d）

**Files:**
- Create: `deploy/analytics/versions.env`
- Create: `deploy/analytics/flink/Dockerfile`
- Create: `deploy/compose/docker-compose.analytics.yml`
- Create: `backend/tests/architecture/test_analytics_compose.py`

**Interfaces:**
- Consumes: 现有 `deploy/compose/docker-compose.yml` 的服务名/网络（`data` internal、`postgres`、`minio`、`api` 镜像）。
- Produces: 独立 override 文件（不修改主 `docker-compose.yml`），`docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.analytics.yml --profile analytics ...` 启用；`versions.env` 固定 `FLINK_VERSION`、`DORIS_VERSION`、`PAIMON_VERSION`、`FLINK_CDC_VERSION`、`DORIS_CONNECTOR_VERSION`（实现时核对官方稳定 patch 后写入，禁止 `latest`）。

- [ ] **Step 1: 写失败架构测试** — `test_analytics_compose.py`：
  - 主 compose 不包含 `doris-fe/doris-be/flink-jobmanager/flink-taskmanager`；analytics 文件定义 `doris-fe`、`doris-be`、`flink-jobmanager`、`flink-taskmanager`。
  - 每个服务：`profiles` 含 `"analytics"`；无 `ports`；`networks` ⊆ `{"data"}`；有 `healthcheck`；`depends_on` 只用 `condition: service_healthy`；镜像/构建 tag 固定且不是 `:latest`，compose 中的 `${VAR}` 均在 `versions.env` 定义且值非空且不等于 `latest`。
  - `flink/Dockerfile` 含固定版本 base、`USER flink`、安装 PostgreSQL CDC/Doris/Paimon connector jar。
  - `docker compose -f docker-compose.yml config -q`（无 analytics override）通过且默认服务不含分析组件（用 `subprocess` + `yaml` 断言即可，不强制 docker 可用时跳过 docker 命令）。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/architecture/test_analytics_compose.py -v`
- [ ] **Step 3: 实现** — `versions.env` + `Dockerfile`（`FROM flink:${FLINK_VERSION}` 固定 ARG，复制 connector jars 到 `/opt/flink/lib`，`USER flink`）；`docker-compose.analytics.yml` 定义 4 个服务：Doris FE/BE 单机 demo 配置（持久化卷 `doris-fe-data`/`doris-be-data`，健康检查 FE 8030、BE 心跳）、Flink JM/TM（构建 `deploy/analytics/flink`，环境变量含 `PG_CDC_*` 指向 `postgres:5432`（不走 PgBouncer）、`DORIS_FE_HOST=doris-fe`、`DORIS_QUERY_USER/PASSWORD`、`S3_ENDPOINT`/`S3_ACCESS_KEY`/`S3_SECRET_KEY`/`ANALYTICS_S3_BUCKET`），挂载 `../analytics/flink/sql:/opt/flink/sql:ro`；全部只挂 `data` 网络、无 `ports`。
- [ ] **Step 4: 通过** — 架构测试 PASS；本机有 Docker 时 `( set -a; source deploy/analytics/versions.env; set +a; docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.analytics.yml --profile analytics config -q )` 通过（`versions.env` 用 shell source 注入插值，不用它替换 Compose 的 `.env`）。
- [ ] **Step 5: 提交** — `git add deploy/analytics deploy/compose/docker-compose.analytics.yml backend/tests/architecture/test_analytics_compose.py && git commit -m "feat(analytics): add opt-in compose stack for Flink and Doris"`

## Task 8: Mode A 作业（Flink CDC → Doris）与运维脚本（1.25d）

**Files:**
- Create: `deploy/analytics/flink/sql/01_pg_cdc_to_doris.sql`
- Create: `deploy/scripts/analytics.sh`
- Create: `backend/tests/architecture/test_analytics_jobs.py`

**Interfaces:**
- Consumes: Task 6 DDL/只读用户模板、Task 7 Compose 与 `versions.env`。
- Produces: `deploy/scripts/analytics.sh up [--mode doris_direct|lakehouse] | down | status | verify | backfill`（`set -euo pipefail`，加载 `versions.env`，拒绝 `ANALYTICS_MODE=off` 时 `up`，对未实现子命令 task 9/11 补齐）。

- [ ] **Step 1: 写失败架构测试** — `test_analytics_jobs.py`：
  - `01_pg_cdc_to_doris.sql` 含 `EXACTLY_ONCE` checkpoint、`sink.enable-2pc`、6 张源表 `erik_generation_task/erik_generation_attempt/erik_credit_ledger/erik_credit_hold/erik_audit_log/erik_render_job`、占位符 `${PG_CDC_PASSWORD}` 与 `${DORIS_QUERY_PASSWORD}`，无硬编码密码。
  - `analytics.sh` 存在可执行位、`bash -n` 通过、包含 `up|down|status|verify|backfill` 子命令、`--mode` 校验 `doris_direct|lakehouse`（拒绝 `off` 或未知值）。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/architecture/test_analytics_jobs.py -v`
- [ ] **Step 3: 实现** —
  - SQL：Flink CDC source（`scan.incremental.snapshot.enabled=true`，`hostname/username/password/database-name` 均用 `${PG_CDC_*}`，密码不落盘）→ Doris sink（`table.identifier` 为 `erik_analytics.dwd_*`，`fenodes` 用 `${DORIS_FE_HOST}:8030`，`username=${DORIS_QUERY_USER}`，`password=${DORIS_QUERY_PASSWORD}`，`sink.enable-2pc=true`，JSON 格式），写入 6 张 DWD 表。
  - `analytics.sh`：`up` 校验模式、`set -a; source deploy/analytics/versions.env; set +a` 后 `docker compose -f docker-compose.yml -f docker-compose.analytics.yml --profile analytics up -d`、等待健康、用 `backend/scripts/apply_doris_sql.py`（在 `api` 镜像 `--no-deps` 临时容器里，经 `envsubst`/`python` 渲染模板）执行 `001`/`002`/`003`（`003` 需 `DORIS_RO_PASSWORD` 环境变量）；`doris_direct` 模式把 `01` 渲染后经 `sql-client.sh` 提交；`down` 停服务保留卷；`status` 输出 compose 与 `flink list`。
- [ ] **Step 4: 通过** — 架构测试 PASS；`bash -n deploy/scripts/analytics.sh && cd backend && uv run pytest tests/architecture/test_analytics_jobs.py -q`
- [ ] **Step 5: 提交** — `git add deploy/analytics/flink/sql/01_pg_cdc_to_doris.sql deploy/scripts/analytics.sh backend/tests/architecture/test_analytics_jobs.py && git commit -m "feat(analytics): add Flink CDC to Doris pipeline"`

## Task 9: Mode A 对账验证脚本与运维手册（1.0d）

**Files:**
- Create: `backend/scripts/verify_analytics.py`
- Modify: `deploy/scripts/analytics.sh`（`verify` 调用校验脚本）
- Create: `docs/ops/analytics-warehouse.md`
- Create: `backend/tests/unit/test_verify_analytics.py`

**Interfaces:**
- Consumes: Task 3 `DorisClient`、`httpx`（已在依赖）、`get_settings`；PG 连接用 `sqlalchemy`/`DATABASE_URL`。
- Produces: `verify_analytics.py` 纯函数 `verification_failures(jobs: list[dict], doris_counts: dict[str, int], pg_counts: dict[str, int]) -> list[str]`；CLI 校验：Flink REST `GET {FLINK_REST_URL}/jobs/overview` 中预期作业名全部 `RUNNING`；Doris 6 张 DWD 表非空（`--min-rows` 默认 1）；`dwd_credit_ledger`/`dwd_generation_task` 行数不超过 PG 源表、且 PG 非空时不出现 Doris 为 0；失败打印原因退出 1。

- [ ] **Step 1: 写失败单测** — `test_verify_analytics.py`：作业缺失/非 RUNNING → 失败项；Doris 计数 0 但 PG > 0 → 失败项；Doris 计数 > PG → 失败项；全部一致 → `[]`。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/unit/test_verify_analytics.py -v`
- [ ] **Step 3: 实现** — `verify_analytics.py`（依赖注入/可 monkeypatch）与 `analytics.sh verify`（在 api 容器执行，`FLINK_REST_URL=http://flink-jobmanager:8081`）；创建 `docs/ops/analytics-warehouse.md` 首版：默认关闭三层机制、模式选择表与阈值（照「模式选择与启用阈值」）、Mode A 启用步骤（环境变量、`analytics.sh up --mode doris_direct`、`PATCH /api/v1/admin/switches/analytics_warehouse` 开启开关、api 设置 `ANALYTICS_MODE=doris_direct` 并重启）、`verify`、监控（Flink job 状态/表新鲜度/行数对账）、回滚（停 pipeline + 开关关闭 + `ANALYTICS_MODE=off`；PG 始终是唯一权威源，Doris 可丢弃重建）。
- [ ] **Step 4: 通过** — 单测 PASS；`bash -n deploy/scripts/analytics.sh`；文档含 `ANALYTICS_MODE=off`、`doris_direct`、`lakehouse`、`300ms`、`5000 万` 字样（由 Task 12 的 `test_analytics_modes.py` 断言）。
- [ ] **Step 5: 提交** — `git add backend/scripts/verify_analytics.py backend/tests/unit/test_verify_analytics.py deploy/scripts/analytics.sh docs/ops/analytics-warehouse.md && git commit -m "feat(analytics): add pipeline verification and operations runbook"`

## Task 10: Mode B 仓库与 CDC → Paimon 作业（1.25d）

**Files:**
- Create: `deploy/analytics/flink/sql/02_pg_cdc_to_paimon.sql`
- Modify: `backend/scripts/init_storage.py`
- Create: `backend/tests/unit/test_init_storage_analytics.py`
- Modify: `backend/tests/architecture/test_analytics_jobs.py`

**Interfaces:**
- Consumes: Task 3/7/8 SQL 模板与环境变量（`S3_ENDPOINT`、`S3_ACCESS_KEY`、`S3_SECRET_KEY`、`ANALYTICS_S3_BUCKET`）；`init_storage.py` 现有桶创建逻辑。
- Produces: `02_pg_cdc_to_paimon.sql`：`CREATE CATALOG paimon`（`warehouse=s3://${ANALYTICS_S3_BUCKET}/paimon`，path-style，凭据占位符）、`CREATE DATABASE ods`、6 张 Paimon 主键表（`bucket=4`、`changelog-producer='lookup'`）；CDC checkpoint 写 `s3://${ANALYTICS_S3_BUCKET}/flink-checkpoints`。

- [ ] **Step 1: 写失败测试** — 
  - `test_init_storage_analytics.py`：`ANALYTICS_MODE=off` 时只创建media 桶，不触碰 `analytics` 桶；`ANALYTICS_MODE=lakehouse` 时幂等创建 `ANALYTICS_S3_BUCKET` 且不设置匿名读策略。
  - `test_analytics_jobs.py` 追加：`02` 含 `CREATE CATALOG paimon`、S3 占位符、6 张 `ods.` 表、checkpoint 路径；不含明文密钥。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/unit/test_init_storage_analytics.py tests/architecture/test_analytics_jobs.py -v`
- [ ] **Step 3: 实现** — `02` SQL；`init_storage.py` 读取 `get_settings()`，仅当 `ANALYTICS_MODE == "lakehouse"` 调用存储客户端创建私有 analytics 桶（复用现有桶存在性检查/错误处理风格）。
- [ ] **Step 4: 通过** — 单测与架构测试 PASS；`uv run ruff check backend/scripts/init_storage.py`（按项目工作目录调整路径）。
- [ ] **Step 5: 提交** — `git add deploy/analytics/flink/sql/02_pg_cdc_to_paimon.sql backend/scripts/init_storage.py backend/tests && git commit -m "feat(analytics): add Flink CDC to Paimon lakehouse job"`

## Task 11: Paimon → Doris 同步与时间范围回补（1.5d）

**Files:**
- Create: `deploy/analytics/flink/sql/03_paimon_to_doris.sql`
- Create: `deploy/analytics/flink/sql/04_backfill_paimon_to_doris.sql`
- Modify: `deploy/scripts/analytics.sh`（`up --mode lakehouse` 提交 `02+03`；`backfill` 校验并提交 `04`）
- Modify: `backend/tests/architecture/test_analytics_jobs.py`

**Interfaces:**
- Consumes: Task 10 输出表 `ods.*`、Task 6 Doris DWD 表、Task 8 占位符约定。
- Produces: `03` 流式读取 Paimon ODS → Doris DWD（与 Mode A 相同 sink 表，2PC）；`04` 批模式回填，占位符 `${BACKFILL_FROM}`/`${BACKFILL_TO}`，按主键 upsert 幂等。

- [ ] **Step 1: 写失败测试** — `test_analytics_jobs.py` 追加：`03` 含 Paimon ODS 读取与 Doris sink；`04` 含 `execution.runtime-mode` = `BATCH` 与 `${BACKFILL_FROM}`/`${BACKFILL_TO}`；`analytics.sh` 的 `backfill` 校验时间格式 `^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$`，拒绝含 `;`/`'` 输入；`up --mode lakehouse` 不再提交 `01`。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/architecture/test_analytics_jobs.py -v`
- [ ] **Step 3: 实现** — `03`/`04` SQL（Paimon changelog 读取、Doris sink 与 `01` 同表同参数、`04` 设唯一 `sink.label-prefix`；Doris DWD 为主键模型，重复回填按主键 upsert 幂等）；`analytics.sh` 按模式选择 SQL 文件；`backfill --from --to` 渲染后 `sql-client.sh -f` 提交并等待 job 成功/失败退出码。
- [ ] **Step 4: 通过** — 架构测试与 `bash -n deploy/scripts/analytics.sh` PASS。
- [ ] **Step 5: 提交** — `git add deploy/analytics/flink/sql deploy/scripts/analytics.sh backend/tests/architecture/test_analytics_jobs.py && git commit -m "feat(analytics): add Paimon to Doris sync and time-range backfill"`

## Task 12: 双模式切换、文档补全与模式守卫（1.25d）

**Files:**
- Modify: `deploy/scripts/analytics.sh`
- Modify: `docs/ops/analytics-warehouse.md`
- Create: `backend/tests/architecture/test_analytics_modes.py`

**Interfaces:**
- Consumes: Task 8/11 脚本与 SQL。
- Produces: `up --mode` 幂等语义：同模式重复执行不重复提交作业；切换 `doris_direct` ↔ `lakehouse` 必须 `down` 后再 `up`（脚本检测到旧模式作业运行时退出 1 并提示先 `down`；保留 Doris 卷与 Paimon 数据）。

- [ ] **Step 1: 写失败架构测试** — `test_analytics_modes.py`：脚本含模式状态文件/检测逻辑（如 `deploy/analytics/.active-mode` 或 inspect 检测）；文档含 Mode B 启用步骤、完整模式对比表（阈值数字）、回滚步骤、保留策略（Doris 热数据 90–365 天可配、Paimon 全量历史在 S3、PG 为权威源）、脱敏说明（无 PII、只读用户）。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/architecture/test_analytics_modes.py -v`
- [ ] **Step 3: 实现** — 更新脚本与文档；文档明确触发条件：报表 p95 > 300ms 或 OLAP 压库 → 评估 Mode A；需保留 > 1 年明细、对账/回补、多消费方、日增 > 1000 万行或 Doris compaction 堆积 → 升级 Mode B；不满足任一条件保持 `off`。
- [ ] **Step 4: 通过** — 架构测试、`bash -n`、`shellcheck`（若环境可用）通过。
- [ ] **Step 5: 提交** — `git add deploy/scripts/analytics.sh docs/ops/analytics-warehouse.md backend/tests/architecture/test_analytics_modes.py && git commit -m "feat(analytics): add mode switching guards and full runbook"`

## Task 13: 架构文档、环境样例与默认关闭验收（1.0d）

**Files:**
- Modify: `docs/architecture.md`（§8 部署：说明可选 `docker-compose.analytics.yml`；§10 技术选型：新增可选「分析（默认关闭）：Flink/Doris/Paimon」；§12 阈值表：新增报表 p95 > 300ms → 只读副本/数仓（Mode A）、历史回补/多消费方/日增 > 1000 万行 → Mode B）
- Modify: `deploy/compose/docker-compose.yml`（`&backend-env` 增加 `ANALYTICS_MODE: ${ANALYTICS_MODE:-off}` 及 `DORIS_*` 默认空值透传）
- Modify: `deploy/compose/.env.example`（追加 `ANALYTICS_MODE=off`、`DORIS_FE_HOST=`、`DORIS_FE_PORT=9030`、`DORIS_DB=erik_analytics`、`DORIS_QUERY_USER=erik_ro`、`DORIS_QUERY_PASSWORD=`、`ANALYTICS_QUERY_TIMEOUT_S=5`、`ANALYTICS_S3_BUCKET=analytics`）
- Modify: `backend/tests/architecture/test_analytics_compose.py`（断言主 compose `api`/worker 环境默认 `ANALYTICS_MODE` 为 `off`）

**Interfaces:**
- Consumes: Task 1–12 全部产物。
- Produces: 默认关闭的端到端可验证状态与文档同步。

- [ ] **Step 1: 写失败断言** — `test_analytics_compose.py` 增加：主 compose `api`/worker 的 `ANALYTICS_MODE` 默认值为 `${ANALYTICS_MODE:-off}`；`.env.example` 含 `ANALYTICS_MODE=off` 且 `DORIS_QUERY_PASSWORD=` 为空占位。
- [ ] **Step 2: 运行确认失败** — `cd backend && uv run pytest tests/architecture/test_analytics_compose.py -v`
- [ ] **Step 3: 实现** — 更新 `docker-compose.yml` 的 `&backend-env`、`.env.example`、`docs/architecture.md` 三节；若 `.env.example` 编辑受当前权限限制，在任务记录中标注并按现有部署文件权限处理，不跳过。
- [ ] **Step 4: 全量验收** — 依次执行并全部通过：
  - `cd backend && uv run ruff check . && uv run mypy app && uv run pytest tests/unit tests/architecture -q`
  - `cd backend && uv run python scripts/export_openapi.py && git diff --exit-code -- docs/openapi.json`
  - `bash -n deploy/scripts/analytics.sh`
  - 默认关闭：`docker compose -f deploy/compose/docker-compose.yml config --services` 不含 `doris`/`flink`；正常启动栈后管理员 `GET /api/v1/admin/analytics/status` 返回 503 `FEATURE_DISABLED`（`details.switch=analytics_warehouse`），应用日志无 Doris 连接尝试；普通用户 `GET /api/v1/analytics/usage` 同样 503。
  - 启用/回退冒烟（有 Docker 环境时手工执行，不纳入 CI）：`analytics.sh up --mode doris_direct` → PATCH 开关 enabled=true → api 设 `ANALYTICS_MODE=doris_direct` 重启 → `/admin/analytics/status` 200 → `analytics.sh verify` 退出 0 → `analytics.sh down` → 关开关 + `ANALYTICS_MODE=off` 重启 → 接口恢复 503。
  - `git status` 无密钥/临时文件。
- [ ] **Step 5: 提交** — `git add docs/architecture.md deploy/compose/docker-compose.yml deploy/compose/.env.example backend/tests/architecture/test_analytics_compose.py && git commit -m "docs(analytics): document opt-in warehouse modes and default-off settings"`

---

## 任务汇总与依赖

| Task | 内容 | 人日 | 依赖 |
|---|---|---|---|
| 1 | 配置项与默认关闭校验 | 0.5 | — |
| 2 | `analytics_warehouse` 开关（默认关） | 0.5 | — |
| 3 | Doris 只读客户端 + 预测函数 | 1.0 | 1 |
| 4 | 报表服务与门禁 | 1.5 | 2,3 |
| 5 | 路由/导出/审计 + 集成测试 + OpenAPI | 1.5 | 4 |
| 6 | Doris DDL/MV/只读账号 + SQL 工具 | 1.0 | 4 |
| 7 | Compose override + Flink 镜像 + 版本固定 | 1.25 | — |
| 8 | Mode A：CDC → Doris + 运维脚本 | 1.25 | 6,7 |
| 9 | Mode A 对账验证 + 首版运维手册 | 1.0 | 8 |
| 10 | Mode B：桶初始化 + CDC → Paimon | 1.25 | 1,7,8 |
| 11 | Mode B：Paimon → Doris + 回补 | 1.5 | 10 |
| 12 | 双模式切换 + 文档补全 | 1.25 | 8,11 |
| 13 | 架构文档/环境样例/默认关闭验收 | 1.0 | 全部 |

合计约 **14.5 人日**；全部为 P2 backlog（不阻塞 v1.6 主线，需另行立项）。实施顺序：1→2→3→4→5→6→7→8→9→10→11→12→13；Task 10 的 Paimon 桶初始化依赖 MinIO/S3 可用（本地测试用 fake storage 单测，真实联调在 Compose 环境）。
