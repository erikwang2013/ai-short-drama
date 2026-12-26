# v1.3–v1.5 详细开发任务规划（Detailed Development Task Plan）

> 项目：`/home/wwwroot/open-project/ai-short-drama` ｜ 基线：`main`（`22526fd`，v1.2.0 已发布 tag；初稿基于 `feat/v1.2` `28b10dc`）
> 编制日期：2026-12-26 ｜ 性质：只读分析产出（未改动仓库代码、文档与 git 状态）
> 更新（2026-12-26，v1.2.1）：P1 缺陷修复、`erik_` 表前缀迁移与 G1 计费核心已完成；Next Actions #1 仅剩 `.env.example` 补键；后续实施从 G2 开始。
> 更新（2026-12-26，v1.3.1）：新增平台级业务关停开关（`erik_feature_switch`、管理端/租户状态 API、8 项业务守卫）；此前更新（v1.3.0）：已额外交付视频导出（平台预设/分辨率/比例/帧调整/文字烧录）与语音字幕/文字叠加（ASR、`erik_video_text_overlay`）；R5/R6 中与字幕/导出重叠的部分可复用 `render/` 与 `captions.transcribe` 资产。
> 依据：README / docs（features、architecture、deploy/docker、openapi.json）、`.superpowers/sdd/` 计划与 progress 台账、dev 分支 `plan.md`/`scope-freeze.md`/`mode-config.md`/`api.md`/`celery-tasks.md`/`model-gateway.md`、v1.2 三份交付报告、当前工作树代码核验。
> 阅读顺序：§1 目标 → §2 基线 → §3 任务（工程量主表）→ §4 排期 → §5 分工 → §6 门禁 → §7 立即开工。

---

## 0. 速览

| 指标 | 数值 |
|---|---|
| 规划版本 | v1.3.0「可生成」→ v1.4.0「可交付」→ v1.5.0「可试点」 |
| 迭代 | 6 个两周迭代 + 1 个春节缓冲期（2026-12-28 → 2027-04-02，共 12 周 + 2 周缓冲） |
| 任务总数 | **73** 个可执行任务（0.5–3.0 人日；合计 ≈166 人日） |
| 任务构成 | MVP 剩余 40 项拆为 **46** 个（A 6 / G 12 / R 8 / O 9 / FE 11；G5、R6、O1、FE10 拆分）+ 新增强 **27** 个（S 8 / L 4 / T 5 / Px 6 / D 4）→ 46+27=73 |
| 关键路径 | A1✓→A4→A5→A6→G1→G2→G3→G4→G5a→G5b→G5c→R1→R6a→R6b→O7 |
| 人力假设 | 后端 2、前端 1、QA 0.5–1、安全 0.5、DevOps 0.5、文档/站点 0.5、Tech Lead/PM 0.5（合计约 4.5–5 FTE） |

---

## 1. 规划目标与范围

### 1.1 阶段目标

| 版本 | 主题 | 目标（一句话） | 核心范围 | 出口判据 |
|---|---|---|---|---|
| **v1.3.0** | 可生成 | 打通「资产库 → 计费预扣 → 关键帧/视频/配音 → SSE → 前端分镜与资产库」，mock 供应商下端到端可演示 | A3–A8、G1–G8、G10、FE1–FE7、T1、D1、S5、G9（Iter 3 前半） | mock 供应商全链路集成测试绿；预扣并发/差额/stale/幂等通过；前端登录→分镜→资产→生成进度可用；openapi/docs/README 同步，tag `v1.3.0` |
| **v1.4.0** | 可交付 | 打通「连续性 → 审片 → 版本 → FFmpeg 渲染导出 → 通知」，运营后台、安全套件与 E2E 验收上线 | R1–R7、G9、O1–O7、FE8–FE10、S2、S3、L1、D2/D3 | FFmpeg 9:16 成片 + AI 显式/隐式标识 + 成片审核通过；审片/驳回/恢复/通知可用；运营后台 API+UI；`tests/security` 与 E2E 全绿进 CI；2FA/验证码上线；tag `v1.4.0` |
| **v1.5.0** | 可试点 | 真实供应商接入、存储/Redis/DB 角色/密钥等生产加固、备份恢复演练、SLO 与文档站点/发布流水线完备，具备试点条件 | L2–L4、T2–T5、S1/S4/S6/S7/S8、Px1–Px6、D4 | 至少 1 家真实图像 + 1 家真实视频 + 1 家真实 TTS 契约测试通过；oss 实机兼容报告；非特权 DB 角色与备份恢复演练通过；SLO 基线报告；站点/文档/OpenAPI/SDK 自动同步；tag `v1.5.0` |

### 1.2 范围内（In Scope）

- 67 项 MVP 计划中尚未交付的 40 项：A3–A8、G1–G10、R1–R7、O1–O7、FE1–FE10。
- v1.3–v1.5 增强轨：安全（S1–S8）、供应商适配器（L1–L4）、存储/基础设施（T1–T5）、平台体验/文档/站点/发布（Px1–Px6）、遗留债务清理（D1–D4）。
- dev 分支 `docs/`（api、celery-tasks、schema、model-gateway、mode-config）在里程碑节点与实现对齐；`site/` 同步版本信息。
- 契约：仅做 **向后兼容的增量**（新端点、新可选字段、新状态枚举值向既有枚举追加），不改既有响应字段语义。

### 1.3 范围外（Non-Goals，明确不做）

- Phase 2/3 项：多候选抽卡 UI、外部审片链接、Lip-sync、音乐/音效库、帧级批注、租户 BYOK/自定义路由 UI（现有管理端配置保留为管理员级）、模板化 motion 渲染、支付/订阅、C 端向导（personal 模式皮肤）、SSO/SCIM、多级审批、开放 API/Webhook、私有化安装包（仅交付手册+脚本）、SLA 合同、视觉人脸相似度校验。
- 不做微服务拆分 / 独立媒体服务；不做移动端原生 App；不引入 ClickHouse/ES（除非 §6.2 容量基准触发阈值，另立项）。
- 数据导出（P1，features §9）与租户自助删除不列入本三版本；仅交付 `purge_soft_deleted` 与留存清理。

### 1.4 继承的硬约束（每个任务 Definition of Done 自动包含）

1. **API 版本**：统一前缀 `/api/v1`，响应头 `X-API-Version: v1`；破坏性变更必须新开 `/api/v2` + `backend/app/modules/v2/`（import-linter 已限 v1 模式，D4 扩展 v2）。
2. **目录与模块**：业务模块位于 `backend/app/modules/v1/<module>/`；`models` 对模块外私有；`providers` 不得 import `app.modules`；模块不得直接 import boto3/botocore（走 `core/storage.py`）。
3. **多租户/RLS**：业务查询一律 `with_tenant`；跨租户资源返回 404；软删资源按 ID 访问返回 404（`/trash`、`restore` 例外）；audit 只追加。
4. **合规门禁**：输入/输出内容审核（blocked → `failed moderation_blocked` + 人工复核，不自动重跑）；真人肖像/声音/版权授权校验；成片强制 AI 显式水印（可配文本）+ 隐式元数据（不可关）；独立产物写隐式元数据。
5. **计费**：生成类任务先 `erik_credit_hold` 预扣（available = balance − held − 预算占用），成功 settle、失败/取消/审核拦截/缓存命中 release；LLM 文本仍 `consume_direct`；所有路径记录 provider 实际成本。
6. **错误契约**：`{code, message, request_id, details?}`；分页 `{items, next_cursor}`；`Idempotency-Key` 同 key 异 payload → 409 `IDEMPOTENCY_CONFLICT`；422 不泄漏输入。
7. **工程约束**：单文件 <500 行；单写者单 worktree；不提交密钥/`.env`；新迁移必须匹配单一 alembic head 并 `GRANT` 给 `app_rls`；新增/变更端点必须重新生成 `docs/openapi.json`。
8. **测试/CI 门禁**：`ruff`、`mypy app`、`lint-imports`、`pytest tests/unit`、`tests/integration`（compose 测试栈）、`tests/architecture`（import 边界、RLS 覆盖、OpenAPI 确定性、compose、CI workflow）全绿；新增安全相关任务同步更新 `tests/security`。
9. **文档同步**：功能/架构/接口/数据模型/部署变更 → 同步 `docs/features.md`、`docs/architecture.md`、`docs/deploy/docker.md`、`README*.md`；发布时同步 dev 分支 `site/` 与 `docs/release-notes/`。
10. **版本与 tag**：SemVer `vX.Y.Z`，tag 只用版本号；release 提交在 `main`，功能提交在任务分支合入集成分支。

### 1.5 交付节奏（6 个两周迭代 + 春节缓冲）

| 迭代 | 日期 | 主题 | Exit Criteria（摘要） |
|---|---|---|---|
| Iter 1 | 2026-12-28 – 2027-01-08 | 资产库闭环 + 计费/任务底座 + 前端地基 | A3–A8 集成测试全绿；`erik_credit_hold` 并发/差额/告警测试通过；任务 API/取消/幂等可用；FE 可登录+会话恢复+SSE 连接骨架；T1 worker 容器通过 compose 架构测试 |
| Iter 2 | 2027-01-11 – 2027-01-22 | 生成流水线 + 前端分镜/资产/详情 → **v1.3.0** | mock 供应商：绑定→预检→关键帧→视频两段式→配音→SSE→版本/stale→结算全链路绿；FE4–FE7 可用；openapi/docs 同步；tag `v1.3.0` |
| Iter 3 | 2027-01-25 – 2027-02-05 | 审片/渲染/通知/连续性/字幕 + 前端审片导出 | R1–R7、G9 集成与 ffmpeg 测试绿；FE8–FE9 可用；通知载荷卫生通过；渲染输出审核阻断与 AI 标识用例通过；episode `rendering` 迁移通过 |
| 缓冲 | 2027-02-08 – 2027-02-19（春节） | 低强度独立任务 + 假期余量 | 仅做无关键路径依赖的 O2/O3/O4、S1、L1、D2/D3 子项；不排阻塞性任务 |
| Iter 4 | 2027-02-22 – 2027-03-05 | 运营后台 + 安全套件 + E2E + 前端运营台 → **v1.4.0** | O1–O7 完成；`tests/security` + E2E 全绿进 CI；FE10 可用；2FA/验证码上线；备份脚本/runbook；tag `v1.4.0` |
| Iter 5 | 2027-03-08 – 2027-03-19 | 真实适配器 + 存储/Redis/DB 角色加固 + 安全强化 | L1–L4 契约测试通过（无真实外呼）；oss 实机兼容报告；T4 运行角色集成通过；S1/S4/S6/S7 上线；Px1–Px3 站点/文档自动化 |
| Iter 6 | 2027-03-22 – 2027-04-02 | 备份恢复演练 + SLO/容量 + 安全预演 + 发布流程 → **v1.5.0** | T5 演练记录；Px4–Px6；S8 报告+整改；Px5 SLO 报告；试点就绪清单签收；tag `v1.5.0` |

---

## 2. 当前基线评估

### 2.1 已交付能力（核验于工作树）

- **MVP 进度：27/67 完成**（F1–F12=12、M1–M6=6、P1–P7=7、A1–A2=2）；剩余 40 项为 A3–A8(6)、G1–G10(10)、R1–R7(7)、O1–O7(7)、FE1–FE10(10)。
- **代码规模事实**：`backend/app/core/` 17 文件（≈2.5k 行）；`docs/openapi.json` 71 paths / 93 schemas（`info.version` 为 `1.2.0`）；alembic `0001_baseline.py`、`0002_invite_lookup_fn.py`；`backend/tests` 共 50 个测试文件；compose 12 服务（postgres、pgbouncer、rabbitmq、redis、minio、clamav、api、worker-orch、worker-llm、worker-moderation、beat、nginx）；nginx 含 `:8080`（`/healthz`、`/media/` secure_link、`/upload/`）与 `:8090` S3 上传代理。
- **v1.2.0 增量**（commit `3daabc4`、`9b7f005`、`76f484f`、`4585d00`、`28b10dc`）：
  - 安全/缓存：`ApiRateLimitMiddleware`（IP 3000/60s 默认 + 租户 `api_rpm`、`RATE_LIMIT_FAIL_CLOSED`）、邀请/密码校验限流、登录 Argon2 时序对齐、生产密钥强度校验、`core/cache.py`（TTL 抖动、singleflight、负缓存、fail-open）、XFF/IPv4-mapped/`request_id` 修复、审计 camelCase 敏感键拒绝。
  - 存储：`S3_PRESIGN_MODE=post|put`、`S3_PUBLIC_ORIGIN=…:8090`、`S3_UPSTREAM`、`core/storage.py` `head`/`presign_put`、`scripts/init_storage.py`、8+6 测试；oss 未实机验证。
  - 模型接入：`AnthropicAdapter`、`GeminiAdapter`（含 `ping()`）、`_util.py`、`presets.py`（10 家国内外预设）、`GET /api/v1/admin/provider-presets`、存储凭据解密优先→env ref 回退的连通性探测、密钥脱敏；报告称 451 passed + 1 预期 OpenAPI diff（待提交 docs 后应通过）。
  - 前端：`frontend/` 尚不存在；`site/` 仅在 `dev` 分支。
- **配套文档**：README 中英文、docs/features、architecture、deploy/docker 已更新到 v1.2.0；中文 SVG 4 图已交付。

### 2.2 未完成项与基线缺口（开工前必须先处理）

| 类别 | 缺口 | 影响 | 处理位置 |
|---|---|---|---|
| 版本/发布 | v1.2.0 已合并 `main`（`22526fd`）并打 tag / 发布 GitHub Release；`.env.example` 仍缺 v1.2 新增键；工作树存在未跟踪 AI 工具目录（`.claude*`、`.agents`、`.swarm`、`ruvector.db` 等，不入库） | `.env.example` 缺键导致新环境按样例部署可能失败 | §7 Next Action #1（`.env.example` 补齐） |
| 配置样例 | 多份报告确认 `.env.example` 缺少 `CREDENTIAL_ENC_KEY`、`API_RATE_LIMIT_*`、`RATE_LIMIT_FAIL_CLOSED`、`CLAMAV_*`、`S3_PRESIGN_MODE`、`S3_UPSTREAM`、`TRUSTED_PROXIES`、`S3_PUBLIC_ORIGIN`（因权限设置本次未能直接读取该文件，按 V12/A2 报告引用） | 新环境按样例部署失败/密钥缺失 | Next Action #1 + Px2 自动校验 |
| OpenAPI | `info.version` 已随 v1.2.0 对齐 `1.2.0`；无 SDK/TS 类型生成 | 契约自动同步待建 | Px1/Px2 |
| Worker | `celery_app.py` 仅 include `poc/script/storyboard/upload_scan` 4 个任务模块、`beat_schedule={}`；compose 无 image/video/audio/check/render/media worker | G4–G9/R4–R6 无法本地/集成运行 | T1 |
| 前端 | `frontend/` 目录不存在 | 试点阻塞 | FE1–FE10 |
| 观测/运维 | 无 `/readyz`、`/metrics`、结构化日志、Sentry；无备份/恢复/演练脚本（`deploy/scripts` 仅 `deploy.sh`）；无 `docs/ops/runbook.md` | 不可运维 | O3/O4/T5 |
| 计费 | `billing/service.py` 仅有 `available_credits`/`consume_direct`，无 hold/settle/release/预算告警/成本聚合 | G1 阻塞 G2/G4/G5/G6/G10 | G1 |

### 2.3 技术债与安全缺口清单（从 progress 台账与 architecture §7 汇总）

| # | 缺口/债务 | 来源 | 归属任务 |
|---|---|---|---|
| 1 | 应用层敏感字段加密缺失（除 provider 凭据外），密钥轮换/KMS/Vault 无抽象 | arch §7、M3 | S1 |
| 2 | 无验证码/人机校验、无 IP 风险控制/黑名单、无 WAF | arch §7 | S2（WAF 由边缘/runbook 说明） |
| 3 | 管理端/owner 无 2FA，`/admin/*` 仅 JWT + break-glass 审计 | arch §7、O1 | S3 |
| 4 | Redis 单点；缓存无启动预热/击穿指标；敏感端点限流仅可选 fail-closed | arch §7、v1.2 | S6、T3 |
| 5 | 生产运行时 DB 角色仍为超级用户 `app`（`app_rls` 依赖 `SET LOCAL ROLE`，但 `SessionLocal` 旁路存在：auth/tenant 主租户查找、`_task_tenant`） | ruling #12、F6/F7/P5 | T4 |
| 6 | 真实图像/视频/TTS 供应商 adapter 仅有 mock；Anthropic/Gemini 无真实外呼验证 | M4、V12-llm | L1–L4 |
| 7 | oss（`erikwang2013/oss`）未实机验证：presigned POST/bucket policy/HEAD 语义/PUT 无大小上限 | V12-storage | T2、D3 |
| 8 | 媒体网关 `core/media.py` 未实现；nginx TTL ≤600s 未强制（需 A3 在应用层强制）；`/media/` rewrite 硬编码 bucket `media`；`MEDIA_SIGN_SECRET` envsubst 特殊字符限制 | F4、V12-storage | A3、D3 |
| 9 | 备份/恢复/校验脚本与演练、runbook、备份加密缺失；依赖/镜像/CVE 扫描缺失 | arch §7 | O4、T5、S7 |
| 10 | 认证遗留：refresh 并发 CAS、logout 租户审计、邀请 supersede、成员移除失效邀请、step-up 重认证 | F7/F8/F9 | S5、S3 |
| 11 | 测试文件超 500 行：`test_tenant_rbac.py`(925)、`test_credentials.py`(757)、`test_model_admin.py`(717)、`test_auth_email_flows.py`(698) | progress 台账 | D1 |
| 12 | 代码 minor：`/test` 真实 adapter 以 `_mock` 后缀判断（M2）、`effective_price` 无定价整体 NO_PRICE（M4）、`build_adapter` 异常未按 attempt 失败处理/double-consume IntegrityError（M5）、`/script/structure` 未请求的 Idempotency-Key 与失败重构清理（P5）、quota 完成时复核与预留（A1）、`target_metadata=None`（F6）、CI uv cache key、import-linter 仅 v1 模式（F12） | progress 台账 | D2、D4 |
| 13 | 前端 `FE2` 所需后端变更（refresh 改 HttpOnly Cookie + CSRF 双提交、`/me` 返回 `is_platform_admin`）尚未做 | FE 计划 | FE2、FE10b |
| 14 | 无 E2E 验收链路、无安全回归套件、无 SLO/容量基准 | O5/O7、arch §12 | O5a、O7、Px5 |
| 15 | `docs/openapi.json` `info.version` 已对齐 `1.2.0`；版本号/文档状态表/环境变量表仍靠人工同步 | V12、docs 现状 | Px1、Px2 |

---

## 3. 功能深拆到可执行任务（73 项）

### 3.1 编号与字段约定

- MVP 任务沿用原编号（A3–A8、G1–G10、R1–R7、O1–O7、FE1–FE10）；因单个任务超出 3 人日上限，**G5 拆为 G5a/G5b/G5c、R6 拆为 R6a/R6b、O1 拆为 O1a/O1b、FE10 拆为 FE10a/FE10b**，不新增编号体系。
- 新增五个轨：**S**（安全增强，8）、**L**（模型适配器，4）、**T**（存储/基础设施，5）、**Px**（平台/文档/站点/发布，6）、**D**（债务清理，4）。
- 每项格式：`**ID 名称** — 优先级 · 依赖 · 人日` / `目标/范围/文件/接口` / `验收` / `测试/风险回滚/文档`。优先级：P0=本版本出口必需；P1=版本质量/安全/试点必需但可滑 1 迭代；P2=可滑至下一版本。
- 估算是单写者净开发+测试人日，不含评审等待；文档同步已计入各任务或由 Px2 统一校验。

### 3.2 资产库（A3–A8）

**A3 媒体网关落地** — P0 · 依赖 F4,F1 · 2.0d
- 目标/范围/文件/接口：新建 `backend/app/core/media.py`（`sign_media_url(storage_key, ttl_s=600)`、`verify_media_token(key, exp, method, token)`、`media_token`）；定稿 `deploy/nginx/nginx.conf` `/media/`（`secure_link`、`secure_link_md5 "$secure_link_expires$uri <secret>"`、Range、`Cache-Control: private, max-age=300`、`X-Content-Type-Options: nosniff`）；token=`base64url_nopad(md5(f"{exp}/media/{key} {secret}"))`；应用层强制 `ttl_s<=600`（补 F4 未在 nginx 强制 TTL 的缺口）。
- 验收：Given 已上传对象 When 生成 URL 经 8080 GET Then 200，带 Range Then 206；篡改 key/exp/method 或过期 → 403；`ttl_s>600` → `ValueError`；`verify_media_token` 常量时间；经 8090 上传后 `/media/` 可读。
- 测试/风险回滚/文档：单测签名向量/篡改/过期/TTL 上限；集成走 nginx 8080+8090；架构测试断言 nginx 含 `secure_link` 与安全头。风险：nginx 配置错误 403/502 → 先在测试 compose 验证，保留 `/upload/` 旧路由；回滚回退 nginx.conf+media.py。更新 `docs/architecture.md` §6、`docs/deploy/docker.md`；无新端点。

**A4 Asset/AssetVersion CRUD 与引用保护** — P0 · 依赖 A1,F11,F9 · 3.0d
- 目标/范围/文件/接口：新建 `asset/_asset_service.py`；扩展 `asset/router.py`、`asset/schemas.py`。端点 `GET/POST /api/v1/assets`、`GET/PATCH/DELETE /assets/{id}`、`POST /assets/{id}/restore`、`GET/POST /assets/{id}/versions`、`POST /assets/{id}/versions/{vid}/activate`；`asset_type ∈ {character,scene,prop,costume,style}`；`create_version` 先 `SELECT … FOR UPDATE` 锁 asset 行后 `version_no=max+1`，首版自动 current；`activate_version` 返回 `{affected_shots}`（按 `character_ids/prop_ids/costume_ids/scene_asset_id` 查未删镜头）；`ref_images[].storage_key` 必须同租户且 `erik_upload.status='ready'`，role ∈ {turnaround,front,side,face,layout,key}，否则 422 `REF_IMAGE_NOT_READY`；被未删镜头引用时 DELETE → 409 `ASSET_IN_USE`；软删/恢复写 audit。
- 验收：Given 两并发事务建版本 Then `version_no` 连续不重复；Given 未 ready/跨租户 upload 作 ref_image Then 422；Given 被镜头引用 Then DELETE 409，解除后可删；Given 激活 Then 响应含受影响镜头；跨租户/软删按 ID → 404。
- 测试/风险回滚/文档：集成 CRUD/行锁版本号/激活影响面/删除保护/跨租户/软删恢复；全部走 `with_tenant`。风险：affected_shots 查询性能 → 依赖现有 GIN 索引；回滚仅回退服务与路由（无新迁移）。更新 openapi、`docs/features.md` 资产库状态。

**A5 授权记录与生成前授权校验** — P0 · 依赖 A4,A1 · 2.0d
- 目标/范围/文件/接口：新建 `asset/consent_service.py`；扩展 `asset/router.py`、`asset/schemas.py`。端点 `GET/POST /assets/{id}/consents`、`PATCH /assets/{id}/consents/{cid}`；`consent_type ∈ {likeness,voice,copyright}`、`status ∈ {valid,expired,revoked}`；`document_storage_key` 必须 `erik_upload.status='ready'` 且 `purpose='license_doc'`；`has_valid_consent`（valid 且未过期，按租户日期）；`require_valid_consent` → 422 `CONSENT_REQUIRED`；`require_asset_consents_for_shot`：`real_person=True` 角色需 likeness，`licensed=True` 服装需 copyright。
- 验收：Given 过期/撤销/缺失授权 When 绑定或生成 Then 422 `CONSENT_REQUIRED`；Given 有效授权 Then 通过；Given 授权书未 ready Then 422；状态变更写 audit；跨租户 404。
- 测试/风险回滚/文档：集成 CRUD/过期判定（单测当天边界）/document 校验/绑定前校验/跨租户。风险：授权到期后任务被阻断属预期，文案需明确；回滚回退 consent_service 与路由。更新 openapi、features 合规。

**A6 镜头资产绑定与状态流转** — P0 · 依赖 A4,A5,P3,P7 · 2.5d
- 目标/范围/文件/接口：新建 `storyboard/bind_service.py`、`generation/state_machine.py`（首建 `transition_shot(session, shot_id, expect: set[str], to: str, **fields) -> bool`，CAS `UPDATE … WHERE status = ANY(:expect)`）；扩展 `storyboard/router.py`、`storyboard/schemas.py`。`POST /api/v1/shots/{id}/bind-assets {character_ids, scene_asset_id, prop_ids, costume_ids, ref_image_ids}`；校验类型/同租户/ref_image 属于绑定资产版本（422 `INVALID_ASSET_BINDING`）/授权；`locked` → 409 `SHOT_LOCKED`；状态需 ∈ {draft, storyboard_ready, assets_bound}；成功写字段、`rev+1`、`transition_shot(to='assets_bound')`；向 P7 注册 `SHOT_NOT_BOUND` preflight check。
- 验收：Given 合法绑定 Then status=`assets_bound`、rev+1、audit；Given 角色传 prop/跨租户/ref_image 不属于绑定资产 Then 422；Given real_person 缺授权 Then 422 `CONSENT_REQUIRED`；Given approved 状态重绑 Then 409 `STATE_CONFLICT`；Given 锁定 Then 409；Given 未绑定镜头 preflight(generate) Then blocker `SHOT_NOT_BOUND`。
- 测试/风险回滚/文档：集成状态矩阵+CAS 并发单测；`transition_shot` 为 G3 共享入口，G3 只扩展 ALLOWED 表不动签名。风险：CAS 与并发 PATCH 冲突 → 返回 409 可重试；回滚仅回退路由/服务。更新 openapi、features 状态机。

**A7 media.derive 派生媒体与隐式元数据** — P1 · 依赖 A1,F6,A4 · 2.5d
- 目标/范围/文件/接口：新建 `core/ffmpeg.py`（`run_ffmpeg(args, timeout_s)` 参数列表、无 shell、`-protocol_whitelist file,pipe`、`FFMPEG_BIN`、`has_ffmpeg()`）、`asset/derive_service.py`、`workers/tasks/media.py`、`tests/fixtures/mock.png`。`derive_asset_version_derivatives` → `thumb`(512 webp)/`normalized`(2048)；`derive_shot_outputs` → keyframe `thumb`、video `poster`/`preview`(h264+aac 720p faststart)，写 `erik_shot_version.outputs`；隐式 AI 元数据写 XMP/EXIF（`Software=ai-short-drama`、`Comment=task:attempt:content:`）与 mp4 `comment=`；Celery `media.derive(entity_type, entity_id)` → media 队列，失败重试 ≤2 且不阻塞主状态机。
- 验收：Given 资产参考图 Then thumb/normalized 可由 Pillow 打开且元数据含内容编号；Given mock.mp4 shot_version Then poster/preview 存在，ffprobe 编码 h264/aac 且 metadata 含 content；Given 文件名含 `; rm` Then 仅作为参数传递；无 ffmpeg 测试 skip。
- 测试/风险回滚/文档：`@pytest.mark.ffmpeg` 集成 + `run_ffmpeg` 注入拒绝单测。风险：镜像缺 ffmpeg/字体（render 需要）→ T1/O4 镜像检查；回滚回退任务路由，产物可重生成。更新 architecture §6、features。

**A8 资产搜索/引用统计** — P1 · 依赖 A4,P3 · 2.0d
- 目标/范围/文件/接口：新建 `asset/query_service.py`；扩展 `asset/router.py`。`GET /api/v1/assets?type=&project_id=&tag=&q=&limit=&cursor=` → `{items:[{...,usage_count}], next_cursor}`（项目内+租户共享 `project_id IS NULL`，`(created_at,id)` 倒序）；`GET /assets/{id}/references`；`usage_count()`。
- 验收：Given type/tag/q 过滤 Then 正确且 cursor 翻页无重复/无遗漏；Given 资产被 2 个未删镜头引用 Then usage_count=2 且 references 列 2 镜头；软删镜头不计；跨租户 404。
- 测试/风险回滚/文档：集成分页边界/过滤/引用统计/软删。风险：大表 ILIKE 慢 → 记入扩容项（trigram 索引）；回滚回退 query_service。更新 openapi。

### 3.3 生成流水线与计费（G1–G10，含 G5a/b/c）

**G1 计费核心：预扣/结算/释放/预算/告警/成本** — P0 · 依赖 M5,F6,F9 · 3.0d
- 目标/范围/文件/接口：扩展 `billing/service.py`（`create_hold/settle_hold/release_hold/estimate_credits/budget_remaining`）；新建 `billing/router.py`、`core/notify.py` 最小通知写入；`main.py` 注册。端点 `GET /billing/summary`、`GET /billing/ledger`、`GET /pricing/estimate?shot_id=&kind=`、`GET /projects/{id}/costs?group_by=episode|shot|day`、`GET /usage`。`create_hold` 锁 `erik_billing_account FOR UPDATE`，校验租户 active（403 `TENANT_FROZEN`）、`amount<=available`（402 `INSUFFICIENT_AVAILABLE_CREDITS`）、`limits.daily_credit_cap`（402 `SPEND_CAP_REACHED`）、project/episode/shot 预算（409 `BUDGET_EXCEEDED`；`force=true` 需 producer+ 且写 audit `budget.force`）；`settle_hold` 幂等、实际>hold 允许差额为负、80%/100% 告警各一次；`estimate_credits` 按 `unit`（request/image/second/1k_tokens）计算；`erik_credit_ledger (task_id) WHERE kind='consume'` 唯一。
- 验收：Given 20 并发 `create_hold` 仅够 5 个 Then 恰 5 成功 15 个 402；Given hold=10 实际=15 Then 余额 −5 且后续 402；Given 失败/取消 Then release 恢复 available；Given 重复 settle Then 仅一条 consume 且幂等；Given 跨 80%/100% Then 各通知一次；Given group_by Then credits/provider_cost/margin 与 attempts 一致。
- 测试/风险回滚/文档：集成并发（独立连接线程）/幂等/预算/告警/估费单位/成本聚合；单测 2 位舍入。风险：与 M5 `consume_direct` 并存 → LLM 仍直扣；回滚不改表结构（F6 已建）。更新 openapi、features §8。

**G2 任务编排 prepare_task 与任务 API** — P0 · 依赖 G1,M4,M5,F9 · 2.5d
- 目标/范围/文件/接口：新建 `generation/orchestrator.py`（`prepare_task`）、`generation/router.py`。内部流程：`pg_advisory_xact_lock(hashtext(tid))` → 计数校验 `concurrency`/`max_queued_tasks`（409 `QUOTA_EXCEEDED`）→ `resolve_candidates` → 冻结快照（prompt/refs asset_version ids/候选链/单价/shot_rev）→ `create_task`（idempotency_hash）→ `create_hold` → 可选 `transition_shot(expect,to)`。端点 `GET /tasks?project_id=&shot_id=&kind=&status=`、`GET /tasks/{id}`（含 attempts[]）、`POST /tasks/{id}/cancel`（queued→canceled+release；running 交由 poll/worker 边界）。
- 验收：Given concurrency=1 第二个 prepare Then 409 `QUOTA_EXCEEDED`；Given 超 max_queued_tasks Then 409；Given 同 `Idempotency-Key` 同 payload Then 返回同 task、异 payload Then 409 `IDEMPOTENCY_CONFLICT`；Given queued cancel Then hold released；Given attempts Then 含 provider/model/cost/耗时/error/provider_job_id；跨租户 404。
- 测试/风险回滚/文档：集成并发配额/幂等/取消/跨租户；单测快照键。风险：并发计数需串行化 → advisory lock；回滚回退 orchestrator/router。更新 openapi、celery-tasks 文档。

**G3 状态机全表、版本写入与 stale** — P0 · 依赖 A6,F6 · 2.5d
- 目标/范围/文件/接口：补全 `generation/state_machine.py` 的 `ALLOWED` 表与 `can_transition`；新建 `generation/version_service.py`（`shot_snapshot`、`write_shot_version`、`update_current_version_outputs`）。`write_shot_version` 锁 shot 行、`stale = erik_shot.rev != shot_rev_at_create or erik_shot.locked`、`version_no=max+1`，非 stale 才更新 `current_version_id` 并允许推进；TTS 合并 outputs 不丢 video；失败回退边按 celery-tasks 状态表。
- 验收：Given 遍历 ALLOWED 全表 Then 合法成功/非法拒绝；Given 两并发写版本 Then version_no 连续；Given 创建后 PATCH 或锁定 Then 新版本 stale=true、current 与状态不变；Given TTS 更新 Then 保留 keyframe/video；Given 重复 `write_shot_version` 同 task Then 幂等。
- 测试/风险回滚/文档：单测状态表穷举+CAS；集成并发版本号/stale/locked/合并。风险：状态边与前端/文档不一致 → 状态图由 ALLOWED 生成并核对 celery-tasks；回滚回退表定义（无迁移）。更新 celery-tasks、features §6。

**G4 keyframe.generate** — P0 · 依赖 G1,G2,G3,A1,A5,A6,A7,P5 · 3.0d
- 目标/范围/文件/接口：新建 `generation/keyframe_service.py`、`workers/tasks/keyframe.py`；`celery_app.py` 路由 `keyframe.generate`→image。要求 `assets_bound`/未锁/未删；快照含 prompt+style prompt+当前资产版本参考图 `storage_key` 列表；缓存 key `sha256(kind|model|prompt|negative|params|ref ids)`，命中同租户 succeeded+审核 passed+policy_version 一致且对象存在 → `cache_hit_task_id`、cost 0、release hold、写版本；候选 ≤2 fallback；输出上传 `tenants/{tid}/projects/{pid}/shots/{sid}/keyframe/{attempt_id}.{ext}` + `add_storage_usage` → `guard_media(output)` → `write_shot_version`（stale：settle+succeed+notify，不推进）→ 否则 `keyframe_generating→keyframe_ready` + settle + `media.derive` 入队 + `publish_event`；全失败 → 回 `assets_bound`、`failed_stage='keyframe'`、release、notify。
- 验收：Given 正常链路 Then `keyframe_ready`、current 版本含 keyframe、attempt succeeded、hold settled、ledger 1 条、对象已传、derive 入队、事件发布；Given 同参数二次 Then 缓存命中无 provider 调用/cost 0/hold released；Given 首选 transient Then 2 attempt 次选成功；Given 输出 BLOCK Then failed `moderation_blocked`、回 `assets_bound`、moderation_record 存在、release；Given 建任务后改镜头 Then stale 分支结算+通知且不推进。
- 测试/风险回滚/文档：MockImageAdapter 集成覆盖 happy/cache/fallback/blocked/stale；风险：大参考图内存 → 单图大小上限+流式；回滚停用端点/路由任务可重放。更新 openapi、features、celery-tasks。

**G5a 视频提交（build_video_task + submit_video）** — P0 · 依赖 G4,G2,G3 · 2.0d
- 目标/范围/文件/接口：新建 `generation/video_service.py`（`build_video_task`、`submit_video`）、`workers/tasks/video.py`；路由 `video.submit`→video。`build_video_task` 要求 `keyframe_ready`，快照含 keyframe `storage_key`、运镜/动作/情绪 prompt、`duration_sec`、候选链、shot_rev；`prepare_task(kind='video', purpose='main_shot', expect={'keyframe_ready'}, to='video_generating')`；`submit_video` claim → 前置校验 → `guard_text(input)` → 缓存命中复用 G5c → `start_attempt` → `adapter.submit_video` → 写 `provider_job_id`、`next_poll_at=now+8s`、`deadline_at=now+25min`；transient fallback / content 终态。
- 验收：Given keyframe_ready Then build 后 `video_generating` 且 hold 存在；Given submit 成功 Then attempt 有 provider_job_id/next_poll_at/deadline_at；Given submit transient Then 第二候选 attempt；Given 非 keyframe_ready Then 409 `STATE_CONFLICT`。
- 测试/风险回滚/文档：集成 MockVideoAdapter submit/pending/fallback；单测时间字段。风险：submit 阻塞 worker → 只允许短调用，超时分类 transient；回滚停用视频端点。更新 celery-tasks、openapi。

**G5b poll_jobs 轮询与超时/取消** — P0 · 依赖 G5a · 2.5d
- 目标/范围/文件/接口：`generation/video_service.py` `poll_due_attempts()`、`workers/tasks/poll_jobs.py`、beat 每 10s。Redis `SET lock:poll_jobs NX EX 30` 单实例；`SELECT … WHERE attempt.status='running' AND provider_job_id IS NOT NULL AND next_poll_at<=now() AND task.status='running' ORDER BY next_poll_at LIMIT 50 FOR UPDATE SKIP LOCKED`；ThreadPoolExecutor(8) 独立 `with_tenant` session、整体 5s 预算；pending/running → next_poll 8–15s；succeeded → 入队 `video.finalize`；failed/deadline → transient 且有候选则新 attempt+submit，否则 attempt failed + task failed + 回 `keyframe_ready` + release + notify；content 不 fallback；task canceled → `adapter.cancel` + attempt canceled + release + 回退。
- 验收：Given 调一次 poll（pending）Then `next_poll_at` 后移；第二次 succeeded Then finalize 入队；Given deadline 超时 Then failed+release+回退+notify；Given 两进程并发 poll Then 仅一个执行；Given task canceled Then provider cancel 被调用且 hold 释放。
- 测试/风险回滚/文档：集成直接调 `poll_due_attempts()`（不依赖 beat）；单测锁/截止。风险：轮询延迟 → 5s 预算+SKIP LOCKED，触达 architecture §12 阈值再拆 poller；回滚停 beat 不影响已提交作业自然到期失败。更新 celery-tasks、architecture §4。

**G5c video.finalize** — P0 · 依赖 G5a,G5b,G3,G4 · 2.0d
- 目标/范围/文件/接口：`generation/video_service.py` `finalize_video`；`workers/tasks/video.py` 路由 `video.finalize`→video。`adapter.fetch(job_id)` → 上传 `…/shots/{sid}/video/{attempt_id}.mp4` + storage usage → `guard_media(output)` blocked → task failed/回 `keyframe_ready`/release；通过 → `write_shot_version` → 非 stale 才 `video_generating→video_ready` + settle + succeed + `media.derive('erik_shot_version')` + event；幂等（重复 finalize 不重复结算/写版本）。
- 验收：Given submit→poll→finalize Then `video_ready`、outputs.video 存在、attempt succeeded、hold settled、derive 入队、事件发布；Given 输出 BLOCK Then failed、回 `keyframe_ready`、release；Given 重复 finalize Then 幂等；Given stale Then 不推进但结算+通知。
- 测试/风险回滚/文档：集成 MockVideoAdapter fetch 返回仓库已有 `mock.mp4` 夹具；风险：下载大文件 → 临时文件+大小上限；回滚停 poll 后自然消化。更新 openapi、architecture §4。

**G6 tts.generate** — P0 · 依赖 G1,G2,G3,P4,A5,P5 · 2.5d
- 目标/范围/文件/接口：新建 `generation/tts_service.py`（`build_tts_task`、`generate_tts`）、`workers/tasks/tts.py` 路由 `tts.generate`→audio。按 `erik_shot_dialogue` 逐行（空回落 `erik_shot.dialogue`，均空 → 422 `NO_DIALOGUE`）；`real_person`/`cloned_voice` 或带 `voice_id` 行校验 voice consent；不占状态机；每行 attempt + 上传 `…/audio/{attempt_id}.mp3` + `guard_media(output)`；全成功 `update_current_version_outputs(shot, {"audio": lines})`（无 current 则写非 stale 版本）→ settle+succeed+event；任一行 blocked/failed → 整任务失败、清理已上传对象、release。
- 验收：Given 两行不同 voice Then 2 attempt、outputs.audio 2 条（key/voice_id/character_id/duration_sec/attempt_id）、状态不变、settle；Given 无对白行 Then 回退 shot.dialogue；Given 无台词 Then 422 `NO_DIALOGUE`；Given real_person 缺 voice consent Then 422；Given 行输出 BLOCK Then failed `moderation_blocked`、release、状态不变。
- 测试/风险回滚/文档：集成 MockTtsAdapter；风险：部分成功清理残留 → G9 兜底；回滚停端点。更新 openapi、celery-tasks。

**G7 生成端点、单镜头重跑、批量与整集 fan-out** — P0 · 依赖 G2,G3,G4,G5,G6,P3,P7 · 2.5d
- 目标/范围/文件/接口：新建 `generation/generation_router.py`、`workers/tasks/batch.py`（`batch.rerun_shots`）；`main.py` 注册。端点 `POST /shots/{id}/keyframe/generate`、`/video/generate`、`/tts/generate`（`Idempotency-Key`，202 `{task_id}`）、`POST /shots/{id}/rerun {stage}`、`POST /shots/batch-rerun {shot_ids, stage}` → `{tasks, errors}`（单批上限 200）、`POST /episodes/{id}/generate {stages}` → 先 `validate_episode('generate')`（blockers → 409 `PREFLIGHT_FAILED`）再 fan-out。rerun：keyframe 从 ready 阶段回 `assets_bound` 再 build；video 回 `keyframe_ready`；tts 直接 build；continuity 接 R4（未接前 409 `NOT_AVAILABLE`）；locked → 409 `SHOT_LOCKED`；失败回退加 audit。
- 验收：Given 合法状态 Then 202+task+hold+状态推进；Given draft 镜头 Then 409 `STATE_CONFLICT`；Given locked Then 409 `SHOT_LOCKED`；Given batch 混合 Then 逐项 errors 部分成功；Given 整集未确认 Then 409 `PREFLIGHT_FAILED`；Given 幂等重放 Then 同 task_id。
- 测试/风险回滚/文档：集成各端点状态矩阵/批量部分失败/幂等/fan-out 跳过不可推进镜头。风险：批量过大 → 上限 422；回滚下线路由不影响已入队任务。更新 openapi、features。

**G8 SSE 事件流与一次性 ticket** — P1 · 依赖 F1,F10,F9,G2 · 2.0d
- 目标/范围/文件/接口：升级 `core/events.py`（白名单键 `{type, project_id, entity_id, status, error?, ts}`，非法键 `ValueError`；`issue_sse_ticket`、`consume_sse_ticket` GETDEL）；新建 `project/events_router.py`；`main.py` 注册。`POST /projects/{id}/events/ticket`（会员）→ `{ticket, expires_at}`；`GET /projects/{id}/events?ticket=` `text/event-stream`、15s ping、断开清理；ticket 30s 单次且绑定 project/user/tenant。
- 验收：Given ticket 第二次/过期 Then 401 `INVALID_TICKET`；Given 跨项目 ticket Then 403；Given 发布事件 Then 收到且仅白名单字段；Given payload 含 `storage_key/url/token` Then `ValueError`；跨租户用户取票 404。
- 测试/风险回滚/文档：集成单次票/跨项目/收事件/载荷卫生；单测白名单。风险：SSE 占连接 → 独立流式路由，阈值 2k 连接（architecture §12）；回滚保留旧 `publish_event` 签名。更新 openapi、architecture §4/§7。

**G9 存储生命周期清理与对账** — P1 · 依赖 A1,G3,M5,F6 · 2.5d
- 目标/范围/文件/接口：新建 `generation/storage_service.py`（`cleanup_tenant`、`reconcile`）、`workers/tasks/storage_lifecycle.py`，beat 每日；`core/config.py` 增 `KEEP_SHOT_VERSIONS=20`、`FAILED_OUTPUT_TTL_DAYS=7`、`TASK_PAYLOAD_RETENTION_DAYS=30`；`scripts/storage_reconcile.py`。保留最近 N 版（current 永留）并删旧对象/扣 `storage_bytes`；failed/canceled 任务 7 天后清 output/raw_key；30 天后清 prompt/input_snapshot；孤儿对象（>24h 未被引用）删除；`reconcile` 只报告 `{missing_objects, orphan_objects}`；支持 `DRY_RUN`。
- 验收：Given 25 版含最老 current Then 清理后剩 20、旧对象删、storage_bytes 降；Given failed 8 天前 vs 2 天前 Then 前者清后者留；Given 31 天前 succeeded Then prompt/snapshot 置空；Given 25h 孤儿 Then 删、新对象留；`reconcile` 报告准确。
- 测试/风险回滚/文档：集成注入 `now_fn` + MinIO list；风险：误删 current/render 快照 → 保护集合+dry-run 先行；回滚 `DRY_RUN=true`。更新 architecture §6、deploy docker、runbook。

**G10 Preflight 生成侧检查接入** — P0 · 依赖 P7,A5,A6,G1,G2 · 1.5d
- 目标/范围/文件/接口：新建 `generation/preflight_checks.py`（`main.py` import 即注册）。`register_check('generate')` 注册 `check_consents`（`CONSENT_REQUIRED`）、`check_active_tasks`（`TASK_ACTIVE`）、`check_credits`（按镜头 `estimate_credits` 求和填 `estimated_credits`；不足 → `INSUFFICIENT_AVAILABLE_CREDITS`；超预算 → `BUDGET_EXCEEDED`）；同步 `register_estimate`。
- 验收：Given 确认+绑定+有余额 Then blockers=[] 且 estimated_credits>0；Given 缺授权/活跃任务/余额不足/超预算 Then 对应 blocker；纯读无副作用（不写 hold/task）。
- 测试/风险回滚/文档：集成 5 类 blocker+估算；风险：估费与实际价格变动 → 仅提示，权威校验在 G1/G2；回滚移除注册 import。更新 features（响应不变）。

### 3.4 审片与渲染（R1–R7，含 R6a/b）

**R1 审片流程（提交/队列/通过/驳回/需修改）** — P0 · 依赖 G3,G8,G1,F9 · 3.0d
- 目标/范围/文件/接口：新建 `review/_service.py`、`review/router.py`、`review/schemas.py`（models 已有）。`submit_review` 要求未删未锁 `video_ready` 且 current 非空 → `video_ready→review_pending` + 建 review + notify reviewer/producer + event；端点 `POST /shots/{id}/submit-review`、`GET /reviews?status=&project_id=&target_type=`、`GET /reviews/{id}`、`POST /reviews/{id}/approve`、`/reject {comment?, reason_code, back_to}`、`/request-changes {…}`；`reason_code ∈ {consistency,quality,content,other}` 必填 422；`back_to ∈ {storyboard,keyframe,video}` → 回对应状态；非 pending 再操作 409；权限 `project:review`；通知创建者。
- 验收：Given video_ready Then submit → `review_pending`+pending review+通知；Given approve Then `approved`+reviewer 记录；Given reject 缺 reason_code Then 422；Given reject back_to=video Then 回 `video_ready`+review rejected+通知；Given 重复操作 Then 409；非 reviewer 403；跨租户 404。
- 测试/风险回滚/文档：集成状态/权限/通知/跨租户。风险：审批与编辑并发 → CAS；回滚下线路由，数据保留。更新 openapi、features、celery-tasks。

**R2 版本 API 与恢复** — P0 · 依赖 G3,R1,P3 · 2.0d
- 目标/范围/文件/接口：新建 `review/version_router.py`；`generation/version_service.py` 增 `restore_version`。`GET /shots/{id}/versions`、`GET /shots/{id}/versions/{vid}`、`POST /shots/{id}/versions/{vid}/restore`：未锁校验；目标 snapshot 白名单字段写回 shot + `rev+1`；以目标 outputs `write_shot_version(note="restore from v{n}")` 设 current；当前状态 ∈ {approved, rendered, review_pending} → 回 `video_ready`；写 audit。
- 验收：Given v1/v2 Then 列表倒序且详含 snapshot/outputs；Given restore v1 Then 字段回 v1、新版本 v3 current、note 含 restore、状态回 `video_ready`；Given locked Then 409；跨租户 404。
- 测试/风险回滚/文档：集成恢复/锁定/跨租户。风险：恢复后的资源引用为历史快照 → 不校验存活、审片/生成时按现行校验；回滚仅退接口。更新 openapi。

**R3 审片批注** — P1 · 依赖 F6,P3,G8 · 2.0d
- 目标/范围/文件/接口：新建 `review/comment_service.py`；扩展 review/storyboard router。`GET /shots/{id}/comments`（cursor/resolved 过滤）、`POST /shots/{id}/comments {body, timecode_ms?}`（body 1..2000、timecode≥0）、`PATCH /comments/{id} {body?, resolved?}`（正文仅作者；resolve 项目成员可）、`DELETE /comments/{id}`（仅作者硬删）；audit `comment.*`、event `comment.created`。
- 验收：Given 带 timecode 新增 Then 列表可见+事件；Given 非作者改正文 Then 403；Given resolve Then resolved_at 非空；Given 空/超长 body 或负 timecode Then 422；软删 shot 404；跨租户 404。
- 测试/风险回滚/文档：集成权限/校验/软删/事件。风险：硬删不可恢复（按规格）；回滚下线接口数据保留。更新 openapi。

**R4 连续性规则与 continuity.check** — P1 · 依赖 G2,G3,A4,A5,P3,R1 · 2.5d
- 目标/范围/文件/接口：新建 `modules/v1/continuity/{__init__,rules,service}.py`、`workers/tasks/continuity.py`；`generation_router.py` 接 rerun continuity；路由 `continuity.check`→check。纯函数 `check_shot_rules(shot, prev_shot, assets_by_id)`：R1 服装突变 hard（target keyframe）、R2 轴线 hard（keyframe）、R3 站位翻转 soft、R4 语速>4 字/秒 soft、R5 参考图缺失 hard（bind→`assets_bound`）；`POST /shots/{id}/continuity-check`（要求 `video_ready`、无活跃任务）→ task + `video_ready→continuity_checking` + 入队 202；worker：无 hard → `review_pending` + 自动建 pending review + notify；有 hard → 按最高优先级 target_stage 回退 + `failed_stage='continuity_check'` + 建 review 附 issues + notify；soft 仅记录不阻断。
- 验收：Given 每规则正/反例（空锚点/跨场景不比较/prev=None）Then 判定正确；Given 无违规 Then `review_pending`+review；Given R1 Then 回 `keyframe_ready`+failed_stage+review；Given R5 Then 回 `assets_bound`；Given R4 soft Then 仍 `review_pending` 且 output 含 issue；Given rerun continuity Then 进 `continuity_checking`。
- 测试/风险回滚/文档：单测规则穷举；集成回退/自动 review/rerun。风险：误报回退 → hard/soft 分级+人工兜底，阈值可配；回滚停用 rerun 分支。更新 celery-tasks、features §7。

**R5 字幕 SRT** — P2 · 依赖 P4,P3,A1 · 1.5d
- 目标/范围/文件/接口：新建 `render/subtitle_service.py`（`format_srt`、`build_cues`、`generate_srt`）、`workers/tasks/subtitle.py` 路由 `subtitle.generate_episode`→audio。按镜头 order_no、对白行（空回落 shot.dialogue）、按字数比例分配 `duration_sec*1000`、跨镜头连续时间轴、最小 cue 200ms；`HH:MM:SS,mmm --> HH:MM:SS,mmm`；上传 `tenants/{tid}/projects/{pid}/episodes/{eid}/subtitles.srt`；task 记录 kind=subtitle succeeded。
- 验收：Given 多镜头多对白 Then 时间轴连续、比例分配、空对白跳过；格式边界（0/超 1 小时/毫秒补零）正确；对象存在含台词、任务记录存在。
- 测试/风险回滚/文档：单测格式/切分/跨镜头；集成上传+任务记录。风险：极短台词 0 时长 → 200ms 保底；回滚 R6 `subtitle=false`。更新 features。

**R6a 渲染 API、预设与 Preflight** — P0 · 依赖 G3,R1,P5,P7,G1 · 2.0d
- 目标/范围/文件/接口：新建 `render/presets.py`（`vertical_9_16` 1080x1920@30、`preview_720` 720x1280@30）、`render/schemas.py`、`render/router.py`、`render/_service.py`；`project/preflight.py` 注册 render checks。端点 `GET /render-presets`、`POST /episodes/{id}/render {preset, subtitle?, bgm?, ai_label?}`（`validate_episode('render')`，blockers → 409 `PREFLIGHT_FAILED`；快照按 order_no 冻结 `shot_versions`；要求全 approved/rendered、有 video output、output 审核 passed；建 `erik_render_job(queued)` + episode `rendering` + 入队 `render.episode` 202）、`GET /episodes/{id}/render-jobs`、`GET /render-jobs/{id}`、`GET /render-jobs/{id}/download`（302 到 `sign_media_url` + audit）。
- 验收：Given 未 approve/缺 video/缺审核/无镜头 Then blocker（`SHOT_NOT_APPROVED`/`MISSING_SHOT_OUTPUT`/`MODERATION_REQUIRED`/`NO_SHOTS`）→ 409；Given 合法 Then 202+job queued+episode rendering+快照冻结；Given 创建后改镜头 Then 快照不变；Given download Then 302 `/media/...`+审计。
- 测试/风险回滚/文档：单测 preflight；集成 API/快照/下载。风险：episode 状态新增 `rendering` 需检查约束与既有枚举兼容（迁移 `0003`）；回滚停路由+episode 状态脚本回退。更新 openapi、features、schema 文档。

**R6b FFmpeg 渲染流水线与 AI 标识** — P0 · 依赖 R6a,R5,A7,P5,G1,G8 · 3.0d
- 目标/范围/文件/接口：新建 `render/ffmpeg_pipeline.py`、`workers/tasks/render.py` 路由 `render.episode`→render。`render(session, job_id)`：`with_tenant`、Redis 锁 `lock:render:{job_id}`、置 running；阶段 normalize（scale+pad、fps、libx264 yuv420p、aac 48k）→ concat → 字幕（`generate_srt`+烧录，字体白名单 `FONT_NAME` 默认 Noto Sans CJK SC）→ 混音（bgm amix+loudnorm）→ AI 标识（显式 `drawtext` 右下角+box 文案可配；隐式 mp4 metadata `comment=ai-short-drama render={job_id} content={job_id}` 不可关）→ 上传 `…/render/{job_id}/final.mp4` → `guard_media(direction=output,target_type=render)` blocked → job failed `moderation_blocked`、episode 回 `in_production`、notify；通过 → job succeeded（output_url/duration_ms/render_meta={ffmpeg_version,font,preset,template_version}）+ 快照镜头 `approved→rendered` + episode `rendered` + event + notify + audit；失败 job failed 镜头不变；同 job 重跑覆盖输出幂等。
- 验收：Given mock 片段+approved+passed 审核 Then final 存在、ffprobe 1080x1920 h264+aac、metadata 含 render id、镜头 `rendered`、episode `rendered`；Given `subtitle=false` 不烧字幕；Given `ai_label.visible=false` Then metadata 仍在；Given 输出 BLOCK Then job failed、镜头不变、episode 回 `in_production`；Given 创建后改镜头 Then 按快照；并发触发单次执行。
- 测试/风险回滚/文档：集成 ffmpeg 全流程/审核阻断/快照/幂等（`@pytest.mark.ffmpeg`）；架构断言 render worker 无外网+资源限额。风险：字体缺失 → 镜像装 fonts-noto-cjk+box 退化；注入 → 参数列表+协议白名单；回滚停 render worker，job 可重跑。更新 architecture §6、features §9、deploy docker（ffmpeg/字体）。

**R7 通知中心（站内+邮件+偏好）** — P0 · 依赖 F6,F8,G1,F9 · 2.5d
- 目标/范围/文件/接口：新建 `notification/service.py`、`notification/router.py`、`workers/tasks/notify.py`；迁移 `0004_user_notification_prefs.py`（`erik_app_user.notification_prefs jsonb NOT NULL DEFAULT '{"in_app":true,"email":true}'`）；`core/notify.py` 委托 `notification.service.notify` + 入队 `notifications.send_email`；各任务通知统一走 `notify`。`notify(session, tenant_id, user_ids|None, kind, payload)`（None→租户 owner/admin；payload 白名单 id/数值键，禁 URL/token/PII）写 notification + email=true 入队；端点 `GET /notifications?unread=true`（cursor）、`POST /notifications/{id}/read`、`/read-all`、`PATCH /me/notification-settings {in_app?, email?}`；worker 幂等 `SETNX email:sent:{id}` TTL 1d、失败重试 3 次。
- 验收：Given notify Then notification 行+邮件任务入队；Given 重复 send_email Then 只发一封；Given email=false 只落站内；Given payload 含 `url/token/email` Then `ValueError`；Given unread/read/read-all Then 生效；Given reject/stale/预算告警路径 Then 各产生通知；跨租户 404。
- 测试/风险回滚/文档：集成通知/邮件幂等/偏好/载荷卫生/业务路径；迁移 upgrade/downgrade。风险：邮件外发失败 → 重试+站内兜底，ConsoleMailer 仅 dev；回滚 drop column+停路由。更新 openapi、architecture §4/§7、deploy docker（SMTP）。

### 3.5 运营后台、运维与安全（O1–O7，含 O1a/b）

**O1a 运营后台 API：租户/冻结/break-glass/审计/成本** — P0 · 依赖 M2,G1,G2,F11,F9 · 2.5d
- 目标/范围/文件/接口：新建 `modules/v1/admin/{__init__,service,router}.py`；`core/permissions.py` 支持 break-glass 下平台管理员带 `X-Tenant-Id`；`main.py` 注册。`GET /admin/tenants?q=`、`GET /admin/tenants/{id}/usage`、`POST /admin/tenants/{id}/freeze|unfreeze`（tenant.status=suspended/active + audit）、`POST /admin/tenants/{id}/break-glass {reason, ttl_minutes<=60}`（Redis `bg:{admin}:{tenant}` TTL + audit `admin.break_glass`；有效期内访问写 audit；缺失 → 403 `BREAK_GLASS_REQUIRED`）、`GET /admin/audit-logs?action=&target_type=&target_id=&from=&to=`（cursor 只读）、`GET /admin/costs?from=&to=`（按日/供应商/模型汇总 cost_amount/credits/margin）；全部 `require_platform_admin`。
- 验收：Given 非平台用户 Then 403；Given freeze Then 该租户创建任务 403 `TENANT_FROZEN`，unfreeze 恢复；Given 无 break-glass 带 `X-Tenant-Id` Then 403，授权后可访问并写审计、过期失效；Given audit-logs 过滤/cursor Then 正确；Given costs Then 与 generation_attempt 聚合一致。
- 测试/风险回滚/文档：集成权限/冻结/break-glass 过期/审计/成本聚合。风险：break-glass 审计泄漏 → 仅记 reason/ids；回滚移除路由，Redis key 自然过期。更新 openapi、features 运营后台。

**O1b 熔断器与失败任务重投/取消** — P1 · 依赖 O1a,M4,G2,G4,G5 · 2.5d
- 目标/范围/文件/接口：新建 `generation/circuit_breaker.py`（`is_open/record_failure/record_success/set_state`，`cb:{provider_model_id}` 冷却 60s；连续失败≥3 或最近 transient → open）；接入 `text_call.py`、`keyframe_service.py`、`video_service.py` 候选调用前后；`admin/router.py` 增 `GET/POST /admin/circuit-breakers`、`GET /admin/tasks?status=failed`、`POST /admin/tasks/{id}/redispatch`、`POST /admin/tasks/{id}/cancel`。redispatch：镜头阶段 kind 走对应 builder 建新任务；script/storyboard/subtitle/continuity 重置原 task 为 queued 并重新入队。
- 验收：Given open Then 跳过该候选并记录跳过原因；Given close Then 恢复；Given redispatch failed keyframe Then 新任务入队+hold；Given cancel Then 走 G2 语义并 release；非平台 403。
- 测试/风险回滚/文档：集成熔断 open/close/跳过/重投/取消；单测阈值/冷却。风险：Redis 不可用 → fail-open 不阻断生成；回滚手动 close 全部 key+停用调用。更新 openapi、architecture §5。

**O2 定时任务（reaper/purge/monthly grant）** — P1 · 依赖 G1,G2,A1,A2,F6,G9 · 2.0d
- 目标/范围/文件/接口：新建 `workers/tasks/maintenance.py`、`workers/tasks/billing_jobs.py`；`celery_app.py` 配置 beat（`workers.reap_stale_tasks` 120s、`maintenance.purge_soft_deleted` 86400s、`billing.grant_monthly_credits` 86400s）。`reap_stale_tasks(now)`：running 任务 started_at < now−2×队列 timeout → failed(transient)+回退+release+notify；attempt running 且 deadline 过期 → 失败；upload scanning >10min → rejected `scan_timeout`；终态 task 遗留 held → release。`purge_soft_deleted`：deleted_at 超 30 天物理删除 project/episode/scene/shot/asset（按外键顺序）+ 删对象 + 逐租户 audit。`grant_monthly_credits`：active/trialing 且 period_end<=now → 滚动周期 + ledger(grant)+加余额 + quota_usage 重置；幂等（ledger note=`period:{start}`）。
- 验收：Given 调早 started_at 的 running task Then failed+回退+release；Given scanning 超 10min Then rejected；Given 31 天 vs 29 天软删 Then 前者物理删除+对象删除；Given 到期订阅重复执行 Then 仅一次 grant。
- 测试/风险回滚/文档：集成注入 `now` 时钟；风险：purge 误删 → 先删子表+dry-run 日志；回滚关闭 beat 项。更新 celery-tasks Beat 表、runbook。

**O3 可观测性（结构化日志/trace/指标/Sentry）** — P1 · 依赖 F10,F7,G1 · 2.5d
- 目标/范围/文件/接口：新建 `core/logging.py`（structlog JSON：timestamp/level/service/request_id/trace_id/event）、`core/observability.py`（OTel 可选；Prometheus `task_created_total{kind}`、`task_succeeded_total`、`task_failed_total{kind,error_code}`、`task_duration_seconds`、`provider_call_duration_seconds{provider,model,outcome}`、`credit_consumed_total`；Sentry `send_default_pii=False`、`max_request_body_size="never"`、`before_send` 剥离 Authorization/token/prompt/input_snapshot）；`main.py` 增 `GET /readyz`（DB SELECT 1）、`GET /metrics`；`workers/celery_app.py` `task_prerun/postrun` 绑定并透传 request_id/trace_id；新增依赖 `prometheus-client`、`sentry-sdk[fastapi]`（OTel 可选组）。
- 验收：Given 请求 Then JSON 日志含 request_id；Given 任务入队 Then worker 日志同一 request_id；Given `before_send` 输入含 Authorization/prompt Then 输出剥离；Given 一次任务 Then 指标递增；Given `OTEL_ENABLED=false` Then 不抛错；`/readyz` DB 不可用 503。
- 测试/风险回滚/文档：单测日志/脱敏/指标/readyz；集成 task header 透传。风险：高基数标签 → 标签仅 kind/provider/model/outcome；`/metrics` 仅内网/令牌保护（nginx）；回滚环境开关降级。更新 openapi、architecture §8、deploy docker。

**O4 备份恢复脚本、镜像与 Runbook** — P1 · 依赖 F2,G9 · 2.5d
- 目标/范围/文件/接口：`backend/Dockerfile`（非 root app、固定基础镜像 digest、`uv sync --no-dev`、ffmpeg/fonts-noto-cjk/libmagic、HEALTHCHECK）；`deploy/scripts/backup.sh`（`pg_dump -Fc` 或 pgBackRest + 对象存储镜像/同步 + 清单+校验和，可选加密）、`restore.sh`（先 PG 后对象存储再 `storage.reconcile`）、`verify_backup.sh`（临时库校验）；`docs/ops/runbook.md`（备份恢复/密钥轮换/storage.reconcile/队列积压/熔断/冻结租户/遗留 hold/上线检查）；`tests/architecture/test_deploy_artifacts.py`。
- 验收：Given Dockerfile Then `USER app`、无 `:latest`、含字体+ffmpeg；Given 三脚本 Then `bash -n` 通过且 `--help` 退出 0；Given runbook Then 含「备份/恢复/密钥轮换/storage.reconcile/故障处理」章节；Given 演练环境 Then backup→清空→restore→verify 后数据与对象数一致。
- 测试/风险回滚/文档：架构测试+测试栈恢复演练（临时库/临时桶）。风险：备份未加密/未测恢复 → 演练门禁；回滚脚本只读不影响生产。更新 docs/deploy docker、README 运维、site 部署页。

**O5a 安全回归套件** — P0 · 依赖 A/G/R/O 后端任务 · 3.0d
- 目标/范围/文件/接口：新建 `backend/tests/security/{conftest,test_authz_matrix,test_cross_tenant_idor,test_rls_pool_leak,test_upload_attacks,test_xff_and_ratelimit,test_jwt_tamper,test_soft_delete_scope,test_payload_hygiene,test_hold_shortfall_and_stale}.py`；`pyproject.toml` 增 markers `ffmpeg/e2e/slow`。覆盖：全部含 `{id}` 路由 × 6 角色权限矩阵（枚举 `app.routes`）、跨租户 IDOR 全资源 404、RLS 连接池泄漏、上传攻击（伪装 MIME/SVG/HTML/zip bomb/超大图/未 ready 引用）、XFF+限流 429 Retry-After、JWT 篡改/过期/改密失效、软删 404 与 `/trash`/restore 权限、载荷卫生（事件/通知/审计无签名 URL/token/邮箱）、预扣并发/差额/stale/幂等。
- 验收：Given 新路由未挂权限 Then 矩阵测试失败；Given 每个用例 Then Given/When/Then 符合规格；套件本机 `uv run pytest tests/security -v` 全绿，暴露缺口就地修复。
- 测试/风险回滚/文档：本任务即交付套件；CI 接入在 O5b。风险：测试数据污染 → 独立 tenant fixture+清理；回滚禁用单个误报须附 issue 不得静默 skip。更新 architecture §7。

**O5b CI 安全门禁与夜间流水线** — P0 · 依赖 O5a,F12 · 1.0d
- 目标/范围/文件/接口：`.github/workflows/ci.yml` 增 security job（`tests/security -m "not slow"` 必跑）；新建 `ci-nightly.yml`（`-m slow`、pip-audit、Trivy、gitleaks、ffmpeg/e2e）；`tests/architecture/test_ci_workflow.py` 更新。
- 验收：Given PR Then lint/unit/integration/architecture/security 全部必需；Given 夜间 Then 全量+依赖/镜像扫描；Given 人为引入越权路由 Then PR security job 失败。
- 测试/风险回滚/文档：架构测试断言 workflow；风险：GitHub 托管环境差异 → 先用 `workflow_dispatch` 验证；Gitleaks 许可（F12 已知）→ OSS 版或镜像兜底；回滚仅回退 workflow。更新 docs/README、architecture §7。

**O6 新手 Seed 与默认数据** — P2 · 依赖 P1–P4,A4–A6,P5 · 1.5d
- 目标/范围/文件/接口：新建 `project/onboarding.py`（`seed_demo_tenant` 幂等）、`backend/scripts/seed_demo.py`；`auth/service.py` register 末尾调用（失败吞异常仅记日志）。创建示例资产（主角/配角/咖啡馆/竖屏都市）、项目、1 集、3 场景、6 镜头（含对白行、已绑定、`assets_bound`）。
- 验收：Given 新用户注册 Then 出现「示例短剧」项目（1 集 3 场景 6 镜头 4 资产、`assets_bound`、有对白）；Given 再次 seed Then 幂等不变；Given 注册事务回滚 Then 不留半个 demo。
- 测试/风险回滚/文档：集成注册/幂等/回滚。风险：注册耗时 → seed 失败不阻断注册；回滚注释调用即可。更新 README 使用说明、features。

**O7 E2E 验收链路** — P0 · 依赖全部 A/G/R/O、O6 · 3.0d
- 目标/范围/文件/接口：新建 `backend/tests/e2e/{conftest.py,test_mvp_flow.py}`、`docs/ops/acceptance.md`。fixture：TestClient + `CELERY_TASK_ALWAYS_EAGER=1` + e2e mock provider 路由 + ffmpeg 可用时渲染。单条 `test_mvp_flow`（marker `e2e`）：register(demo seed)→login→项目/剧集→导入剧本→structure→confirm→storyboard generate→presign 上传经 8090→complete→upload.scan→资产+版本+consent→bind-assets→preflight(generate)→keyframe→video submit+poll_due_attempts×2+finalize→tts→continuity→review approve→preflight(render)→render→download 302+`/media` 下载；断言各状态与账本（hold 全 settled、ledger 数与任务匹配、余额正确无负）。
- 验收：Given `uv run pytest tests/e2e -v` Then 全链路通过；无 ffmpeg 环境渲染步骤 skip 并显式标记；`acceptance.md` 把 PM/架构验收清单映射到用例名；Given 任一环节回归 Then E2E 失败。
- 测试/风险回滚/文档：E2E 作为发布门禁；风险：eager 与真实 worker 差异 → 关键路径显式调用 `poll_due_attempts`；回滚无（测试资产）。更新 docs/ops/acceptance.md、features §11。

### 3.6 前端工作台（FE1–FE10，含 FE10a/b）

**FE1 脚手架、运行时配置、API client 与类型生成** — P0 · 依赖 F12,docs/api · 2.0d
- 目标/范围/文件/接口：新建 `frontend/`（Vite+Vue3+TS+Pinia+TanStack Query+Naive UI+vitest+msw）：`package.json`、`vite.config.ts`、`public/config.js`、`src/api/client.ts`（`apiRequest` 注入 Bearer/`X-Tenant-Id`/`X-Request-Id`/`X-CSRF-Token`；错误 envelope → `ApiError(code,message,status,request_id,details)`；401 单次 refresh 重试）、`src/api/schema.d.ts`（`pnpm gen:api`）、`src/router/index.ts`、`src/i18n/`、`src/stores/session.ts` 骨架。
- 验收：Given msw 成功 Then 泛型解析；Given 错误 envelope Then `ApiError` 字段齐全；Given 请求 Then 自动头；Given 401 Then refresh 一次后重试成功；`pnpm vitest run`、`vue-tsc --noEmit`、`pnpm lint` 通过。
- 测试/风险回滚/文档：client 单测（msw）；风险：类型漂移 → Px1 校验；回滚独立目录可移除。更新 architecture §9、README 前端说明。

**FE2 认证页面与会话（Cookie refresh + CSRF）** — P0 · 依赖 FE1,F7,F8 + 后端改造 · 2.5d
- 目标/范围/文件/接口：`frontend/src/views/auth/*.vue`（Login/Register/VerifyEmail/Forgot/Reset/EmailChange）、`src/api/auth.ts`、`src/stores/session.ts`、`src/router/guards.ts`；同步修改 `backend/app/modules/v1/auth/{router,service}.py` 与 `tests/integration/test_auth.py`：login/refresh 下发 `refresh_token` HttpOnly+Secure(prod)+SameSite=Lax Cookie（path=/api/v1/auth），响应体 `{access_token, csrf_token}`；refresh 需 `X-CSRF-Token` 双提交；logout 清 Cookie。
- 验收：Given 登录 Then refresh 明文只在 Set-Cookie；Given refresh 无 CSRF 头 Then 403、带则成功；Given 刷新页面 Then `bootstrap()` 用 Cookie 恢复会话；Given refresh 失败 Then 登出跳登录；Given `TOKEN_REUSED` Then 强制重登提示。
- 测试/风险回滚/文档：后端 `test_auth.py` 更新+前端测试；风险：旧 JSON refresh 客户端兼容 → 兼容增量并保留过渡开关；回滚回退 auth 与 store。更新 openapi（响应字段增量）、docs/api。

**FE3 SSE 客户端** — P0 · 依赖 FE1,G8 · 1.5d
- 目标/范围/文件/接口：`frontend/src/api/sse.ts`、`src/composables/useProjectEvents.ts`。`start()` 先取 ticket（每次连接/重连重取）→ EventSource；去重键 `${type}:${entity_id}:${status}:${ts}`（最近 200）；按事件 invalidateQueries（shot.status_changed/task.updated/render.updated/review.created/comment.created/moderation.updated）；onerror 退避 1s→2s→5s→15s；卸载关闭。
- 验收：Given FakeEventSource Then 取票→建连→失效查询；Given 重复事件 Then 只处理一次；Given 断线 Then 重新取票重连；Given 卸载 Then 不再重连。
- 测试/风险回滚/文档：单测（注入 FakeEventSource/queryClient）；风险：SSE 不可用 → 任务页保留 5s 轮询兜底；回滚停用 composable。更新 architecture §9。

**FE4 项目/剧集/剧本页** — P0 · 依赖 FE1,FE3,P1,P2,P5 · 2.5d
- 目标/范围/文件/接口：`src/views/project/{ProjectListView,EpisodeListView,ScriptStudioView}.vue`。项目/剧集 CRUD、回收站恢复；剧本导入（显示 `max_script_chars`）、`script_status` 展示、结构化为异步（SSE/轮询到 structured）、结构化编辑、确认后跳分镜表；错误 `CONTENT_BLOCKED`/`QUOTA_EXCEEDED` 提示。
- 验收：Given 创建项目 Then 列表刷新；Given 导入成功 Then imported；Given 结构化 Then structuring+任务创建（mock）；Given 确认 Then 跳 `/storyboard`；Given 超字符上限 Then 提示。
- 测试/风险回滚/文档：msw 组件测试；风险：长剧本编辑性能 → textarea+字数提示；回滚路由隐藏。更新 features 流程。

**FE5 分镜表页** — P0 · 依赖 FE1,FE3,P3,P4,P6 · 3.0d
- 目标/范围/文件/接口：`src/views/storyboard/{StoryboardView.vue,ShotRow.vue,ShotDialogueDrawer.vue,useShotPatch.ts}`。场景分组+虚拟滚动镜头表（序号/景别/机位/运镜/动作/对白/情绪/时长/状态/操作）；行内编辑 `PATCH` 带 `If-Match: rev`，409 `STALE_WRITE` 重拉并提示；锁定/解锁、复制、删除、上移/下移（reorder）、批量改字段；对白抽屉 GET/PUT dialogues；生成分镜（scene/episode）与进度。
- 验收：Given 渲染 2 镜头 Then 单元格正确；Given 编辑 Then 带 If-Match；Given 模拟 409 Then 重新请求+提示；Given 锁定 Then 行编辑禁用；Given 上移 Then reorder 调用+顺序更新；Given 对白保存 Then PUT 正确。
- 测试/风险回滚/文档：组件测试（msw）；风险：>80 镜头性能 → 虚拟滚动+按场景分页生成；回滚隐藏路由。更新 features 分镜表。

**FE6 资产库页** — P0 · 依赖 FE1,A1–A5,A8 · 2.5d
- 目标/范围/文件/接口：`src/views/assets/{AssetLibraryView.vue,UploadDropzone.vue,AssetVersionDialog.vue,ConsentDialog.vue,useUpload.ts}`。上传：presign（按响应 `method`/`headers`/`fields` POST 或 PUT）→ 直传 → complete → 轮询 `/uploads/{id}` 到 ready/rejected（显示拒因）；类型/tag/搜索/分页、usage_count、归档/删除 409 `ASSET_IN_USE` 提示；版本对话框选 ready 上传作 ref_images（role 下拉）、激活返回 `affected_shots` 非空确认；授权登记（类型/主题/到期/授权书上传/状态）。
- 验收：Given 上传 Then pending→scanning→ready（mock）；Given 被拒 Then 显示原因；Given tag 过滤 Then 参数正确；Given 激活返回受影响镜头 Then 弹确认；Given consent 创建 Then 请求体正确；Given PUT 模式 Then 用 headers 而非 fields。
- 测试/风险回滚/文档：组件测试+upload composable 单测（POST/PUT 两模式）；风险：大文件直传失败 → 进度+重试；回滚隐藏路由。更新 features 资产库。

**FE7 镜头详情页** — P0 · 依赖 FE1,FE3,A6,G1,G2,G4–G7,G10 · 2.5d
- 目标/范围/文件/接口：`src/views/shot/{ShotDetailView.vue,BindAssetsPanel.vue,GeneratePanel.vue,TaskProgressPanel.vue}`。绑定面板（角色/场景/道具/服装+ref_images）提交 bind-assets；生成面板：keyframe/video/tts → 先 `GET /pricing/estimate` 显示预估 credits/可用余额/预算剩余 → 确认 → POST（Idempotency-Key）→ 进度（`GET /tasks/{id}` 轮询+SSE `task.updated`）；attempts 展开（provider/model/成本/耗时/错误）；重跑菜单（keyframe/video/tts/continuity）；锁定切换；stale 版本提示条；preflight blockers 展示。
- 验收：Given 点 keyframe Then 先 estimate 弹确认再 POST；Given 409 `STATE_CONFLICT` Then 提示；Given attempts Then 含成本/错误；Given stale 版本 Then 提示条；Given 绑定提交 Then 请求体正确；Given 余额不足 Then 禁用生成并展示原因。
- 测试/风险回滚/文档：msw 组件测试；风险：重复轮询 → SSE 驱动+5s 兜底；回滚隐藏路由。更新 features 生成流程。

**FE8 审片/版本/渲染页** — P0 · 依赖 FE1,FE3,R1–R3,R6 · 3.0d
- 目标/范围/文件/接口：`src/views/review/{ReviewQueueView.vue,ReviewDetailView.vue,VersionPanel.vue}`、`src/views/render/{RenderPanel.vue,RenderJobsView.vue}`。队列（pending+筛选）；详情：视频预览（`/media` 签名 URL）、批注列表+新增（timecode）+resolve；通过/驳回（`reason_code`+`back_to`+comment 必填校验）/需修改；版本列表/详情/恢复确认；渲染面板：预设、字幕开关、AI 标识文案（显式可改、隐式强制提示）、blockers、创建渲染、任务列表状态、下载（fetch 带 Authorization 取 blob 保存）。
- 验收：Given 驳回未选 reason_code Then 不提交；Given 通过 Then 队列移除；Given 带 timecode 批注 Then 渲染；Given blockers Then 禁用提交；Given 下载 Then fetch+`createObjectURL`；Given 恢复 Then 确认后调 restore。
- 测试/风险回滚/文档：组件测试（msw）；风险：签名过期 → 播放失败自动刷新签名一次；回滚隐藏路由。更新 features 审片渲染。

**FE9 通知/成本/回收站** — P1 · 依赖 FE1,R7,G1,P1 · 2.0d
- 目标/范围/文件/接口：`src/views/account/{NotificationsView.vue,NotificationSettings.vue}`、`src/views/billing/CostDashboardView.vue`、`src/views/trash/TrashView.vue`。顶栏铃（未读轮询）→ 列表/已读/全部已读/偏好；成本看板：项目选择、group_by（episode/shot/day）、credits/provider_cost/margin 表格+条形图、余额/held/available、预算进度（80/100% 高亮）、流水；回收站按类型列出+恢复（409 提示）。
- 验收：Given 未读/read-all Then 请求正确；Given 切换 group_by Then 参数与金额格式（credits 2 位、成本 6 位）正确；Given 恢复成功 Then 刷新、409 提示。
- 测试/风险回滚/文档：组件测试（msw）；风险：成本大表 → 分页/虚拟滚动；回滚隐藏路由。更新 features 成本。

**FE10a 运营后台 UI：供应商/路由/审核/审计** — P0 · 依赖 FE1,M2–M4,O1a,P5 · 2.5d
- 目标/范围/文件/接口：`src/views/admin/{AdminLayout.vue,ProvidersView.vue,RoutesView.vue,ModerationQueueView.vue,AuditLogView.vue}`；`src/router/guards.ts` `meta.requiresPlatformAdmin`（非管理员 403 页）。供应商列表/新建/编辑/`/test` 结果（含 `provider-presets` 一键创建、平台密钥新增/吊销/掩码列表）、模型目录（能力/默认参数/params_schema JSON 编辑）、价格（effective_from）、路由（kind/purpose/priority、增删改、`/preview` 展示候选链与跳过原因）、审核队列（blocked/manual_review+通过/拦截）、审计日志（过滤+分页）。
- 验收：Given 非平台管理员访问 `/admin/*` Then 403 页；Given 路由 preview Then 展示 skipped 原因；Given 用预设创建 Then 带出 adapter/base_url/credential_ref/default_models；Given `/test` Then 展示 `{ok,error}` 不泄露密钥；Given 审核操作 Then 调对应 API。
- 测试/风险回滚/文档：组件测试（msw）；风险：JSON 编辑错误 → 前端校验+后端 422 提示；回滚隐藏路由。更新 architecture §5、site 管理端截图。

**FE10b 运营后台 UI：任务/租户/成本/熔断 + `/me` 平台管理员标记** — P0 · 依赖 FE10a,O1b,O6 · 2.0d
- 目标/范围/文件/接口：`src/views/admin/{AdminTasksView.vue,AdminTenantsView.vue,AdminCostsView.vue,CircuitBreakersView.vue}`；后端 `GET /me` 返回 `is_platform_admin`（改 `auth/router.py`+测试）。失败任务列表+重投/取消；租户搜索/用量/冻结解冻/break-glass（reason+ttl）；毛利看板；熔断列表/手动 open/close。
- 验收：Given `/me` Then 含 `is_platform_admin`；Given 冻结 Then 调 API 并刷新；Given break-glass Then 展示有效期与审计提示；Given 熔断切换 Then 调 API 并更新；Given 成本筛选 Then 参数正确。
- 测试/风险回滚/文档：前后端集成测试；风险：break-glass 误操作 → 二次确认+必填 reason；回滚隐藏路由（`/me` 字段为兼容增量）。更新 openapi、features 运营后台。

### 3.7 安全增强（S1–S8）

**S1 应用层敏感字段加密、KMS/Vault 适配与密钥轮换** — P1 · 依赖 M3,G1 · 3.0d
- 目标/范围/文件/接口：扩展 `core/kms.py` 为 `CipherBackend` 协议（本地 AES-256-GCM；可选 Vault Transit / 云 KMS，按 env 选择、惰性加载、不引 SDK 进 modules）；密文格式 `v{ver}:{key_id}:{cipher}` 支持多密钥解密；新建 `backend/scripts/rotate_secrets.py`（重加密到新 key，旧 key 保留读取）；扩展敏感列加密：`erik_provider_credential.secret`（迁移到新格式）、`erik_asset_consent.subject_name/note`（PII，透明加解密）、`erik_app_user.totp_secret_enc`（S3）。明确范围决策：传输层由边缘 TLS 终止（runbook 固化），应用层负责落库敏感字段加密与轮换。
- 验收：Given 新密文 Then 格式含 ver/key_id；Given 轮换后 Then 旧密文可读、新写入用新 key；Given 未知 key_id Then 明确错误且不泄露密文；Given Vault 未配置 Then 本地 backend 正常；Given 只读 DB dump Then 敏感列非明文。
- 测试/风险回滚/文档：单测加解密/轮换/未知版本/KMS mock；集成 credential/consent 透明读写；风险：密钥丢失不可恢复 → 轮换保留旧 key+runbook 双人保管；回滚保留旧 key 兼容读取。更新 architecture §7、deploy docker「密钥管理」、runbook。

**S2 人机校验与 IP 风控/黑名单** — P1 · 依赖 F7,F8,v1.2 限流 · 2.5d
- 目标/范围/文件/接口：新建 `core/captcha.py`（`CAPTCHA_PROVIDER`: off/dev 通过/Turnstile/hCaptcha/自研图形；`verify(token, ip)`）、`core/risk.py`（IP 黑名单与失败计数窗口 `risk:ip:{ip}` Redis；管理员增删黑名单可选）；接入 `auth/router.py`（注册/登录/找回/邀请接受在阈值后要求 captcha；缺失/非法 → 422 `CAPTCHA_REQUIRED`）；`api` 中间件对黑名单 IP → 403 `IP_BLOCKED` + audit。
- 验收：Given 同 IP 连续失败超阈值 Then 后续要求 captcha；Given 缺/错 token Then 422；Given 黑名单 IP Then 403+审计；Given provider off（dev/test）Then 不阻断；Given 正常通过 Then 登录流程不变。
- 测试/风险回滚/文档：单测 provider/阈值/黑名单；集成登录/注册/找回；风险：供应商不可用 → 可配 fail-open（限流兜底）或 fail-closed；回滚 `CAPTCHA_PROVIDER=off`。更新 openapi、architecture §7、deploy docker env。

**S3 2FA（TOTP + 恢复码 + step-up 重认证）** — P1 · 依赖 F7,F9 · 3.0d
- 目标/范围/文件/接口：新建 `auth/twofa.py`；扩展 `auth/router.py`；迁移 `0005_user_twofa.py`（`erik_app_user.totp_secret_enc`、`totp_enabled_at`、`twofa_recovery_codes` 表：code_hash、used_at）。端点 `POST /me/2fa/setup`（secret+otpauth URI，加密存）、`POST /me/2fa/enable {code}`、`POST /me/2fa/disable {password, code}`、`POST /auth/2fa/verify {challenge_token, code}`、恢复码一次性使用；登录时已启用 → 返回 `mfa_required` 短期 challenge（Redis 单次），通过后发 access/refresh；`erik_tenant.settings.security.require_2fa` 强制 owner/admin；step-up 复用 challenge 用于 break-glass/敏感变更。
- 验收：Given 启用 2FA Then 登录先 `mfa_required`；Given 正确 TOTP Then 完成登录；Given 错误/重放 code Then 401+计数限流；Given 恢复码 Then 一次性失效；Given disable 缺密码或 code Then 422；未启用用户流程不变。
- 测试/风险回滚/文档：集成全流程/重放/恢复码/限流；单测 TOTP 窗口；迁移测试。风险：丢失设备 → 恢复码+管理员重置流程；回滚迁移 drop 列（保留备份），开关 `TWOFA_ENFORCED=false`。更新 openapi、features §3、architecture §7。

**S4 邮件 outbox、真实 SMTP 与邮件安全** — P1 · 依赖 F8,F9,R7 · 2.5d
- 目标/范围/文件/接口：扩展 `core/mail.py` SMTP 传输（`SMTP_HOST/PORT/USER/PASSWORD/TLS/FROM`）；迁移 `0006_email_outbox.py`（id, tenant_id, to_email, template, payload, status, attempts, next_attempt_at, sent_at, error）；事务内写 outbox，worker `email.send_outbox` 发送+指数退避+上限；console 仅 dev 且 token 链接脱敏。修复 F8/F9 遗留：邮件失败不再使请求 500；subject/tenant_name 去 CRLF；forgot-password 注册/未注册时序对齐；reset/change-email 后旧 token 失效；`/me/email-change` 完成后吊销旧会话。
- 验收：Given 事务回滚 Then outbox 无记录；Given 发送失败 Then 重试不阻塞主请求；Given header 含 `\r\n` Then 拒绝/剥离；Given 邀请/找回 Then 响应不因邮件失败 500；Given 改密 Then 未用 change-email token 失效；Console 不打印完整 token 链接。
- 测试/风险回滚/文档：集成 outbox 幂等/重试/CRLF/吊销；单测模板；风险：SMTP 限速 → 退避+死信告警；回滚切回 direct send（保留表）。更新 architecture §7、deploy docker SMTP、openapi（无）。

**S5 会话/令牌与认证 minor 收尾** — P1 · 依赖 F7,F8,F9,F10 · 2.0d
- 目标/范围/文件/接口：修复台账遗留：refresh 并发 CAS（`UPDATE … WHERE revoked_at IS NULL RETURNING`，防双旋转）、logout 用 `claims.tenant_id` 写审计、邀请 supersede（新邀请使旧 pending 失效）、成员移除后 pending invite 失效、`/tenants/current` PATCH 深合并或文档化、`require_permission` 对软删 404/403 一致、`/me` 返回 `is_platform_admin`（与 FE10b 协同，先加字段）。文件：`auth/{service,router}.py`、`tenant/service.py`、`core/permissions.py` 及测试。
- 验收：Given 并发 refresh 同 token Then 恰一成功一 401/`TOKEN_REUSED`；Given 新邀请 Then 旧 token 失效；Given 成员移除 Then 其 pending invite 失效；Given 多租户用户 logout Then 审计 tenant 正确；Given PATCH settings 部分字段 Then 其余保留。
- 测试/风险回滚/文档：集成并发 refresh/邀请/成员移除/多租户审计；风险：改动影响所有客户端 → 全量 auth 回归；回滚回退 SQL。更新 architecture §7、openapi（`/me`）。

**S6 缓存预热、限流韧性与 Redis 降级** — P1 · 依赖 v1.2 cache/ratelimit,G1,M4 · 2.0d
- 目标/范围/文件/接口：`core/cache.py` 增 `warmup()`（启动后台任务预热点：全局路由缓存、活跃租户权益，失败不阻断）+击穿/降级指标；`core/ratelimit.py`/`middleware.py` 支持按端点组 fail-closed（登录/注册/找回/邀请默认为 fail-closed，其余 fail-open）；Redis 不可用时统一降级日志+Prometheus `redis_fallback_total`。
- 验收：Given 启动 Then 预热填充关键 key 且 Redis 不可用不阻塞；Given 敏感端点 Redis 宕机 Then fail-closed 429+告警；Given 普通端点 Then fail-open+指标递增；Given 并发 miss Then singleflight 只打一次 DB（回归）。
- 测试/风险回滚/文档：单测预热/降级/分组；集成 Redis 断连（无效端口）；风险：fail-closed 误伤 → 仅白名单端点默认且可 env 覆盖；回滚 `RATE_LIMIT_FAIL_CLOSED=false`。更新 architecture §7、deploy docker env。

**S7 供应链安全（依赖/镜像/SBOM/gitleaks）** — P1 · 依赖 O5b,F12 · 2.0d
- 目标/范围/文件/接口：夜间流水线增 pip-audit、Trivy（api/worker 镜像）、SBOM（syft/docker sbom）归档、基础镜像 digest 校验、gitleaks 全历史；`deploy/compose/docker-compose.yml` 镜像统一 tag+digest pin（postgres/pgbouncer/rabbitmq/redis/minio/clamav/nginx）；`tests/architecture/test_supply_chain.py`；修复扫描出的高危项。
- 验收：Given CI Then 高危漏洞/伪造 secret 使流水线失败；Given compose Then 所有镜像 pin；Given release Then SBOM 附件；Given gitleaks Then 检出测试 secret。
- 测试/风险回滚/文档：架构测试断言 pin/workflow；风险：上游通告导致构建红 → 允许周更升级+例外记录；回滚放宽级别需记录。更新 docs/deploy docker 镜像清单、architecture §8。

**S8 安全演练与渗透测试预演** — P1 · 依赖 O5a,S1–S7 · 2.5d
- 目标/范围/文件/接口：编写 `docs/ops/security-baseline.md`（威胁模型/控制项/OWASP ASVS L2 映射）；对测试栈跑 ZAP baseline+手工用例（越权、IDOR、SSRF、上传绕过、JWT、XSS/CSP、CSRF、限流、敏感信息泄露）；产出 `docs/ops/security-review-v1.5.md` 并修复 P0/P1（每项附回归测试）。
- 验收：Given 演练清单 Then 每项有通过/失败/修复记录；Given P0/P1 Then 修复+新增自动化用例；Given 风险接受项 Then 有负责人与到期日。
- 测试/风险回滚/文档：`tests/security` 回归+新增；风险：扫描误报 → 人工复核留档；回滚无（文档+修复）。更新 architecture §7、README 安全说明、site 安全页。

### 3.8 模型与适配器（L1–L4）

**L1 文本供应商契约测试与录制 fixture** — P1 · 依赖 v1.2 adapters · 2.5d
- 目标/范围/文件/接口：新建 `backend/tests/contracts/` 与 `backend/tests/fixtures/llm/{openai,anthropic,gemini}/*.json`（成功/429/鉴权失败/内容拒绝/畸形 JSON 录制样例）；加固 `providers/adapters/{openai_compatible,anthropic,gemini}.py`（finish_reason 映射、429 Retry-After、超时分类、超大响应截断、refusal）；`backend/scripts/provider_smoke.py`（可选真实凭据冒烟，默认 dry-run，不进 CI）；`tests/unit/test_llm_contracts.py` 回放 fixture。
- 验收：Given 各 fixture Then 错误类型映射正确（transient/invalid/content）；Given user 注入文本 Then system/user 分离且 prompt 不进日志；Given 无凭据运行 smoke Then 提示后退出 0；Given 回放 Then 不触网。
- 测试/风险回滚/文档：契约测试（httpx.MockTransport+fixture）；风险：模型版本漂移 → fixture 标注录制日期+模型版本，季度更新；回滚 adapter 改动不改接口。更新 model-gateway 文档、architecture §5。

**L2 真实图像生成 adapter** — P0 · 依赖 M4,G4 · 3.0d
- 目标/范围/文件/接口：新建 `providers/adapters/image_openai.py`（Images generations/edits，b64 或 URL 经安全 HTTP 下载，size/quality/n 映射 `params_schema`，参考图 multipart）+ 至少 1 家兼容/国内实现（按商务优先级）；注册 `registry.ADAPTERS`；保留 `MockImageAdapter` 默认 dev；成本回写 `cost_amount`/`unit`（image 或 request）；`tests/unit/test_image_adapters.py`、`tests/integration/test_keyframe_real_adapter.py`。
- 验收：Given 真实 adapter+params Then 请求 URL/headers/body 符合协议（mock transport 断言）；Given 参考图 Then 以 edit/i2i 传入；Given 429/5xx Then `ProviderError(transient)` 触发 fallback；Given content 拒绝 Then 不 fallback；Given 成功 Then 字节经 A7 上传+隐式元数据。
- 测试/风险回滚/文档：单测（MockTransport）+契约 fixture；风险：计价单位差异 → `erik_model_price.unit` 与 `effective_price` 对齐（含 M4 修复）；回滚路由切回 `_mock`。更新 architecture §5、deploy docker 配置示例。

**L3 真实视频生成 adapter（两段式）** — P0 · 依赖 G5a/b/c,M4 · 3.0d
- 目标/范围/文件/接口：新建 `providers/adapters/video_*.py`（按商务选定至少 1 家，如 Sora 兼容/Kling/Runway）：实现 `submit_video/poll/fetch/cancel`、状态映射 pending/running/succeeded/failed、安全 HTTP 下载、尽力取消、能力声明 `capabilities`（duration/aspect/resolution/ref_image）；`tests/unit/test_video_adapters.py`、`tests/integration/test_video_real_adapter.py`。
- 验收：Given submit Then 返回 `provider_job_id` 且参数白名单映射；Given poll pending/running Then 可继续；Given succeeded Then fetch 返回 mp4+写 `cost_amount`；Given failed/content Then `content` 不 fallback；Given cancel Then 幂等；Given deadline Then worker 判 transient。
- 测试/风险回滚/文档：单测映射/错误分类/取消/下载 SSRF+fixture；风险：长轮询频率/成本 → `next_poll` 按供应商限流配置；回滚路由切回 `_mock`。更新 architecture §4/§5、model-gateway。

**L4 真实 TTS adapter 与音频审核** — P1 · 依赖 G6,M4 · 2.5d
- 目标/范围/文件/接口：新建 `providers/adapters/tts_openai.py`（`/audio/speech`：voice/model/format/speed → mp3）+ 可选国内 TTS；`voice_id` → provider voice 映射与默认音色；`providers/adapters/moderation_audio.py`（可选：转写/审核供应商；默认走文本词表+人工复核）；`tests/unit/test_tts_adapters.py`、`tests/integration/test_tts_real_adapter.py`。
- 验收：Given 对白行 voice_id/model Then 请求映射正确、mp3 上传+时长探测；Given 429/5xx Then transient fallback；Given 输入 BLOCK Then 不调用 provider；Given 无 voice_id Then 默认音色；Given 成功 Then 成本与 `estimate_credits` 单位对齐。
- 测试/风险回滚/文档：单测+集成；风险：音色克隆合规 → 与 A5 voice consent 联动；回滚 `_mock`。更新 architecture §5、features 合规。

### 3.9 存储与基础设施（T1–T5）

**T1 Compose worker 扩容与队列/资源** — P0 · 依赖 F2,A2 · 2.0d
- 目标/范围/文件/接口：`deploy/compose/docker-compose.yml` 增 `worker-image`(-Q image)、`worker-video`(-Q video)、`worker-audio`(-Q audio)、`worker-check`(-Q check)、`worker-render`(-Q render；无外网网络+CPU/内存限额)、`worker-media`(-Q media)，与 api 共镜像、非 root、健康检查、`depends_on healthy`；同步 `docker-compose.test.yml`；`tests/architecture/test_compose.py` 更新为 9 队列均有 worker、render worker 网络隔离、无 `:latest`、测试端口仅 loopback。
- 验收：Given `docker compose config -q` Then 通过；Given 新增容器 Then 非 root、仅 app/data 网络（render 无外网）、健康检查 `celery inspect ping`；Given 架构测试 Then 断言队列全覆盖；Given 测试 override Then 端口 loopback。
- 测试/风险回滚/文档：架构测试；风险：资源占用 → deploy limits + dev profile 精简；回滚删容器（任务留队列等待，不丢）。更新 architecture §8、docs/deploy docker 服务清单。

**T2 oss 实机兼容性与故障演练** — P1 · 依赖 v1.2 storage,T1 · 2.5d
- 目标/范围/文件/接口：按 README 搭建 `erikwang2013/oss` 实例，跑完整回归：`init_storage.py`、POST/PUT presign、nginx 8090 上传、`/media/` 网关读取、`head` 缺失对象/缺失桶语义、bucket policy 不支持时的匿名读替代方案（文档化或 nginx 加签）；`deploy/scripts/verify_storage.sh` 一键验证；`docs/ops/storage-compat.md` 报告+故障演练（存储不可用、上传超时、策略缺失、upstream 切换）与恢复步骤。
- 验收：Given oss 实机 Then `verify_storage.sh` 全项通过或明确差异+workaround；Given 关闭存储 Then API 返回统一错误不 500 泄漏；Given 切回 MinIO Then 零代码改动；Given 演练 Then 记 RTO/RPO。
- 测试/风险回滚/文档：实机脚本+复跑 `test_upload_storage_modes.py`；风险：oss 不支持 bucket policy → runbook 给出等价方案（公开读桶或 nginx 代理改造决策）；回滚 `S3_ENDPOINT/UPSTREAM=minio`+`PRESIGN_MODE=post`。更新 docs/deploy docker oss 章节、architecture §6、site 部署文档。

**T3 Redis 高可用与缓存预热/降级** — P1 · 依赖 S6,F2 · 2.5d
- 目标/范围/文件/接口：新增 `deploy/compose/docker-compose.ha.yml`（redis 主从+Sentinel×3，或文档化托管 Redis 接入方式与 `REDIS_URL` 约定）；验证限流/锁/SSE pubsub/缓存在主从切换下的降级行为；`docs/ops/redis-ha.md`（部署/切换/监控）；`tests/architecture/test_compose_ha.py`。
- 验收：Given HA override Then compose config 通过且 sentinel 健康；Given 主节点宕机 Then 缓存/限流按 S6 策略降级、SSE 客户端重连取票；Given 切换 Then 文档步骤可复现；Given 文档 Then 标明单机 compose HA 仅演示、生产建议托管 Redis。
- 测试/风险回滚/文档：架构测试+手工故障演练记录；风险：HA 复杂度 → 默认不启用 override；回滚不使用 HA override。更新 architecture §7/§8、deploy docker、runbook。

**T4 生产 DB 非特权运行角色收权** — P0 · 依赖 F3,F6 · 2.5d
- 目标/范围/文件/接口：新增 `backend/scripts/setup_roles.py` + 迁移 `0007_runtime_role_grants.py`：`app_migrator`（owner，迁移用）、`app_runtime`（非 owner、NOBYPASSRLS、无 CREATE，仅 DML+必要 EXECUTE/序列）；`Settings`/compose 拆分 `MIGRATION_DATABASE_URL` 与 `DATABASE_URL`；清理 `SessionLocal` 超级用户旁路（auth/tenant 主租户查找改 SECURITY DEFINER 函数或 `with_tenant`，worker `_task_tenant` 收口）；`tests/integration/test_runtime_role.py`；`tests/architecture` 扫描新表 GRANT 守卫。
- 验收：Given `app_runtime` 连接 Then 非 superuser/owner/BYPASSRLS；Given 未设 tenant Then 业务表 SELECT 0 行；Given `SET LOCAL app.tenant_id` 租户 A Then 仅见 A；Given UPDATE/DELETE audit_log 或 CREATE TABLE Then 拒绝；Given migrator `alembic upgrade head` Then 成功；Given 新迁移建表 Then 架构测试提醒 GRANT。
- 测试/风险回滚/文档：集成角色属性/RLS/权限+架构守卫；风险：旁路代码在运行角色下失败 → 本任务内列清单改造并用全套集成回归；回滚切回旧 `DATABASE_URL`（保留角色定义）。更新 architecture §3/§7、deploy docker（角色/迁移）、runbook。

**T5 备份恢复与升级演练** — P1 · 依赖 O4,G9,T4 · 2.5d
- 目标/范围/文件/接口：在测试/预发环境执行完整演练：PostgreSQL 全量+每日快照、对象存储镜像、加密（age/openssl）、干净环境恢复 + `storage.reconcile` + `verify_backup.sh`；`deploy/scripts/upgrade.sh`（拉新镜像→备份→migrator 迁移→滚动重启→健康检查→失败回滚上一 tag）；`docs/ops/drills/` 演练记录（RTO/RPO/改进项）；`docs/ops/slo.md` 之外不重复。
- 验收：Given 演练 Then PG 行数/对象数与备份时刻一致；Given 恢复后 Then `reconcile` missing/orphan 为 0 或可解释差异；Given 升级失败模拟 Then 回滚上一 tag 且健康检查通过；Given 记录 Then 含耗时与改进项。
- 测试/风险回滚/文档：脚本 `bash -n`+架构存在性+隔离环境演练；风险：数据量大 → 10% 样本+全量流程；回滚按 runbook 恢复上一备份。更新 docs/ops/runbook.md、docs/deploy docker、site 运维页。

### 3.10 平台体验、文档、站点与发布（Px1–Px6）

**Px1 OpenAPI SDK/TS 类型生成与契约校验** — P1 · 依赖 F12,FE1,O5b · 2.0d
- 目标/范围/文件/接口：新建 `scripts/gen_sdk.sh` 或 CI job：`openapi-typescript docs/openapi.json -o frontend/src/api/schema.d.ts` 并 diff 校验；生成轻量 Python SDK 到 `docs/sdk/python/`（或 `sdk/python/`）；`tests/architecture/test_sdk_contract.py`；README/site 链接。
- 验收：Given openapi 变更未重生成 Then CI 失败；Given `pnpm gen:api` Then 与提交一致；Given release Then SDK 版本号同步 `vX.Y.Z`。
- 测试/风险回滚/文档：架构测试+CI 步骤；风险：生成器版本漂移 → 固定版本；回滚停 SDK 生成保留一致性检查。更新 docs/README、site 开发者页。

**Px2 文档自动化与版本信息同步** — P1 · 依赖 Px1,O7 · 2.0d
- 目标/范围/文件/接口：新建 `scripts/check_docs.py`：校验 README/docs 版本号（含 `docs/openapi.json info.version`）、功能状态表、环境变量表与 `.env.example`/compose 一致、端点清单与 features 对应；新建 `docs/release-notes/v1.3.0.md` 等模板；CI `docs` job；features/architecture/lifecycle/pipeline SVG 在功能变化时更新。
- 验收：Given 发布准备 Then 版本/状态/环境变量/端点同步检查全过；Given 新增端点未入文档 Then 检查告警；Given release notes Then 覆盖变更/迁移/升级/已知问题。
- 测试/风险回滚/文档：脚本单测/CI；风险：误报阻断 → 允许显式 `docs-skip` 标注+复核；回滚关闭 job。更新 docs/README、site 同步流程。

**Px3 站点同步与发布流水线** — P1 · 依赖 dev `site/`、Px2 · 2.0d
- 目标/范围/文件/接口：更新 dev 分支 `site/`（14 页中英文）v1.3/v1.4/v1.5 内容：功能状态表、SVG、版本记录、下载/快速开始、API 文档链接；`deploy/site/` 构建部署脚本；`.github/workflows/site.yml`（死链/HTML/Lighthouse 预算、部署至 `package.erik.xyz/ai-short-drama/`）；站点与 README 版本一致性校验。
- 验收：Given 构建 Then 无死链、中英页面齐全、版本号一致；Given 静态访问 Then TTFB 达标（<10ms 量级）；Given 发布 tag Then 站点自动更新；Given 移动端/键盘导航 Then 基本可访问性通过。
- 测试/风险回滚/文档：链接检查/HTML 校验/截图；风险：`site/` 在 dev 分支与发布流程分离 → 发布说明明确合并步骤；回滚保留上一版本静态产物。更新 README 链接。

**Px4 新手体验、示例数据与快速开始** — P2 · 依赖 O6,FE4–FE7 · 1.5d
- 目标/范围/文件/接口：新建 `deploy/scripts/quickstart.sh`（生成强随机 `.env`、启动栈、alembic、seed_models、init_storage、可选 seed_demo）；`docs/quickstart.md`（15 分钟从注册到导出）；`tests/architecture/test_quickstart.py`。
- 验收：Given 全新机器 Then 按 quickstart 15 分钟内到达 seed 项目；Given 缺密钥 Then 自动生成且不回显；Given 步骤失败 Then 明确下一步提示。
- 测试/风险回滚/文档：脚本语法+文档步骤检查；风险：环境差异 → `--dry-run`+参数覆盖；回滚独立脚本。更新 README 安装步骤、docs/quickstart、site 快速开始。

**Px5 性能容量基准与 SLO** — P1 · 依赖 O3,G1,G5,R6 · 2.5d
- 目标/范围/文件/接口：基准脚本（`deploy/perf/k6/` 或 `backend/tests/perf/`）：API p95（分镜列表/资产搜索/估费）、并发预扣（20/50）、SSE 连接（500/2000）、任务吞吐（mock provider）、30 镜头渲染时长；`docs/ops/slo.md`（SLI/SLO：API 可用性/延迟、任务成功率、渲染时长、SSE 连接、扣费一致性；容量模型对应 architecture §12 阈值；扩容 runbook）；架构测试检查 SLO 指标名与 O3 指标对应。
- 验收：Given 基准环境 Then 报告含 p50/p95/p99/错误率/资源占用；Given 30 镜头单集 Then 渲染时长记录并与目标对比；Given SLO 文档 Then 每项 SLI 有对应 Prometheus 指标；Given 瓶颈 Then 形成优化 ticket 或确认接受。
- 测试/风险回滚/文档：基准可重复（固定 fixture）；风险：本地硬件偏差 → 记录环境，CI 仅跑 smoke；回滚无。更新 architecture §12、docs/ops/slo.md。

**Px6 私有化部署与升级体验** — P2 · 依赖 T4,T5,Px4 · 2.0d
- 目标/范围/文件/接口：`deploy/compose/docker-compose.prod.yml`（TLS 终止建议/证书挂载、资源限额、日志轮转、备份 sidecar、可选 read-only rootfs）、`deploy/scripts/backup_cron.sh`、`.env.prod.example`、`deploy/scripts/preflight_prod.sh`（强密钥/端口/网络/磁盘检查）、`docs/deploy/private.md`（离线镜像导入/内网仓库/升级回滚）；`tests/architecture/test_prod_artifacts.py`。
- 验收：Given `.env.prod.example` Then 无真实密钥且必填项齐全（含 `CREDENTIAL_ENC_KEY`/`TRUSTED_PROXIES`/`S3_*`/`SMTP_*`/`CAPTCHA_*`/`CLAMAV_*`）；Given prod compose Then 仅 nginx 对外、数据卷持久、资源限额；Given preflight Then 弱密钥/缺项失败；Given 手册 Then 可离线部署。
- 测试/风险回滚/文档：架构测试；风险：发行版差异 → 仅支持 Docker Compose v2+说明；回滚保留原 compose。更新 docs/deploy docker/private、README、site 私有化页。

### 3.11 遗留债务清理（D1–D4）

**D1 超长测试文件拆分（>500 行）** — P2 · 依赖 F8/F9/M2/M3/F10 测试 · 1.5d
- 目标/范围/文件/接口：拆分 `tests/integration/test_tenant_rbac.py`(925)、`test_credentials.py`(757)、`test_model_admin.py`(717)、`test_auth_email_flows.py`(698) 为按领域子文件，共享 fixture 提到 `conftest.py`/support 模块；合并重复 auth client fixture；用例集合保持不变。
- 验收：Given 拆分后 Then 每文件 <500 行且 `pytest -q` 用例名集合与拆分前一致；Given 共享 fixture Then 无重复清理逻辑。
- 测试/风险回滚/文档：全量测试回归；风险：fixture 作用域串扰 → 逐文件迁移单独跑；回滚 git revert。

**D2 后端 minor 清理** — P2 · 依赖 M2,M4,M5,P5,A1 · 2.0d
- 目标/范围/文件/接口：逐项修复并附回归测试：`/test` 真实 adapter 用能力检测而非 `_mock` 后缀（M2）、probe 错误脱敏/截断（M2）；`effective_price` 无定价候选跳过而非整体 NO_PRICE、params 校验覆盖 defaults/route、preview purpose 清理（M4）；`build_adapter` 异常按 attempt 失败处理、double-consume IntegrityError 幂等、`finish_attempt` 状态约束（M5）；`/script/structure` 未请求幂等头处理、失败重构清理策略、`_sanitize_categories` 白名单 key（P5）；quota 在 complete 复核（A1）。文件分布于 `generation/{service,route_resolver,text_call}.py`、`script/*`、`asset/*`。
- 验收：Given 每项 minor Then 有修复前失败/修复后通过的单测或集成；Given 真实 adapter `/test` Then 调 `ping()`；Given 无定价候选 Then 跳过并返回可解释原因；Given 并发重复 consume Then 幂等。
- 测试/风险回滚/文档：针对性单测/集成；风险：行为微调 → 只修测试覆盖的边界不改对外契约；回滚按项 revert。更新 progress 台账、dev 文档（如需）。

**D3 媒体/上传遗留收口（F4/A1/A2）** — P1 · 依赖 A3,T2,A7 · 2.0d
- 目标/范围/文件/接口：media bucket 匿名读策略 provision 脚本化+teardown 回归；nginx `/media/` rewrite 硬编码 `media` 改为可配 `S3_BUCKET`；`/upload/` 旧路由去留决策；ClamAV 镜像实机拉取验证+健康检查；PDF 元数据清洗或大小限制；`MEDIA_SIGN_SECRET` 字符集约束/envsubst 渲染测试；presign TTL 上限（与 A3 对齐）。
- 验收：Given `S3_BUCKET` 非 `media` Then 媒体网关仍可读；Given init_storage Then 策略/teardown 可重复；Given 含特殊字符密钥 Then 配置校验清晰失败或受限字符集；Given 超限 PDF Then 拒绝或清洗；Given ClamAV 容器 Then 实机健康检查通过。
- 测试/风险回滚/文档：集成上传/媒体网关回归+架构 nginx 断言；风险：模板变量变更影响部署 → 同步 compose env 与文档；回滚保留默认 `media`。更新 deploy docker、architecture §6。

**D4 架构护栏与开发体验** — P2 · 依赖 F12,T4 · 1.5d
- 目标/范围/文件/接口：import-linter `module_pattern` 支持 `app.modules.v2.*`；Alembic `env.py` 接 `Base.metadata` target_metadata（或文档化 autogenerate 约束）；OpenAPI 确定性测试改临时文件比较（不污染工作区）；CI uv 缓存 key 含依赖文件 hash；新建 `scripts/check_file_lengths.py`（对 `app/` 新增/修改文件 >500 行提醒）；pytest warning 过滤统一；`tests/architecture` 更新。
- 验收：Given 新增 v2 模块 Then 边界契约仍生效；Given 新增文件 >500 行 Then CI 警告（存量不阻断）；Given CI Then 缓存命中提升且 OpenAPI 校验不污染工作区。
- 测试/风险回滚/文档：架构测试；风险：护栏过严 → 仅新增文件阻断；回滚放宽配置。更新 architecture §2/§7、docs/README 开发约定。

### 3.12 任务统计

| 轨 | 任务 | 数量 | 人日 | P0 | P1 | P2 |
|---|---|---|---|---|---|---|
| A 资产 | A3–A8 | 6 | 14.0 | 4 | 2 | 0 |
| G 生成/计费 | G1–G4,G5a–c,G6–G10 | 12 | 27.5 | 10 | 2 | 0 |
| R 审片/渲染 | R1–R5,R6a,R6b,R7 | 8 | 18.5 | 5 | 2 | 1 |
| O 运营/安全 | O1a,O1b,O2–O7 | 9 | 20.5 | 4 | 4 | 1 |
| FE 前端 | FE1–FE9,FE10a,FE10b | 11 | 26.0 | 10 | 1 | 0 |
| S 安全增强 | S1–S8 | 8 | 19.5 | 0 | 8 | 0 |
| L 适配器 | L1–L4 | 4 | 11.0 | 2 | 2 | 0 |
| T 存储/基础设施 | T1–T5 | 5 | 12.0 | 2 | 3 | 0 |
| Px 平台/文档/站点 | Px1–Px6 | 6 | 12.0 | 0 | 4 | 2 |
| D 债务 | D1–D4 | 4 | 7.0 | 0 | 1 | 3 |
| **合计** | | **73** | **168.0** | **37** | **29** | **7** |

> 校验：37+29+7=73；总人日 ≈168（不含评审/等待），按 4.5–5 FTE × 12 周（+缓冲）≈270 可用人日，余量用于评审、返工与故障。

---

## 4. 依赖与并行策略

### 4.1 依赖图（关键边）

```mermaid
graph LR
  subgraph 资产
    A3; A4-->A5-->A6; A4-->A7; A4-->A8
  end
  subgraph 计费与任务
    G1-->G2-->G3; G1-->G10; A5-->G10; A6-->G10; G2-->G10
  end
  subgraph 生成
    G2-->G4; G3-->G4; A5-->G4; A6-->G4; A7-->G4
    G4-->G5a-->G5b-->G5c
    G2-->G6; G3-->G6; A5-->G6
    G3-->G7; G4-->G7; G5a-->G7; G6-->G7
    G2-->G8; G3-->G9
  end
  subgraph 审片与渲染
    G3-->R1; G8-->R1; G1-->R1
    G3-->R2; R1-->R2
    G8-->R3
    G2-->R4; G3-->R4; R1-->R4
    G3-->R6a; R1-->R6a; R6a-->R6b; A7-->R6b; G1-->R6b
  end
  subgraph 运营
    G1-->O1a; G2-->O1a-->O1b
    G2-->O2; G9-->O2; G1-->O2
    G5c-->O7; R6b-->O7; O1a-->O7; O6-->O7
  end
  subgraph 前端
    FE1-->FE2; FE1-->FE3-->FE4; FE3-->FE5; A4-->FE6; G1-->FE7; G3-->FE7; R1-->FE8; R6a-->FE8; FE10a-->FE10b
  end
  subgraph 加固
    G5c-->L3; G4-->L2; G6-->L4; A3-->D3; T2-->D3; F6-->T4-->T5
  end
```

> 注：`F*`/`M*`/`P*`/`A1`/`A2` 已交付，视作已完成节点；未画出的次要边见各任务「依赖」字段。

### 4.2 并行泳道（按角色）

| 时间窗 | 后端-生成/计费（Backend A） | 后端-审片/运营/安全（Backend B） | 前端（FE） | QA/安全 | DevOps/基础设施 | 文档/站点 |
|---|---|---|---|---|---|---|
| Iter 1 | G1→G2（+A3/A7 支援） | A4/A5/A6/A8 | FE1→FE2→FE3 | D1、S5 | T1 | Px1 预研（v1.2.0 已发布） |
| Iter 2 | G3,G4,G5a,G5b,G5c,G6,G7,G10 | G8、R5 预研、O4 预研 | FE4→FE5→FE6→FE7 | L1 契约夹具（QA 起） | T1 收尾 | OpenAPI/docs 同步→**v1.3.0** |
| Iter 3 | G9、R6b（与 B 协同） | R1,R2,R3,R4,R6a,R7 | FE8→FE9 | D3、O5a 起 | O4 脚本 | Px2 草案 |
| 缓冲（春节） | 余量/返工 | O2,O3,O4（独立）、S1 | 缓冲 | L1 收尾、D2 | S7 预研 | site 文案 |
| Iter 4 | O1b、O6、O2 收尾 | O1a、O5a 收尾、S2、S3 | FE10a→FE10b、FE9 收尾 | O5b、O7 E2E | O5b CI、S7 | 发布说明→**v1.4.0** |
| Iter 5 | L2,L3,L4 | S1,S4,S6、O1b 收尾 | FE 缺陷与 FE10 收尾 | L1 再对齐、S8 起 | T2,T3,T4 | Px1,Px2,Px3 |
| Iter 6 | L2–L4 缺陷、D2/D4 | S8、S6 收尾 | 试点反馈修复 | Px5 基准、O7 回归 | T5、Px6 | Px4,Px6、site 同步→**v1.5.0** |

### 4.3 关键路径

`A4 → A5 → A6 → G1 → G2 → G3 → G4 → G5a → G5b → G5c → R1 → R6a → R6b → O7 → v1.4.0`

- 缓冲点：A4（Iter 1 第 2 天）、G1（Iter 1 第 5 天）、G4（Iter 2 第 5 天）、R6b（Iter 3 第 8 天）、O7（Iter 4 第 8 天）。
- 关键路径上的任务不得并行压缩：任何一天延期直接顺延里程碑；非关键任务（A3/A7/A8/G6/G8/G9/G10/R2/R3/R4/R5/R7/O1–O4/S*/L*/T*/Px*/D*）应优先吸收延期。
- 前端关键链 `FE1 → FE2 → FE3 → FE4 → FE6 → FE7 → FE8 → FE10a → FE10b` 与后端并行，接口契约以 `docs/openapi.json`+`api.md` 为准，FE 用 msw 解耦；后端端点变更须当天推送 openapi 更新（Px1 校验）。

### 4.4 里程碑甘特表

| 迭代 | 周期 | 任务集合 | 出口判据（Exit Criteria） | Owner 角色 |
|---|---|---|---|---|
| Iter 1 | 12-28–01-08 | A3,A4,A5,A6,A7,A8,G1,G2,FE1,FE2,FE3,T1,D1,S5 | 资产库 CRUD/版本/授权/绑定/派生/搜索集成绿；预扣并发/差额/告警绿；任务 API/取消/幂等绿；FE 登录+会话+SSE 骨架；worker 架构测试绿；`v1.2.0` 已发布（tag 已打） | TL + Backend A/B + FE + QA |
| Iter 2 | 01-11–01-22 | G3,G4,G5a,G5b,G5c,G6,G7,G8,G10,FE4,FE5,FE6,FE7,L1（预研） | mock 全链路（绑定→关键帧→视频→配音→SSE→版本/stale→结算）集成绿；FE4–FE7 可用；openapi/docs/README 同步；**tag `v1.3.0`** | TL + Backend A + FE |
| Iter 3 | 01-25–02-05 | R1,R2,R3,R4,R5,R6a,R6b,R7,G9,FE8,FE9 | 审片/版本/批注/连续/字幕/渲染/AI 标识/通知/e2e 子集集成绿；ffmpeg 流水线测试绿；storage lifecycle 测试绿 | Backend B + FE + QA |
| 缓冲 | 02-08–02-19 | O2,O3,O4,S1,L1,D2 子项 | 独立任务可完成；无阻塞性未完成项 | 全员轮值 |
| Iter 4 | 02-22–03-05 | O1a,O1b,O2,O3,O4,O5a,O5b,O6,O7,S2,S3,FE10a,FE10b | 运营后台 API+UI；安全套件+E2E 进 CI 全绿；2FA/验证码；备份脚本/runbook；seed demo；**tag `v1.4.0`** | Backend B + FE + QA + DevOps |
| Iter 5 | 03-08–03-19 | L2,L3,L4,S1,S4,S6,S7,T2,T3,T4,Px1,Px2,Px3 | 真实图像/视频/TTS 契约测试绿；oss 兼容报告；运行角色集成绿；应用层加密/邮件 outbox/2FA 等安全项上线；SDK/文档/站点自动化 | Backend A + Security + DevOps + Docs |
| Iter 6 | 03-22–04-02 | T5,S8,Px4,Px5,Px6,D3,D4,缺陷收尾 | 备份恢复演练、安全预演、SLO 基准、quickstart/私有化/发布流水线完成；**tag `v1.5.0`**；试点就绪签收 | TL + DevOps + Security + Docs |

---

## 5. 团队分工与协作机制

### 5.1 角色与职责（兼岗假设）

| 角色 | 人数 | 主责 | 关键交付 |
|---|---|---|---|
| Tech Lead / PM | 0.5 | 范围冻结、任务派发/验收、合并门禁、发布与版本 | 里程碑 tag、范围变更裁决、进度看板 |
| Backend A（生成/计费/适配器） | 1 | G1–G10、L1–L4、S1/S4/S5 | 生成流水线、账本、供应商适配器 |
| Backend B（审片/运营/安全） | 1 | R1–R7、O1a/O1b、O2/O6、S2/S3/S6 | 审片渲染、运营后台、2FA/验证码 |
| Frontend | 1 | FE1–FE10、FE2 后端 cookie 改造、FE10b `/me` | 工作台与运营后台 UI |
| QA / Test | 0.5–1 | O5a、O7、D1、O3 回归、L1 契约夹具、Px5 基准 | 测试资产、E2E/安全套件 |
| Security | 0.5 | S1–S8、O5a 评审、S8 演练 | 安全基线、整改闭环 |
| DevOps / Infra | 0.5 | T1–T5、O3/O4 部署面、O5b/S7 CI、Px6 | Compose/CI/备份/升级脚本 |
| Docs / Site | 0.5 | Px1–Px4、release notes、README/docs/site 同步 | 文档站点与发布说明 |

### 5.2 RACI 摘要

| 工作域 | TL/PM | Backend A | Backend B | Frontend | QA | Security | DevOps | Docs |
|---|---|---|---|---|---|---|---|---|
| 资产/生成/计费 A* G* | A | R | C | C | C | C | I | I |
| 审片/渲染 R* | A | C | R | C | C | C | I | I |
| 前端 FE* | A | C | C | R | C | C | I | I |
| 运营/安全 O* | A | C | R | C | R(O5a/O7) | C | R(O3/O4/O5b) | I |
| 安全增强 S* | A | C | C | I | C | R | C | I |
| 适配器 L* | A | R | I | I | C | I | I | I |
| 基础设施 T* | A | I | I | I | C | C | R | I |
| 文档/站点/发布 Px* | A | I | I | C | C | C | C | R |
| 债务 D* | A | C | C | I | R | C | I | I |
| 里程碑发布 | R | C | C | C | C | C | C | C |

> R=负责执行，A=最终问责（TL/PM 或域主），C=协作/评审，I=知会。安全合规模板（consent/审核/AI 标识）由 Security 会签。

### 5.3 分支、worktree 与合并策略

- **基线收尾**：先在 `feat/v1.2` 提交文档改动（不含未跟踪 `.claude*`/`.agents`/`.swarm`/`ruvector.db` 工具产物），合并回 `main` 并打 `v1.2.0`；再开集成分支 `feat/v1.3`（自 `main`）。
- **每任务一 worktree + 一分支**：`feat/v1.3-<taskid>`（如 `feat/v1.3-G4`），基于集成分支；一任务一写者；共享文件（`main.py`、`celery_app.py`、`docker-compose.yml`、`docs/openapi.json`、`pyproject.toml`）由 TL/集成 owner 合并，其他任务通过 PR 提交变更意图。
- **合并**：PR 到 `feat/v1.3`，需 1 名评审（安全相关需 Security 评审）+ CI 全绿；迭代末 `feat/v1.3` 合入 `main`、打 tag、同步 `dev`（docs/`site/`）。禁止直接推 `main`；tag 只用 `vX.Y.Z`。
- **SDD 流程**：每任务先写 `task-<ID>-brief.md`（或复用现有 brief）→ 实现→测试→自检→review→修复轮（≤5）→ `task-<ID>-report.md` 更新 `progress.md`；任务报告必须列出偏离、风险、测试命令结果。
- **接口先行**：后端先提交 openapi/schema 变更或契约文档，前端以 msw 先行；跨轨共享的 `transition_shot`/`payment`/`events` 签名在 §3 已冻结，变更需 TL 批准并通知 FE/QA。

### 5.4 评审与测试门禁

1. 代码评审：规格符合性 + 质量（可读/边界/错误/日志/无密钥）+ 安全（权限/RLS/输入校验/载荷卫生）。
2. 每任务 Definition of Done：lint（ruff）、mypy、lint-imports、相关 unit+integration+architecture 全绿；新增端点 openapi 已再生；文件 <500 行；无新增 secret；docs 更新或标注由 Px2 同步。
3. 安全影响任务（A5/A6/G1/G2/G8/O1a/O5/S*/T4/FE2）：额外跑 `tests/security` 相关用例并让 Security 会签。
4. 发布门禁：全量 `pytest`（unit+integration+architecture+security+e2e）绿；单 head alembic；已执行升级/回滚演练（v1.4+）；已更新 release notes。

### 5.5 协作节奏

- 每日异步站会（15 分钟）：昨日完成/今日计划/阻塞；阻塞 >4h 升级 TL。
- 每周二/四：设计评审+代码评审窗口（每次 ≤45 分钟）。
- 迭代节奏：Day 1 启动（范围确认、任务认领、依赖复核）→ Day 4-5 中期检查（燃尽/阻塞）→ Day 9 代码冻结 → Day 10 验收/回顾/发布。
- 度量：迭代燃尽、CI 绿率、review 返工轮数、新增测试数/覆盖率变化；连续 2 天偏差 >20% 触发范围调整（砍 P2 → 砍 P1 顺序由 TL 决定）。

### 5.6 风险登记（Top 10）

| # | 风险 | 概率 | 影响 | 缓解 | 触发条件/应对 |
|---|---|---|---|---|---|
| 1 | 真实视频/图像供应商接入的不确定性（商务、配额、API 变更） | 高 | 高 | L2/L3 以 mock transport+录制 fixture 先行；供应商可配置；`_mock` 永久兜底；Iter 5 前拿凭据/文档 | 触发：Iter 5 第 1 周无凭据 → 以 mock 契约交付并把真实外呼冒烟降级为「试点时执行」，版本注记已知限制 |
| 2 | FFmpeg 渲染稳定性/字体/CPU 资源 | 中 | 高 | 镜像固定 ffmpeg+fonts-noto-cjk；独立 render worker 限资源；分阶段产物；`@pytest.mark.ffmpeg` 集成；字体缺失退化 box 水印 | 触发：render 失败率 >10% 或 p95 >10min → 降并发/拆阶段/增 worker，必要时降级 720p 预设 |
| 3 | 应用层加密/密钥管理导致凭据不可读或数据丢失 | 中 | 高 | 多 key 版本 `v{ver}:{key_id}:`；轮换保留旧 key；runbook 双人保管；预发演练 | 触发：解密失败告警 → 回退到上一 key 并保留新旧并存，禁止直接覆盖旧 key |
| 4 | 生产 DB 角色收权破坏现有 superuser 旁路（auth/tenant/worker） | 中 | 高 | T4 内先盘点并改造 `SessionLocal` 旁路为 SECURITY DEFINER/`with_tenant`；全量集成在 `app_runtime` 下回归；分阶段切换 | 触发：staging 切换后 5xx/RLS 拒绝 → 立即切回旧 `DATABASE_URL`，修复后再切 |
| 5 | 前端工作台进度滞后阻塞试点 | 中 | 高 | FE1–FE3 首迭代完成；后端先推 openapi/契约；msw 解耦；P2/P1 可滑 | 触发：Iter 2 末 FE5 未完成 → 砍 FE9 高级图表，保 FE4–FE8 主链路 |
| 6 | 计费口径偏差（hold 差额、单位、并发超扣、缓存计费） | 中 | 高 | G1 并发/幂等/估算单测+集成；L2–L4 与 `unit` 对齐；对账脚本（成本 vs ledger）；缓存命中 release | 触发：对账差 >1% 或负余额频发 → 冻结结算发布 hotfix + 重算对账 |
| 7 | 安全/合规缺口（2FA/验证码/加密未上线，或安全套件发现高危） | 中 | 高 | S 轨排入 Iter 4–5；O5a/O5b 进 CI；S8 预演；合规检查点进发布清单 | 触发：安全套件红或 S8 P0/P1 → 阻断发布，修复+回归后再发 |
| 8 | oss 实机兼容性差异（bucket policy/HEAD 404/presigned POST 不支持） | 高 | 中 | T2 实机验证；`verify_storage.sh`；runbook 给出替代方案（put 模式、公开读桶或 nginx 代理） | 触发：verify 失败 → 切 `S3_PRESIGN_MODE=put`+按 runbook 配置；仍失败则 v1.5 仅支持 MinIO 并注明 |
| 9 | Worker/队列/资源争用（RabbitMQ 积压、render CPU 抢占、poll 延迟） | 中 | 中 | T1 容器隔离+资源限额；队列深度/轮询延迟指标（O3）；扩容阈值（architecture §12） | 触发：队列深 >100 或 poll 延迟 >30s → 增 worker 副本/render 独立主机 |
| 10 | 迭代范围膨胀 + 春节假期造成里程碑滑坡 | 高 | 中 | 范围冻结（`scope-freeze.md`）；P2 可滑出；春节缓冲只排独立任务；燃尽图跟踪 | 触发：连续 2 天偏差 >20% → TL 砍 P2→P1 最低价值项并公告 |

---

## 6. 质量与安全验收门禁

### 6.1 阶段测试矩阵

| 阶段 | 单元 | 集成 | 架构 | 安全 | 契约 | E2E | 性能/演练 |
|---|---|---|---|---|---|---|---|
| Iter 1 | 状态机/CAS、媒体签名、账本舍入、upload composable 单测（FE 有 vitest） | 资产 CRUD/版本/授权/绑定/派生/搜索、预扣并发、任务 API | 新模块 import 边界、RLS 覆盖、compose worker、nginx | 越权/跨租户/载荷卫生用例（随任务） | openapi diff | — | — |
| Iter 2（v1.3.0） | 生成服务分支、SSE 白名单、提示词快照 | keyframe/video 两段式/tts/rerun/batch/preflight/SSE | import 边界、OpenAPI 确定性、alembic 单 head | 生成权限/幂等/预扣越权 | openapi diff | ▲ E2E 子集（无渲染） | — |
| Iter 3 | 连续性规则穷举、SRT 格式、版本恢复 | 审片/批注/连续性/字幕/渲染/通知/G9 | worker 隔离、RLS | 审片权限/通知载荷卫生 | — | ▲ E2E 子集（含渲染） | ffmpeg 本地基准 |
| Iter 4（v1.4.0） | 熔断/2FA/验证码/provider 预设 | 运营后台、break-glass、redispatch、seed、邮件 | CI workflow、deploy 产物、compose | 全套 `tests/security` 进 CI | — | ✅ 全链路 `test_mvp_flow` | 备份恢复脚本冒烟 |
| Iter 5 | KMS 轮换、captcha、outbox、adapter 单测 | oss 实机、运行角色、邮件出箱、真实 adapter（mock transport）、缓存降级 | supply-chain pin/SBOM | 安全套件回归+新用例 | LLM/图像/视频/TTS 契约 fixture | 回归 | oss 故障演练 |
| Iter 6（v1.5.0） | 零散 | 全量回归 | 全部 | S8 整改项回归 | SDK/TS 类型 diff | E2E 全量 | 基准报告、备份恢复演练、SLO 基线 |

> 图例：✅ 必跑且阻断发布；▲ 发布前必跑（可在分阶段 E2E 内）；— 不适用。每个任务的测试要求见 §3 各任务行。

### 6.2 性能与容量目标（与 architecture §12 阈值一致）

| 指标 | 目标 | 测量/触发 |
|---|---|---|
| 读接口 API p95（分镜列表/资产搜索/估费） | ≤300ms（本机基线） | Px5 基准；超阈值先查 N+1/缺索引 |
| 任务创建 p95（含预扣与配额校验） | ≤500ms | 并发预扣测试 |
| 并发预扣无超扣 | 20/50 并发 0 超扣、0 负 available | G1 集成 + Px5 |
| SSE 连接 | 单实例 2k 连接无错误（网关前） | 超阈值→多实例/网关调优（architecture §12） |
| 异步任务轮询延迟 | poll 间隔 8–15s，poll_jobs 批处理 ≤5s | 超阈值→增加 poller 实例 |
| 单集 30 镜头渲染时长 | ≤10 分钟（预发硬件）；超 10min 触发阈值评估 | R6b/Px5 基准 |
| 任务成功率 | 单镜头首跑 ≥70%（mock/真实试运行校准），重跑后 ≥90% | features §11 验收指标 |
| 单集 30 镜头人工 | ≤1 天（试点校准） | 试点度量 |
| 容量扩展触线（另立项） | 生成表 >50M 行、任务并发 >200、SSE >2k、episode >80 镜头 | architecture §12 |

### 6.3 合规检查点（每版本必须逐项签核）

- [ ] **AI 标识**：成片显式水印/角标（文本可配，不可缺省关闭）+ 隐式元数据（render_job_id、content 编号）；独立产物（关键帧/视频/配音/派生图）写隐式元数据。
- [ ] **授权留痕**：A5 consent 有效（likeness/voice/copyright）；真人肖像/声音克隆未授权时 422 `CONSENT_REQUIRED`；授权到期/撤销阻断生成。
- [ ] **内容审核门禁**：文本/参考图/关键帧/视频/配音/成片输入输出均过 `guard_*` 并留 `erik_moderation_record`；blocked 不自动重跑，仅人工复核。
- [ ] **审计只追加**：管理操作/break-glass/预算 force/冻结/密钥吊销/提权/导出下载均写 audit；事件/通知/审计/日志不含签名 URL/token/PII。
- [ ] **隐私最小化**：载荷白名单（G8/R7）；数据留存清理（G9）；软删与回收站语义一致；错误响应不泄漏输入（422 去 ctx）。
- [ ] **凭证安全**：无密钥入库/入日志；凭据密文 + 轮换（S1）；SMTP/第三方密钥仅 env 或加密存储 + 脱敏探测（M2/S4）。
- [ ] **访问控制**：`/admin/*` 仅平台管理员；2FA 可强制（S3）；break-glass 带 TTL+reason+audit；跨租户 404；RLS 在运行角色下生效（T4）。

### 6.4 发布检查清单（每个 `vX.Y.Z` tag 前）

1. [ ] 版本号同步：`backend/pyproject.toml`、README/README.en、docs 标题版本与日期、`docs/openapi.json info.version`、`site` 版本记录、`frontend/package.json`（如有）。
2. [ ] 变更审阅：所有 PR 已合并到 `main`；CHANGELOG/release notes（`docs/release-notes/vX.Y.Z.md`）完成；范围外变更已确认。
3. [ ] 数据迁移：`alembic heads` 仅 1 个；在旧库上执行 `alembic upgrade head` 通过；新迁移向后兼容/可回滚；新表/列 `GRANT` 完成。
4. [ ] 测试门禁：lint/unit/integration/architecture/security（+e2e，v1.4+）全绿；`docs` 一致性检查通过；OpenAPI 确定性 diff 为空；SDK/TS 类型已再生。
5. [ ] 文档与站点：features/architecture/deploy/README 更新；dev 分支 `docs/` 同步；`site/` 构建无死链并更新版本记录。
6. [ ] 部署演练：在测试栈按 release 镜像执行部署/升级脚本、健康检查 `/healthz`（+`/readyz`）、回滚上一 tag 演练；备份已执行（升级前）。
7. [ ] 发布操作：release 提交（仅版本号信息）+ annotated tag `vX.Y.Z` + GitHub Release（notes、镜像 digest、SBOM 附件）+ 静态站点发布。
8. [ ] 回滚方案：记录上一稳定 tag、镜像 digest、迁移回滚/兼容策略（expand/contract）、数据备份位置与恢复命令；watch 24h 关键指标（5xx、任务失败率、队列深度、扣费一致性）。
9. [ ] 签核：TL/PM 最终确认；Security 对合规检查点签核（§6.3）。

---

## 7. 近期 2 个迭代启动清单（Next Actions，20 项）

> 目标：Iter 1–2（2026-12-28 → 2027-01-22）可立即派发。每项标注理由与依赖；前 4 项为「开工前置」。

| # | 任务 | 理由 / 为何现在做 | 依赖 | 责任 | 建议起止 |
|---|---|---|---|---|---|
| 1 | **v1.2.0 剩余收尾**：补 `.env.example` 缺失键（`CREDENTIAL_ENC_KEY`、`API_RATE_LIMIT_*`、`RATE_LIMIT_FAIL_CLOSED`、`CLAMAV_*`、`S3_PRESIGN_MODE`、`S3_UPSTREAM`、`TRUSTED_PROXIES`、`S3_PUBLIC_ORIGIN`、`SMTP_*`）；其余发布项（文档提交、全量测试 453 passed、合并 `main` `22526fd`、`v1.2.0` tag/Release、同步 `dev`、工具目录未入库）已于 2026-12-26 完成 | `.env.example` 缺键会导致新环境按样例部署失败；其余基线/回滚点已成立 | 无 | TL + DevOps | 12-28（0.5d） |
| 2 | **T1 Compose worker 扩容** | G4/G5/G6/R4/R6 本地/集成运行前提；先立 9 队列容器，后续任务只填代码 | F2/A2✓ | DevOps | 12-28 → 12-30（2d） |
| 3 | **A3 媒体网关** | 小体量、贯通媒体读链路；补 F4 TTL 缺口；解锁 A7/R6/FE 预览 | F4✓/F1✓ | Backend A | 12-28 → 12-29（2d） |
| 4 | **A4 资产/版本 CRUD** | 资产库核心，A5/A6/A7/A8/FE6/G4 的共同前置；先做可并行铺开 | A1✓/F11✓ | Backend A | 12-29 → 01-02（3d） |
| 5 | **A5 授权记录与校验** | 合规硬要求；A6/G4/G6 依赖 | A4 | Backend A | 01-02 → 01-04（2d） |
| 6 | **A6 绑定 + `transition_shot`** | 状态机入口；同时解锁 G3/G4/G10；`transition_shot` 签名冻结 | A4/A5/P3/P7✓ | Backend A | 01-04 → 01-06（2.5d） |
| 7 | **A7 media.derive** | 生成产物缩略图/预览/隐式元数据依赖；R6b 依赖 ffmpeg 工具层 | A1✓/A4 | Backend B | 01-02 → 01-05（2.5d） |
| 8 | **A8 资产搜索/引用统计** | 影响面小、解耦；FE6 列表接口 | A4 | Backend B | 01-05 → 01-07（2d） |
| 9 | **G1 计费核心** | 所有生成任务前置；并发超扣是最高风险点，最早验证 | M5✓/F6✓/F9✓ | Backend A | 01-04 → 01-07（3d） |
| 10 | **G2 `prepare_task` + 任务 API** | G4/G5/G6/G7/G10 的统一任务入口；含幂等/取消 | G1 | Backend A | 01-07 → 01-09（2.5d） |
| 11 | **FE1 脚手架/API client** | 前端前置；openapi 类型生成与错误 envelope 先固化 | F12✓/docs/api | Frontend | 12-28 → 12-30（2d） |
| 12 | **FE2 认证页 + Cookie/CSRF 后端改造** | 所有页面入口；后端 auth 改动必须尽早以暴露兼容问题 | FE1/F7✓/F8✓ | Frontend + Backend B | 12-30 → 01-04（2.5d） |
| 13 | **FE3 SSE 客户端** | FE4–FE8 进度刷新统一入口；按 G8 契约先行 mock | FE1（G8 契约） | Frontend | 01-04 → 01-06（1.5d） |
| 14 | **D1 测试文件拆分** | 后续 30+ 任务会加测试；先把 4 个 >500 行文件拆掉，避免继续膨胀 | F8/F9/M2/M3/F10✓ | QA | 12-29 → 12-31（1.5d） |
| 15 | **S5 认证/session minor 收尾** | 消掉 refresh CAS/邀请 supersede/audit 等遗留，FE2 依赖 refresh 行为 | F7/F8/F9/F10✓ | Backend B | 01-05 → 01-08（2d） |
| 16 | **G3 状态机全表 + 版本写入/stale** | Iter 2 首个任务；G4/G5/R2 依赖；A6 已建 `transition_shot` | A6 | Backend A | 01-08 起（2.5d，Iter 2 第 1–2 天） |
| 17 | **L1 契约夹具与 provider smoke 脚本** | 可与 Iter 1 并行；为 Iter 2/5 的真实 adapter 定回放基线 | v1.2 adapters✓ | QA + Backend A | 01-06 → 01-08（2.5d 起） |
| 18 | **O4 备份脚本/Runbook 初稿** | 运维独立、春节缓冲期主力；先写脚本骨架+runbook，T5 演练依赖 | F2✓/G9（可先含 PG 部分） | DevOps | 01-07 → 01-09（起） |
| 19 | **Px1 OpenAPI/TS 类型校验** | 小改动换长期契约保障；FE1 之后立即接上依赖文件 | F12✓/FE1 | Docs + FE | 01-06 → 01-08（2d 起） |
| 20 | **Iter 1 启动包**：冻结本计划、创建 `feat/v1.3` 集成分支、建 SDD 台账（`progress-v1.3.md`）、每任务 brief/worktree、确认 Iter 1 任务认领 | 无启动包则并行工作会互相踩文件 | 无 | TL | 12-28 上午 |

**Iter 1 验收会（2027-01-08）需检查**：A3–A8、G1、G2、FE1–FE3、T1、D1、S5 全部有报告并合入 `feat/v1.3`；§1.5 Iter 1 Exit Criteria 逐项勾选；风险登记 #4/#6 有结论；Iter 2 任务（G3–G8、G10、FE4–FE7）已认领。

---

## 附录 A：本次核验的基线事实（只读）

- 仓库：`main`，`22526fd`（v1.2 相关提交：`3daabc4` 图示、`9b7f005` 安全/限流、`76f484f` 存储双模式、`4585d00` LLM adapter/预设、`28b10dc` 源码头、`6940881` 文档、`22526fd` 功能深拆与规划）；tag `v1.2.0` 已创建并发布 GitHub Release；工作树仅 `.gitignore` 修改及未跟踪工具文件（`.agents/`、`.claude-flow/`、`.claude/`、`.mcp.json`、`.swarm/`、`AGENTS.md`、`CLAUDE.md`、`ruvector.db`）。
- 代码：`docs/openapi.json` 71 paths / 93 schemas（`info.version=1.2.0`）；`backend/tests` 50 个 `test_*.py`；`backend/alembic/versions` 2 个迁移；`deploy/compose/docker-compose.yml` 12 服务；`frontend/`、`site/`、`docs/ops/` 不在工作树（`site/` 仅在 `dev` 分支）。
- 未直接核验/受限项：`deploy/compose/.env.example` 因权限设置无法读取/修改，其缺键结论引自 v1.2 三份报告与 A2 报告；发布时全量测试 `453 passed`；子计划 01–03 与 `docs/openapi.json` 未逐行通读（按 master plan/progress/features 摘要引用）。

## 附录 B：原 67 项任务 → 本计划映射

- 已完成（不改）：F1–F12、M1–M6、P1–P7、A1–A2。
- 未完成一对一：A3–A8、G1–G4、G6–G10、R1–R5、R7、O2–O7、FE1–FE9。
- 拆分：G5 → G5a/G5b/G5c；R6 → R6a/R6b；O1 → O1a/O1b；FE10 → FE10a/FE10b。
- 新增：S1–S8、L1–L4、T1–T5、Px1–Px6、D1–D4。
