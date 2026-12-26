# 多模型接入与配置（Model Gateway）

> 目标：一套 DB 驱动的模型接入/配置/路由体系 —— 支持多供应商、多模型、多用途路由、fallback、计价版本化、租户 BYOK；新增供应商只加 adapter 类 + 配置，不改业务代码。
> 状态：已合入基线（`schema.sql` 38 张逻辑表（`erik_` 前缀）、`api.md`、`celery-tasks.md`、`plan.md`、`mode-config.md`）。

## 1. 分层

```
erik_provider（供应商实例：adapter + base_url + 平台凭据引用 + config）
  └─ erik_provider_model（模型目录：model_key + kind + capabilities + defaults + params_schema）
       ├─ erik_model_price（单价，按 erik_provider_model + effective_from 版本化）
       └─ erik_model_route（按 tenant? × kind × purpose 排 priority，形成 fallback 链）
erik_provider_credential（平台托管 / 租户 BYOK 密钥，密文存储）
```

- **kind**：`llm | keyframe | video | tts | moderation | asr`（`asr` 用于语音识别字幕，路由 `purpose="captions"`）
- **purpose** 示例：`script_structure` / `storyboard` / `character_sheet` / `scene_layout` / `main_shot` / `transition` / `voice` / `captions` / `moderation_text`
- **adapter**：代码注册表 key（`openai_compatible` / `image_default` / `video_default` / `tts_default` / `asr_mock` / `asr_openai` / `kling` / `volc_tts` …），声明支持的 kind 与两段式接口；`asr_openai` 走 OpenAI 兼容 `/audio/transcriptions`（如 Whisper），`asr_mock` 为默认 seed 的免费 mock。

## 2. 路由解析（服务端，任务创建时）

```python
def resolve_candidates(tenant_id, kind, purpose, request_params):
    rows = enabled model_route where kind=kind and purpose=purpose
           and (tenant_id=:tid or tenant_id is null)
    if any(r.tenant_id == tid for r in rows):
        rows = [r for r in rows if r.tenant_id == tid]      # 租户路由覆盖全局链
    rows = sorted(rows, key=priority)
    out = []
    for r in rows:
        pm = provider_model(r.provider_model_id); p = provider(pm.provider_id)
        if not (pm.enabled and p.enabled): continue
        params = merge(pm.defaults, r.params, valid(request_params, pm.params_schema))
        if not capabilities_ok(pm.capabilities, params): continue   # 跳过不匹配候选
        out.append(Candidate(p, pm, params, price_effective_now(pm.id)))
    return out
```

- **客户端不能指定 provider / model**；只提交业务参数（如 `size`/`duration`）。
- **参数合并**：`provider_model.defaults` ← `model_route.params` ← 请求参数（先过 `params_schema` 白名单，未知参数直接 422）。
- **能力校验**：`max_duration_s` / `aspects` / `max_ref_images` / `max_chars` / `structured_output` 不满足的候选跳过。
- **快照**：任务创建时把候选链（`provider_model_id` 顺序 + 合并后 params + 取定的单价）写入 `generation_task.input_snapshot`，`provider`/`model` 列记录首选；worker 只按快照执行 → 配置变更不影响已排队/运行中的任务，估费与结算口径一致。
- **fallback**：按候选链顺序尝试；`transient`（超时/429/5xx/熔断打开）→ 尝试下一个候选（最多 2 次 fallback）；`content` / `moderation_blocked` / `invalid` **不 fallback**（防绕过审核）；最终失败释放 hold，任务 `provider/model` 记为最后一个候选。**每次候选/重试调用落 `generation_attempt`**（provider_model_id、provider_job_id、成本、耗时、错误），任务 `cost_amount`/`cost_credits` 为 attempts 汇总，`poll_jobs`/`finalize` 按 attempt 走。
- **熔断**：Redis 按 `(provider, provider_model)` 记录连续失败/延迟；打开后跳过该候选 N 秒；后台可手动重置；指标从 `generation_task` 按 provider/model 聚合。
- **凭据选择**：租户 active `provider_credential` 优先，否则 `provider.credential_ref`（`env:XXX` / `vault:path`）。

## 3. Adapter 注册表

```python
ADAPTERS: dict[str, type[ProviderAdapter]] = {
  "openai_compatible": OpenAICompatibleAdapter,   # llm
  "image_default": ImageDefaultAdapter,           # keyframe
  "video_default": VideoDefaultAdapter,           # video（submit/poll/fetch）
  "tts_default": TtsDefaultAdapter,               # tts
  # 接入新供应商：新增一个类并注册
}
```

- adapter 声明 `supported_kinds`、`capabilities` 语义、`submit_video/poll/fetch/cancel` 或同步 `generate_image/generate_tts/generate_text`、`moderate`。
- **新增供应商流程**：写 adapter 类并注册 → 后台建 `provider`（选 adapter、填 base_url / 凭据引用 / config）→ `provider_model`（能力/默认参数/params_schema）→ `model_price`（生效时间）→ `model_route`（kind×purpose、priority）→ 连通性测试 → 低成本冒烟任务 → 开量。全程不需要改业务代码。
- 能力声明与媒体归一（分辨率/画幅/编码/采样率）在 adapter 层完成。

## 4. 凭据与 BYOK 安全

- 平台默认：`provider.credential_ref` 只存引用（env/KMS/Vault），明文不进 DB。
- 租户 BYOK：`provider_credential.secret_cipher` 用 KMS 信封 / AES-256-GCM 加密；API **只写不读**（创建/吊销，不回显明文）；worker 仅在内存解密，不落日志。
- `base_url`：仅 https；平台 provider 走域名白名单；租户自定义 base_url 仅私有化部署或白名单放行；禁止内网/回环/元数据地址（SSRF）——解析后校验所有 IP、连接固定到校验过的 IP（防 DNS rebinding）、禁重定向、连接层再校验目标 IP；拉取 provider 结果 URL 同规则。
- 所有 `provider / provider_model / model_route / model_price / provider_credential` 变更写 `audit_log`（`action=model.*`）。
- 套餐开关：`byok`、`custom_model_route`（默认企业版开启，见 `mode-config.md`）；无权限时返回 403。

## 5. API（合入 `api.md`）

- 平台后台：`GET/POST /admin/providers`、`PATCH /admin/providers/{id}`、`POST /admin/providers/{id}/test`
- `GET/POST /admin/providers/{id}/models`、`PATCH /admin/provider-models/{id}`
- `GET/POST /admin/model-routes`、`PATCH/DELETE /admin/model-routes/{id}`、`GET /admin/model-routes/preview?kind=&purpose=&tenant_id=`
- `GET/POST /admin/model-prices`、`PATCH /admin/model-prices/{id}`
- 租户：`GET /models/catalog?kind=`、`GET/POST /tenants/current/provider-credentials`、`DELETE /tenants/current/provider-credentials/{id}`、`GET/PUT /tenants/current/model-routes`
- 路由预览返回：解析后的候选链（provider/model/合并参数/单价/跳过原因），便于配置排错。

## 6. 阶段范围

- **MVP（P0）**：5 张表 + adapter 注册表 + 路由解析/快照/能力校验 + 平台后台 CRUD（provider/model/route/price）+ 连通性测试 + 路由预览 + 单价 seed + transient fallback + 租户凭据表与 API（BYOK UI 可 P1）。
- **Phase 2**：BYOK 与租户自定义路由 UI、按成本/能力自动选型、供应商健康看板、prompt/模型版本管理与灰度、provider webhook 回调。
- **Phase 3**：私有化模型端点、组织级模型配额/白名单、跨区域供应商合规路由。

## 7. 对文档的影响

- `schema.sql`：新增 `erik_provider`、`erik_provider_model`、`erik_provider_credential`（含 `key_version`）、`erik_generation_attempt`；`erik_model_route` 改为引用 `provider_model_id`；`erik_model_price` 改为引用 `provider_model_id`；seed 改为 `erik_provider` → `erik_provider_model` → `erik_model_route`；`erik_provider_credential` 加 RLS（平台 null + 租户自有）。
- `celery-tasks.md`：新增「模型路由与 fallback（worker 侧）」；keyframe/video 按任务快照的 provider/model 构造 adapter。
- `plan.md`：§3 / §4 / §6（W1 DDL、W4 注册表与路由 API、W5 fallback + 单价 seed、W7 配置后台）。
- `mode-config.md`：features 增加 `byok`、`custom_model_route`。
