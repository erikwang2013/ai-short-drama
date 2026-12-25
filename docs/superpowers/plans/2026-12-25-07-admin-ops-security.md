# 07 Admin / Ops / Security Implementation Plan（W7–W9）

> Executor: superpowers:executing-plans / subagent-driven-development。总纲见 `2026-12-25-ai-short-drama-mvp.md`。
> Spec: `docs/api.md` §11、`docs/celery-tasks.md` Beat / 测试门禁、`docs/pm-additions*.md` 第 6 节验收清单、`docs/plan.md` §6（W7–W9）。

### Task O1: 运营后台 API（租户/任务/熔断/break-glass/审计/毛利）

**Files:**
- Create: `backend/app/modules/generation/circuit_breaker.py`, `backend/app/modules/admin/{__init__.py,service.py,router.py}`, `backend/tests/integration/test_admin_ops.py`
- Modify: `backend/app/core/permissions.py`（`get_tenant_id` 允许平台管理员在有效 break-glass 授权下访问）、`backend/app/modules/generation/text_call.py` / `keyframe_service.py` / `video_service.py`（候选调用前检查 `is_open`，成功/失败调 `record_success/record_failure`）、`backend/app/main.py`

**Interfaces:**
- Consumes: M2（`require_platform_admin`）、G1/G2、F11（audit）、G8
- Produces:
  - `circuit_breaker.py`：Redis 键 `cb:{provider_model_id}`（TTL 冷却 60s）；`is_open(pmid) -> bool`、`record_failure(pmid)`（连续失败 ≥3 或最近一次 transient → open 60s）、`record_success(pmid)`（清 key）、`set_state(pmid, "open"|"close")`
  - 端点（全部 `require_platform_admin`）：`GET /api/v1/admin/tenants?q=`、`GET /admin/tenants/{id}/usage`；`POST /admin/tenants/{id}/freeze` / `unfreeze`（`tenant.status='suspended'|'active'` + audit）；`POST /admin/tenants/{id}/break-glass {reason, ttl_minutes≤60}`（Redis `bg:{admin_user_id}:{tenant_id}` TTL，写 audit `admin.break_glass`；平台管理员在有效期内可带 `X-Tenant-Id` 访问租户 API，每次首次访问写 audit）；`GET /admin/tasks?status=failed`、`POST /admin/tasks/{id}/redispatch`（shot 阶段 kind → 走对应 builder 建新任务；script/storyboard/subtitle/continuity → 重置原 task 为 queued + 入队同名任务）、`POST /admin/tasks/{id}/cancel`；`GET /admin/model-routes`…（M2/M4 已有）；`POST /admin/circuit-breakers/{provider_model_id}/{state: open|close}` + `GET /admin/circuit-breakers`；`GET /admin/audit-logs?action=&target_type=&target_id=&from=&to=`（cursor，只读）；`GET /admin/costs?from=&to=` → 按日/供应商/模型汇总 `cost_amount`、`credits`、`margin`
- [ ] **Step 1: 写失败测试** `test_admin_ops.py`：非平台用户访问 `/admin/*` 403；freeze 后该租户创建任务 403 `TENANT_FROZEN`、unfreeze 恢复；平台管理员无 break-glass 带 `X-Tenant-Id` 访问项目 → 403 `BREAK_GLASS_REQUIRED`，break-glass 后可以并写审计、过期失效；redispatch failed keyframe 任务 → 新任务入队；cancel 走 G2；circuit breaker open 后 `resolve/first candidate` 被跳过（调用记录中无该候选），close 恢复；audit-logs 过滤与 cursor；costs 聚合与 `generation_attempt` 一致。
- [ ] **Step 2: 跑失败**：`cd backend && uv run pytest tests/integration/test_admin_ops.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_admin_ops.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: admin ops api with freeze, break-glass, redispatch and circuit breaker"`

### Task O2: 定时任务（reaper / purge / 月度发放）

**Files:**
- Create: `backend/app/workers/tasks/maintenance.py`, `backend/app/workers/tasks/billing_jobs.py`, `backend/tests/integration/test_beat_jobs.py`
- Modify: `backend/app/workers/celery_app.py`（beat schedule：`workers.reap_stale_tasks` 120s、`maintenance.purge_soft_deleted` 86400s、`billing.grant_monthly_credits` 86400s）

**Interfaces:**
- Consumes: G1/G2、A1/A2（Upload）、F6、G9（storage cleanup 已独立）
- Produces:
  - `reap_stale_tasks(now) -> dict`：① `generation_task.status='running'` 且 `started_at < now - 2×队列timeout` → `fail_task(transient)` + 回退镜头（`failed_stage`）+ `release_hold` + notify；② `generation_attempt.status='running'` 且 `deadline_at < now` → attempt failed(transient)（若 task 还 running → task failed + 回退 + release）；③ `upload.status='scanning'` 且 `updated_at < now-10min` → rejected `scan_timeout`；④ 安全网：task 终态但仍有 `held` 的 hold → release
  - `purge_soft_deleted(now, retention_days=30) -> dict`：物理删除 `deleted_at < now-retention` 的 project/episode/scene/shot/asset（按外键顺序），删除关联 MinIO 对象，逐租户写 audit `maintenance.purge`
  - `grant_monthly_credits(now) -> int`：对 `subscription.status in ('active','trialing')` 且 `period_end <= now`：滚动 `period_start/period_end`（+1 月）、按 `plan.monthly_credits` 写 `credit_ledger(grant)` + 增加 `billing_account.credit_balance`、重置/滚动 `quota_usage.period_start`；同租户同 period 不重复发（幂等：查 ledger grant note=`period:{start}` 是否存在）
- [ ] **Step 1: 写失败测试** `test_beat_jobs.py`：stale running task（started_at 调早）→ failed + shot 回退 + hold released；超时 attempt 同理；scanning upload 超 10min → rejected；终态 task 的遗留 hold 被释放；purge：31 天前软删 shot 被物理删除且对象删除、29 天前保留；grant：到期订阅滚动周期 + ledger grant + 余额增加，重复执行不重复发放（幂等）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_beat_jobs.py -v` → FAIL。
- [ ] **Step 3: 实现**（时钟通过参数 `now` 注入，便于测试；timeout 常量从 celery 配置读取）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_beat_jobs.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: reaper, soft-delete purge and monthly credit grant jobs"`

### Task O3: 可观测性（结构化日志 / trace 透传 / 指标 / Sentry 脱敏）

**Files:**
- Create: `backend/app/core/observability.py`, `backend/app/core/logging.py`, `backend/tests/unit/test_observability.py`
- Modify: `backend/app/main.py`、`backend/app/workers/celery_app.py`（`task_prerun`/`task_postrun` 绑定 request_id/trace_id；`publish` 等日志用绑定上下文）、`backend/app/core/middleware.py`（request_id 写入 contextvar）

**Interfaces:**
- Consumes: F10（`RequestIdMiddleware`）、F7（Celery 任务参数带 request_id header）
- Produces:
  - `logging.configure_logging()`：structlog JSON（`timestamp, level, service, request_id, trace_id, event, **fields`），生产/测试统一 JSON；`bind_context(**kwargs)` / `get_trace_id()`
  - `observability.setup_observability(app)`：`OTEL_ENABLED` 时初始化 OTel（FastAPI/SQLAlchemy/httpx/Celery instrumentation；关闭 SQL 参数与请求体采集）；`prometheus_client` 指标：`task_created_total{kind}`、`task_succeeded_total{kind}`、`task_failed_total{kind,error_code}`、`task_duration_seconds`、`provider_call_duration_seconds{provider,model,outcome}`、`credit_consumed_total`；`GET /metrics`（仅内网/允许时暴露）；Sentry：`send_default_pii=False`、`max_request_body_size="never"`、`before_send` 删除 `request.data/headers/Authorization/token/prompt/input_snapshot`
  - Celery：任务入队时把 `request_id` 写入 `headers`；worker `task_prerun` 绑定 contextvars 并起 task span；`/healthz` 已存在、新增 `GET /readyz`（DB `SELECT 1`）
- [ ] **Step 1: 写失败测试** `test_observability.py`：日志为 JSON 且含 `request_id`；`request_id` 从 HTTP 传到任务（eager 任务日志断言）；`sentry_before_send` 剥离 Authorization/token/prompt；OpenAPI/路由含 `/readyz`、`/metrics`；指标计数器在一次通知/任务后增加（用 prometheus `REGISTRY.get_sample_value` 断言）；`OTEL_ENABLED=false` 时 setup 不抛错。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/unit/test_observability.py -v` → FAIL。
- [ ] **Step 3: 实现**（依赖：`structlog`, `prometheus-client`, `sentry-sdk[fastapi]`, `opentelemetry-*` 可选装）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/unit/test_observability.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: structured logging, metrics, tracing and sentry scrubbing"`

### Task O4: 备份恢复脚本、Dockerfile 与运维 Runbook

**Files:**
- Create: `backend/Dockerfile`, `deploy/scripts/backup.sh`, `deploy/scripts/restore.sh`, `deploy/scripts/verify_backup.sh`, `docs/ops/runbook.md`, `backend/tests/architecture/test_deploy_artifacts.py`
- Modify: `deploy/compose/docker-compose.yml`（`api`/`worker-*` 用构建的同一镜像不同 command；image digest 固定）

**Interfaces:**
- Consumes: F2 compose、G9 `storage.reconcile`
- Produces:
  - `Dockerfile`：多阶段；运行时非 root 用户 `app`；`uv sync --no-dev`（lock 文件不入库）；固定 `jellyfin-ffmpeg` 镜像或 apt 版本（digest/version 写明）；安装 `fonts-noto-cjk`；`HEALTHCHECK` 调 `/healthz`
  - `backup.sh`：`pg_dump -Fc` 或 pgBackRest（按 `BACKUP_MODE`）+ `mc mirror`/`restic` 备份 MinIO + 校验产物清单；`restore.sh`：先恢复 PG、再恢复 MinIO、最后调用 `python -m scripts.storage_reconcile` 输出 missing/orphan；`verify_backup.sh`：在临时库 `pg_restore --list` 校验
  - `docs/ops/runbook.md`：备份/恢复顺序与演练步骤（每周）、`storage.reconcile` 用法、密钥轮换（JWT kid、provider credential key_version、SOPS/age）、故障处理（队列积压、熔断、冻结租户、遗留 hold）、上线检查清单
- [ ] **Step 1: 写失败测试** `test_deploy_artifacts.py`：Dockerfile 含 `USER app`（非 root）、无 `:latest` 基础镜像或已用 digest、安装字体与 ffmpeg；compose 服务使用同一镜像名且 worker 按队列分 command；runbook 含「备份」「恢复」「密钥轮换」「storage.reconcile」章节；backup/restore 脚本通过 `bash -n` 语法检查且 `--help` 退出 0。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/architecture/test_deploy_artifacts.py -v` → FAIL。
- [ ] **Step 3: 实现**（备份脚本参数化 `PG_URL`/`S3_*`/`BACKUP_DIR`，不在脚本里写死密钥）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/architecture/test_deploy_artifacts.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend/Dockerfile deploy/scripts docs/ops && git commit -m "chore: container image, backup/restore scripts and ops runbook"`

### Task O5: 安全测试套件（跨租户 / 权限矩阵 / 攻击用例 / 并发 / 载荷卫生）

**Files:**
- Create: `backend/tests/security/conftest.py`, `test_authz_matrix.py`, `test_cross_tenant_idor.py`, `test_rls_pool_leak.py`（API 级并发互补 F6 集成用例）, `test_upload_attacks.py`, `test_xff_and_ratelimit.py`, `test_jwt_tamper.py`, `test_soft_delete_scope.py`, `test_payload_hygiene.py`, `test_hold_shortfall_and_stale.py`（整合/补齐，已散落各处的逻辑保留单测）
- Modify: `.github/workflows/ci.yml`（PR 跑 `tests/security` 核心集；夜间全量含 `-m slow` 上传攻击/ffmpeg）、`backend/pyproject.toml`（pytest markers：`ffmpeg`, `e2e`, `slow`）

**Interfaces:**
- Consumes: 全部后端任务
- Produces: 可重复运行的安全回归套件，覆盖 `docs/pm-additions.md` / `r2` / `r3` / `r4` 第 6 节全部验收项；`conftest.py` 提供 `tenant_a_client`, `tenant_b_client`, `platform_admin_client`, `make_user(role)` fixture

- [ ] **Step 1: 写失败测试**（逐文件）：
  - `test_authz_matrix.py`：枚举 `app.routes`，对每个含 `{id}` 的业务路由，用 viewer/reviewer/editor/producer/admin/owner 分别调用并断言与矩阵一致（越权 403/404）；未认证 401。
  - `test_cross_tenant_idor.py`：A 租户创建 project/episode/scene/shot/asset/task/review/comment/upload 后，用 B 租户 token 访问全部 GET/PATCH/DELETE → 404。
  - `test_upload_attacks.py`：伪装 MIME、SVG/HTML、zip bomb（小压缩大声明）、超大尺寸图片、HTML 内容 → rejected/422；未 ready 上传不能作 ref_image。
  - `test_xff_and_ratelimit.py`：伪造 XFF 不绕过按 IP 限流（全局 IP 限流与登录限流）；可信代理 XFF 生效；429 带 `Retry-After`。
  - `test_jwt_tamper.py`：`alg=none`、错误 `aud/iss`、过期、篡改 payload → 401；改密后旧 token 401。
  - `test_soft_delete_scope.py`：每类资源软删后按 ID 404、不可被生成/绑定/渲染引用，`/trash` 与 `restore` 需权限。
  - `test_payload_hygiene.py`：触发事件/通知/审计后序列化整表 JSON，断言不含 `/media/` 签名 URL、`token=`、邮箱等 PII。
  - `test_hold_shortfall_and_stale.py`：20 并发预扣不超扣；实际 > hold 余额为负并阻断下一任务；stale 结果不推进状态；重复 Idempotency-Key 异 payload 409。
- [ ] **Step 2: 跑失败 / 补实现缺口**：`uv run pytest tests/security -v`；若暴露缺口在对应模块修复（不新开任务）。
- [ ] **Step 3: 更新 CI**：PR 必跑 `tests/security -m "not slow"`；夜间 `-m slow` + `pip-audit`/`gitleaks`；确保 `test_payload_hygiene`、`test_xff_and_ratelimit`、`test_cross_tenant_idor` 进 PR。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/security -v` 全绿；`uv run pytest -m "not slow" -q` 全绿。
- [ ] **Step 5: 提交**：`git add backend/.github? backend/tests/security .github/workflows/ci.yml backend/pyproject.toml && git commit -m "test: security regression suite and ci enforcement"`（注意路径：`.github/workflows/ci.yml` 在仓库根）

### Task O6: 新手 Seed（示例项目/预置资产）与默认数据脚本

**Files:**
- Create: `backend/app/modules/project/onboarding.py`, `backend/scripts/seed_demo.py`, `backend/tests/integration/test_onboarding.py`
- Modify: `backend/app/modules/auth/service.py`（`register` 末尾调用 `onboarding.seed_demo_tenant(session, tenant_id, user.id)`，失败不影响注册但记日志）

**Interfaces:**
- Consumes: P1–P4、A4–A6、P5（结构化数据）
- Produces:
  - `onboarding.seed_demo_tenant(session, tenant_id, user_id) -> ProjectData`：幂等（若租户已存在 name=`示例短剧` 未删项目 → 直接返回）；创建预置资产（character `主角-林夏`/`配角-周野`，无 real_person、带 ref_image? 无参考图也行；style `竖屏都市` attributes.prompt；scene 资产 `咖啡馆`）、project（default_style 指向 style）、episode（script_raw 示例剧本、script_status='confirmed'、structured_script 合法 JSON）、3 个 scene、6 个 shot（结构化字段 + `shot_dialogue` 行，已绑定资产、`status='assets_bound'`）
  - `backend/scripts/seed_demo.py`：CLI 给指定租户补 seed；`scripts/seed_models.py` 已在 M6
- [ ] **Step 1: 写失败测试** `test_onboarding.py`：注册新用户后自动出现 `示例短剧` 项目（1 集 3 场景 6 镜头 4 资产，shot 状态 `assets_bound`，dialogue 行存在）；再次调用 seed 幂等（数量不变）；register 失败回滚不留下半个 demo（同事务）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_onboarding.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_onboarding.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: onboarding demo project seed"`

### Task O7: E2E 验收链路（mock providers，全链路）

**Files:**
- Create: `backend/tests/e2e/conftest.py`, `backend/tests/e2e/test_mvp_flow.py`, `docs/ops/acceptance.md`
- Modify: `backend/tests/conftest.py`（e2e fixture：`TestClient` + `CELERY_TASK_ALWAYS_EAGER=1` + mock adapters 路由 seed：e2e 专用 provider 使用 `*_mock` adapter；ffmpeg 可用时跑渲染，否则 skip 渲染断言并标记）

**Interfaces:**
- Consumes: 全部后端任务
- Produces: 单条测试 `test_mvp_flow`（标记 `e2e`）串联：register（demo 种子）→ login → POST 项目/剧集 → 导入剧本 → structure → confirm → storyboard generate → upload presign（POST 到 MinIO 测试端点）→ complete → upload.scan（同步执行）→ 创建角色/场景资产+版本+consent → bind-assets → preflight(generate) 无 blocker → keyframe generate（同步执行 worker service）→ video submit + 手动 `poll_due_attempts()` ×2 + finalize（同步执行）→ tts（同步）→ continuity check（同步）→ review approve → preflight(render) → render（同步跑 ffmpeg）→ `GET /render-jobs/{id}/download` 302 且 `/media` 可下载；断言各步骤状态与账本（hold 全部 settled、ledger 条数与任务匹配、余额正确、无负余额）；`docs/ops/acceptance.md` 把 `docs/pm-additions*.md` 第 6 节 + 架构评审验收清单映射到测试文件/用例名。

- [ ] **Step 1: 写失败测试** `test_mvp_flow.py`（初始 FAIL：缺 fixture/流程串接）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/e2e -v` → FAIL。
- [ ] **Step 3: 实现 e2e fixture 与流程串联**（eager 模式下「入队」即同步执行；两段式手动调 `poll_due_attempts`；`ffmpeg` 缺失时渲染步骤 `pytest.skip`）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/e2e -v` PASS（CI 容器含 ffmpeg 时全量跑）。
- [ ] **Step 5: 提交**：`git add backend/tests/e2e docs/ops/acceptance.md && git commit -m "test: end-to-end mvp acceptance flow"`；`ruff`、`mypy` 通过。
