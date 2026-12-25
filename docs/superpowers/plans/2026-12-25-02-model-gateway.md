# 02 Model Gateway Implementation Plan（W1–W2）

> Executor: superpowers:executing-plans / subagent-driven-development。总纲见 `2026-12-25-ai-short-drama-mvp.md`。
> Spec: `docs/model-gateway.md`、`docs/schema.sql`（provider/provider_model/provider_credential/model_route/model_price/generation_task/generation_attempt）、`docs/api.md` §2/§11、`docs/celery-tasks.md`「模型路由与 fallback」。

### Task M1: Adapter 协议、注册表、Mock Adapter 与 SSRF 安全 HTTP 客户端

**Files:**
- Create: `backend/app/providers/__init__.py`, `backend/app/providers/base.py`, `backend/app/providers/registry.py`, `backend/app/providers/http.py`, `backend/app/providers/adapters/__init__.py`, `backend/app/providers/adapters/mock.py`, `backend/tests/unit/test_registry.py`, `backend/tests/unit/test_ssrf_http.py`

**Interfaces:**
- Consumes: F1（`Settings`）、F6（Provider/ProviderModel 模型）
- Produces:
  - `base.py`：`TextReq(prompt, params, system=None)`、`ImageReq(prompt, negative_prompt, ref_images: list[bytes], params)`、`VideoReq(prompt, keyframe: bytes, ref_images, duration_s, params)`、`TtsReq(text, voice, params)`、`ProviderResult(content: bytes|str, raw: dict, duration_ms: int, cost_amount: Decimal, meta: dict)`、`SubmitResult(provider_job_id: str)`、`PollResult(status: Literal["pending","succeeded","failed"], error_code: str|None=None, error: str|None=None)`、`ModerationResult(passed: bool, categories: list[dict], raw: dict)`、`ProviderError(code: Literal["transient","content","invalid"], message: str, retryable: bool)`、`ProviderAdapter` Protocol（master 共享接口 + `supported_kinds: set[str]`，每个 adapter `__init__(self, runtime: ProviderRuntime)`，`ProviderRuntime(provider_code, adapter, base_url, config, model_key, secret: str | None, http: SafeHttpClient)`)
  - `registry.py`：`ADAPTERS: dict[str, type[ProviderAdapter]]`（初始：`llm_mock`, `image_mock`, `video_mock`, `tts_mock`, `moderation_mock`, `openai_compatible`, `image_default`, `video_default`, `tts_default` 后四个在 M6 接真实实现，先注册 mock 映射）、`get_adapter_class(key) -> type`（未知抛 `AppError("INVALID_ADAPTER", 422)`）
  - `http.py`：`validate_public_url(url) -> tuple[str, str]`（仅 https，解析 A/AAAA，全部 IP 必须为公网——拒私网/回环/链路本地/`169.254.169.254`/ULA；否则 `ProviderError("invalid", ..., retryable=False)`）；`SafeHttpClient(timeout_s, resolver=...)`：每次请求用校验过的 IP 直连并带原 Host/SNI，`follow_redirects=False`，超时，返回 httpx.Response
  - `adapters/mock.py`：`MockLLMAdapter.generate_text` 按 prompt 返回确定性 JSON 字符串；`MockImageAdapter.generate_image` 返回 1x1 PNG 字节；`MockVideoAdapter`：`submit_video` 返回 `job-<uuid>`，`poll` 前 1 次 pending 之后 succeeded，`fetch` 返回内置小 mp4 字节（fixture `backend/tests/fixtures/mock.mp4`）；`MockTtsAdapter` 返回小 WAV 字节；`MockModerationAdapter.moderate`：文本含 `BLOCK` → `passed=False`

- [ ] **Step 1: 写失败测试**：
  - `test_registry.py::test_unknown_adapter_rejected`、`test_mock_adapters_implement_protocol`（`isinstance` 结构检查 + 各 mock 基本调用）。
  - `test_ssrf_http.py::test_rejects_http_private_loopback_metadata`（`http://…`、`127.0.0.1`、`10.0.0.5`、`169.254.169.254`、`::1` 全部拒绝）；`test_dns_rebinding_rejected`（mock resolver 返回 `[1.2.3.4, 10.0.0.1]` → 拒绝）；`test_redirects_not_followed`（mock transport 返回 302 → 结果 302 不跟随）；`test_pins_validated_ip_and_preserves_host`（断言 transport 收到 IP 地址连接 + `Host` 原域名）。
- [ ] **Step 2: 跑失败**：`cd backend && uv run pytest tests/unit/test_registry.py tests/unit/test_ssrf_http.py -v` → FAIL。
- [ ] **Step 3: 实现**（HTTP 客户端可用 `httpx.HTTPTransport` 自定义网络后端或 `httpcore` 连接 hook；把 `validate_public_url` 做成纯函数便于测试）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/unit/test_registry.py tests/unit/test_ssrf_http.py -v` PASS；`ruff`、`mypy` 通过。
- [ ] **Step 5: 提交**：`git add backend/app/providers backend/tests && git commit -m "feat: provider adapter protocol registry mock adapters and ssrf-safe http"`

### Task M2: Provider / ProviderModel / ModelPrice 后台 CRUD

**Files:**
- Create: `backend/app/modules/generation/schemas.py`, `backend/app/modules/generation/admin_router.py`, `backend/app/modules/generation/service.py`, `backend/tests/integration/test_model_admin.py`
- Modify: `backend/app/core/config.py`（新增 `PLATFORM_ADMIN_EMAILS: str = ""`）、`backend/app/core/permissions.py`（新增 `require_platform_admin`：`user.email in settings.PLATFORM_ADMIN_EMAILS`，否则 403）、`backend/app/main.py`（挂 `/api/v1/admin` 路由）

**Interfaces:**
- Consumes: M1（`get_adapter_class`）、F9（`require_permission`/`audit`）
- Produces:
  - 端点（全部要求 `require_platform_admin`）：`GET/POST /api/v1/admin/providers`、`PATCH /admin/providers/{id}`、`POST /admin/providers/{id}/test`（连通性：构造 adapter 调 `generate_text` 之外的轻量探测或 mock `ping`；成功 `{ok:true}`，失败 `{ok:false, error}`，401/403 类错误透传 message）、`GET/POST /admin/providers/{id}/models`、`PATCH /admin/provider-models/{id}`、`GET/POST /admin/model-prices`、`PATCH /admin/model-prices/{id}`
  - `schemas.py`：`ProviderCreate/Update`（code, name, adapter, base_url?, credential_ref?, config, enabled）、`ProviderModelCreate/Update`（model_key, display_name, kind, capabilities, defaults, params_schema, enabled）、`ModelPriceCreate`（provider_model_id, unit, unit_price, credit_rate, currency, effective_from）
  - `service.py`：`effective_price(session, provider_model_id, at: datetime | None = None) -> ModelPrice`（`effective_from <= at` 的最新一条，无则 `AppError("NO_PRICE", 409)`）；`provider_model_snapshot(pm) -> dict`
  - 校验：`adapter` 必须存在于 `ADAPTERS`；`base_url` 非空时必须过 `validate_public_url` 的静态部分（https + 公网解析）；`kind ∈ {llm,keyframe,video,tts,moderation}`；`params_schema` 必须是合法 JSON Schema；`unit_price ≥ 0`、`credit_rate ≥ 0`；重复 code / (provider_id, model_key) → 409 `CONFLICT`

- [ ] **Step 1: 写失败测试** `test_model_admin.py`：非平台邮箱访问 `/admin/providers` → 403；创建 provider（adapter 未知 → 422；http base_url → 422）；`POST /admin/providers/{id}/test` 对 mock adapter 返回 `{ok:true}`、对缺凭据的 real adapter 返回 `{ok:false}`；创建 provider_model + 非法 kind → 422；创建两条 price（`effective_from` 不同）`effective_price` 按时间取对应版本；重复 code → 409；每次变更写 `audit_log`（action `model.*`）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_model_admin.py -v` → FAIL。
- [ ] **Step 3: 实现**（Pydantic 白名单，禁止客户端写 `id/created_at`）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_model_admin.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: provider, model and price admin crud with effective pricing"`

### Task M3: 凭据管理（平台引用 + 租户 BYOK，密文只写不读）

**Files:**
- Create: `backend/app/core/kms.py`, `backend/app/modules/generation/credential_service.py`, `backend/tests/integration/test_credentials.py`, `backend/tests/unit/test_kms.py`
- Modify: `backend/app/core/config.py`（`CREDENTIAL_ENC_KEY: str`，base64 32 字节）、`backend/app/modules/generation/admin_router.py`（`GET/POST/DELETE /admin/credentials` 平台凭据）、新建 `backend/app/modules/tenant/model_router.py` 或在 tenant router 增补租户 BYOK 端点

**Interfaces:**
- Consumes: F9（`resolve_entitlements` 的 `features.byok`）、M2
- Produces:
  - `kms.py`：`encrypt_secret(plaintext: str, key_version: int = 1) -> str`（AES-256-GCM，格式 `v{ver}:{b64(nonce+cipher)}`）、`decrypt_secret(cipher: str) -> str`、`key_version() -> int`（先本地 key；KMS/Vault 接口留 `KeyProvider` Protocol）
  - `credential_service.py`：`get_active_credential(session, tenant_id, provider_id) -> ProviderCredential | None`（租户优先）、`decrypt_credential(cred) -> str`、`resolve_credential_secret(session, tenant_id, provider) -> str | None`（BYOK → `provider.credential_ref`（`env:NAME` 读 env / `vault:` 暂不支持 → None））、`credential_masked(row) -> dict`（只返回 `id/name/status/provider_id/last4`）
  - 端点：`GET/POST /api/v1/tenants/current/provider-credentials`、`DELETE /api/v1/tenants/current/provider-credentials/{id}`（吊销=`status='revoked'`）
- [ ] **Step 1: 写失败测试**：`test_kms.py::test_encrypt_decrypt_roundtrip_and_tamper_fails`、`test_key_version_prefix`；`test_credentials.py`：无 `byok` feature 创建 → 403；创建后响应不含明文（grep secret 值不在响应 JSON）；DB 里 `secret_cipher` 不含明文；吊销后 `get_active_credential` 为 None；有租户 active 凭据时 `resolve_credential_secret` 返回租户密钥，否则返回平台 `env:` 引用值；`last_used_at` 在解析后更新（异步允许）。
- [ ] **Step 2: 跑失败**：两条 pytest FAIL。
- [ ] **Step 3: 实现**（`provider_credential` RLS 已由 F6 建好：platform null + tenant 自有）。
- [ ] **Step 4: 跑通过**：两条命令 PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: provider credentials with encrypted byok"`

### Task M4: 路由 CRUD、`resolve_candidates` 与路由预览

**Files:**
- Create: `backend/app/modules/generation/route_resolver.py`, `backend/app/modules/generation/route_router.py`, `backend/tests/integration/test_route_resolution.py`, `backend/tests/unit/test_params_merge.py`
- Modify: `backend/app/modules/generation/admin_router.py`（`/admin/model-routes*`）、`backend/app/main.py`

**Interfaces:**
- Consumes: M1（`validate` helpers）、M2（`effective_price`）、M3（凭据解析）、F9（entitlements `custom_model_route`/`byok`）
- Produces:
  - `RouteCandidate` dataclass（master 定义；`credential_id: UUID | None`、`unit_price`、`credit_rate`、`params`、`capabilities`、`adapter`、`provider_config`）
  - `resolve_candidates(session, tenant_id, kind, purpose, request_params) -> list[RouteCandidate]`：
    1. 取 `model_route`（enabled，`kind`/`purpose`，`tenant_id = tid OR null`）；若该租户对该 `(kind,purpose)` 有启用路由 → **只用租户链**，否则用全局链；按 `priority ASC`
    2. 跳过 `provider_model.enabled=false` / `provider.enabled=false` 的候选
    3. `request_params` 先按 `provider_model.params_schema` 校验（`jsonschema`，未知属性拒绝 → `AppError("INVALID_PARAMS", 422)`）；合并 `defaults ← route.params ← request_params`
    4. `capabilities` 校验（`max_duration_s`/`aspects`/`max_ref_images`/`max_chars`），不满足 → 跳过并记录 `skip_reason`
    5. 附 `effective_price` 与租户/平台凭据 id；无候选 → `AppError("NO_ROUTE", 409)`
  - `preview_route(session, tenant_id, kind, purpose) -> list[dict]`（候选 + 合并参数 + 单价 + skipped 原因）
  - 端点：`GET/POST /api/v1/admin/model-routes`、`PATCH/DELETE /admin/model-routes/{id}`、`GET /admin/model-routes/preview?kind=&purpose=&tenant_id=`；租户 `GET/PUT /api/v1/tenants/current/model-routes`（需 `features.custom_model_route`，否则 403）
  - 路由变更后调用 `invalidate_entitlements(tenant_id)` 同款缓存失效（Redis key `routes:{tenant}:{kind}:{purpose}`，TTL 60s，写入/删除时 bump `routes:ver:{tenant}`）

- [ ] **Step 1: 写失败测试**：
  - `test_params_merge.py`：defaults/route/request 三层覆盖顺序；未知参数 422；`params_schema` 范围校验（如 `size` enum）。
  - `test_route_resolution.py`：priority 排序；租户有链时完全覆盖全局；disabled provider/model 被跳过；`duration=20 > max_duration_s=10` 被跳过且 preview 有原因；无候选 → 409 `NO_ROUTE`；无 `custom_model_route` feature 写租户路由 403；`GET /models/catalog` 之外的路由缓存 60s 内命中、变更后失效。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/unit/test_params_merge.py tests/integration/test_route_resolution.py -v` → FAIL。
- [ ] **Step 3: 实现**（`jsonschema>=4` 加入依赖）。
- [ ] **Step 4: 跑通过**：两条命令 PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: model routes resolution, params merge and preview"`

### Task M5: 任务/attempt 原语、`call_text`（含 transient fallback）与直接扣费

**Files:**
- Create: `backend/app/modules/generation/task_service.py`, `backend/app/modules/billing/__init__.py`, `backend/app/modules/billing/service.py`, `backend/app/modules/generation/text_call.py`, `backend/tests/integration/test_task_primitives.py`, `backend/tests/integration/test_text_call.py`
- Modify: `backend/app/providers/registry.py`（`build_adapter(session, runtime)` 组装 `SafeHttpClient` 与解密凭据）

**Interfaces:**
- Consumes: M1–M4、F6（GenerationTask/GenerationAttempt/BillingAccount/CreditLedger 模型）
- Produces:
  - `task_service.py`：
    - `compute_idempotency_hash(payload: dict) -> str`（sha256 规范 JSON）
    - `create_task(session, *, tenant_id, project_id, episode_id=None, shot_id=None, kind, purpose, prompt=None, negative_prompt=None, params=None, input_snapshot: dict, candidates: list[RouteCandidate], idempotency_key: str | None = None, created_by=None) -> tuple[GenerationTask, bool]`：幂等（同 key 同 hash 返回已有 `(task, False)`；同 key 异 hash → 409 `IDEMPOTENCY_CONFLICT`）；`one_active` 唯一冲突 → 409 `TASK_ALREADY_ACTIVE`；写 `provider=候选[0].provider_code`、`model=候选[0].model_key`、`input_snapshot`（含 `candidates` 的 provider_model_id 顺序 + 合并 params + 单价 + 调用方给的 `shot_rev` 等）
    - `claim_task(session, task_id) -> GenerationTask | None`：CAS `UPDATE … SET status='running', attempt=attempt+1, started_at=now() WHERE id=:id AND status='queued' RETURNING *`
    - `start_attempt(session, task, candidate, request_meta) -> GenerationAttempt`（`attempt_no = task.current_attempt_no + 1`，更新 task.current_attempt_no，状态 running）
    - `finish_attempt(session, attempt, *, status, cost_amount, cost_credits=0, duration_ms=None, error_code=None, error=None, raw_key=None, provider_job_id=None)`
    - `fail_task(session, task, *, error_code, error)` / `succeed_task(session, task, *, output: dict)`（汇总 `cost_amount = sum(attempts)`、`cost_credits = sum(attempts.cost_credits)`）
  - `billing/service.py`（G1 扩展）：`available_credits(session, tenant_id) -> Decimal`（`credit_balance − sum(held)`，锁 `billing_account` 行可选）；`consume_direct(session, *, tenant_id, task_id, credits, amount, project_id=None, episode_id=None, shot_id=None) -> CreditLedger`（锁 `billing_account`；余额不足 → `AppError("INSUFFICIENT_CREDITS", 402)`；写 `credit_ledger(kind='consume')` 唯一约束兜底；更新 balance）
  - `text_call.py`：`call_text(session, *, tenant_id, project_id, episode_id, task_kind, purpose, prompt, params=None, idempotency_key=None, created_by=None) -> TextCallResult(content: str, raw: dict, task: GenerationTask)`：`resolve_candidates` → `create_task` → `run_text_task(session, task)`。`run_text_task(session, task) -> TextCallResult`：若 task 仍 queued 先 `claim_task`；按 task.input_snapshot 的候选最多 2 次 fallback：`start_attempt` → `build_adapter` → `generate_text`（`transient` 记 failed attempt 继续；`content`/`invalid` 立即失败）→ 成功记 `ProviderResult`（`cost_amount`、估算 `cost_credits = cost_amount * credit_rate`）→ `consume_direct` → `succeed_task`；全失败 `fail_task` 后抛 `AppError("GENERATION_FAILED", 502)`
  - 供 Celery 任务复用模式：API 侧 `create_task(...)` 入队 `task_name(task_id)`；worker 侧 `claim_task` + `run_text_task(session, task)`（P5/P6 用此模式，不重复建 task）

- [ ] **Step 1: 写失败测试**：
  - `test_task_primitives.py`：同 key 同 payload 返回同一 task 且 `created=False`；同 key 异 payload → 409 `IDEMPOTENCY_CONFLICT`；同 shot+kind 第二次 create → 409 `TASK_ALREADY_ACTIVE`；`claim_task` 两次只有第一次成功；`fail_task` 汇总 attempts 成本。
  - `test_text_call.py`：mock adapter 第一次抛 `ProviderError("transient")`、第二次成功 → 2 条 attempt、task 记录最终候选、`cost_amount/credits` 汇总、ledger 一条 consume、余额减少；`content` 错误不 fallback（1 条 attempt）且抛 `GENERATION_FAILED`；余额不足 → 402 且不调 provider。
- [ ] **Step 2: 跑失败**：两条 pytest FAIL。
- [ ] **Step 3: 实现**（`input_snapshot` 里存候选链：`[{"provider_model_id": ..., "provider_code": ..., "model_key": ..., "params": {...}, "unit_price": ..., "credit_rate": ...}]`；`build_adapter` 用候选 provider 配置 + `resolve_credential_secret`）。
- [ ] **Step 4: 跑通过**：两条命令 PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: generation task/attempt primitives, text call fallback and direct billing"`

### Task M6: 模型目录 API、默认 Provider/Route/Price Seed 与真实 Adapter 占位

**Files:**
- Create: `backend/scripts/seed_models.py`, `backend/app/providers/adapters/openai_compatible.py`, `backend/app/providers/adapters/defaults.py`, `backend/tests/integration/test_models_catalog_seed.py`
- Modify: `backend/app/modules/generation/route_router.py`（`GET /api/v1/models/catalog?kind=`）

**Interfaces:**
- Consumes: M1–M5、F6、F9
- Produces:
  - `seed_models.py`（幂等 upsert）：4 个 provider（`llm_default`/`image_default`/`video_default`/`tts_default`；adapter 分别 `openai_compatible`/`image_default`/`video_default`/`tts_default`，`base_url=https://<name>.example.invalid`，`credential_ref=env:*_API_KEY`）、4 个 provider_model（capabilities/defaults 同 `docs/schema.sql` seed）、7 条全局 model_route（priority 100）、4 条 `model_price`（示例价：llm 0.002/1k_tokens×100 credits、image 0.20×100、video 0.50/second×100、tts 0.02/1k_tokens×100，`effective_from=now()-1d`）
  - `GET /api/v1/models/catalog?kind=`（登录用户）→ `[{provider_code, provider_name, model_key, display_name, kind, capabilities, defaults, unit_price, credit_rate, currency, price_effective_from}]`（仅 enabled，带当前生效价）
  - 真实 adapter 占位：`OpenAICompatibleAdapter.generate_text` 用 `SafeHttpClient` 调 `{base_url}/chat/completions`（OpenAI 兼容 schema），未配置 key 时抛 `ProviderError("invalid", "missing credential")`；`image_default`/`video_default`/`tts_default` 类继承 mock 行为并在文件头标注 `shortcut: 真实供应商实现待商务确认后替换，接口不变`（`docs/plan.md` §10）

- [ ] **Step 1: 写失败测试** `test_models_catalog_seed.py`：运行 `seed_models` 两次无重复且数量不变（4/4/7/4）；登录用户 `GET /models/catalog?kind=video` 返回 `default-video` 且带生效价；未生效价格不返回。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_models_catalog_seed.py -v` → FAIL。
- [ ] **Step 3: 实现**（seed 从 `docs/schema.sql` seed 节对齐；adapter 占位实现 `supported_kinds`）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_models_catalog_seed.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: model catalog api, default seed and adapter stubs"`
