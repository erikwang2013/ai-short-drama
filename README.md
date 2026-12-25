# AI 短剧生产系统 · 规划文档

一套生产内核 + 三种工作台皮肤（快速创作 / 工作室 / 企业）。
当前目录只有规划产物，尚未开始写代码。

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/plan.md](docs/plan.md) | 总体取舍、模块边界、9 周 MVP 排期、验收指标、迭代路线 |
| [docs/schema.sql](docs/schema.sql) | PostgreSQL 核心表 DDL（36 表 + audit_log 月分区 + RLS，PG18/UUIDv7）+ 最小 seed（plan / provider / provider_model / model_route） |
| [docs/model-gateway.md](docs/model-gateway.md) | 多模型接入与配置：provider / provider_model / provider_credential / model_route / model_price、路由解析与 fallback、BYOK 安全、后台 API |
| [docs/api.md](docs/api.md) | REST API 清单（/api/v1）与 SSE 事件 |
| [docs/celery-tasks.md](docs/celery-tasks.md) | 队列划分、任务清单、镜头状态机、审核门禁、幂等/重试/取消、沙箱与序列化约束 |
| [docs/mode-config.md](docs/mode-config.md) | 三种模式的配置矩阵与 feature flag 示例 |
| [docs/pm-additions.md](docs/pm-additions.md) | 第一轮 PM 评审补充（P0 已合入基线；P1/P2 为 backlog） |
| [docs/pm-additions-r2.md](docs/pm-additions-r2.md) | 第二轮 PM 评审补充（P0 已合入基线；P1/P2 为 backlog） |
| [docs/pm-additions-r3.md](docs/pm-additions-r3.md) | 第三轮 PM 评审补充（P0 已合入基线；P1/P2 为 backlog；范围就此冻结） |
| [docs/pm-additions-r4.md](docs/pm-additions-r4.md) | 第四轮 PM 评审补充（安全加固收尾：代理转发头、账号双重验证、软删作用域、载荷卫生、DNS rebinding 等；P0 已合入基线） |
| [docs/scope-freeze.md](docs/scope-freeze.md) | 第五轮评审结论：**范围冻结**，不再新增 P0；仅登记 backlog 与变更控制规则 |
| [docs/architecture-readiness.md](docs/architecture-readiness.md) | 架构就绪清单：W1 实现约定、PoC、扩容阈值、CI 架构护栏（已合入基线） |
| [docs/superpowers/plans/](docs/superpowers/plans/) | **开发任务计划**：总纲 + 8 份子计划，共 67 个任务（F12/M6/P7/A8/G10/R7/O7/FE10），按 W1–W10 排期、可逐任务执行 |
| [docs/architecture-review.md](docs/architecture-review.md) | 架构评审：5 项架构级调整（两段式 provider 任务、RabbitMQ、媒体网关、UUIDv7/model_price、GIN+活跃任务唯一约束）+ 选型确认与落地顺序（已合入基线） |
| [docs/adr/](docs/adr/) | 5 项架构决策记录（队列与两段式任务、媒体网关与大对象、数据层、前端工程、可观测性与部署） |
| [docs/architecture-review-r2.md](docs/architecture-review-r2.md) | 架构评审第二轮：attempt 记账、陈旧结果、hold 差额、DB 配额真相源、PgBouncer/asyncpg、媒体派生与网关定型（P0 已合入基线） |

## 规划中的关键取舍

1. Tenant 统一承载个人/团队/企业，不建 organization/workspace 两层。
2. 资产统一为 `asset + asset_version`（type 区分角色/场景/道具/服装/风格）；授权留痕独立 `asset_consent`。
3. 镜头引用资产用 `uuid[]` + 应用层校验，不建中间表。
4. 所有生成（含 LLM 结构化）都落 `generation_task`，统一记录模型/prompt/seed/成本/错误。
5. 审核 MVP 一行一条（review），多级审批 Phase 3 再加。
6. 编排用模块化单体 + Celery，不上工作流引擎。
7. 分镜按场景拆分生成，禁止整集一次输出。
8. 状态流转用 CAS UPDATE，任务幂等靠 idempotency_key + input_hash，扣费靠 ledger 唯一索引。
9. 合规门禁默认开启：输入/输出内容审核 + 人工复核队列、导出 AI 显式+隐式标识、授权记录校验。
10. 安全基线默认开启：Argon2id、refresh 轮换 + 重用检测、限流、上传扫描、对象级授权 + RLS、审计只追加。
11. 删除为软删（回收站），保留期后定时物理清理。
12. 导出默认竖屏 9:16 1080×1920，平台预设可扩展。
13. 对白按说话人/音色结构化（`shot_dialogue`）；生成与渲染都用不可变输入快照（`input_snapshot` / `render_job.shot_versions`）。
14. 协作安全：镜头 `rev` 乐观锁 + `locked` 锁定；资产引用保护（被引用禁删、换版返回受影响镜头）。
15. 配额在入口执行（存储/任务队列/剧本长度/镜头数/每日消费上限），超限即拒。
16. 运行期安全：Celery 仅 JSON 序列化、FFmpeg 沙箱（无网络 + 协议白名单 + 资源上限）、token 只存哈希 + `auth_version` 即时失效、平台/租户管理员分离与 break-glass 审计、审计表仅 INSERT。
17. 计费预扣：入队写 `credit_hold` 占用 available，成功结算、失败/取消释放；`summary` 区分 balance/held/available。
18. 权限即时生效：成员移除/降权/租户冻结即自增 `auth_version`，旧 token 立即失效。
19. 幂等语义：同 `Idempotency-Key` 不同 payload → 409 `IDEMPOTENCY_CONFLICT`；整集 preflight 提前列出 blockers 与预估费用。
20. 存储生命周期：生成产物计入配额，保留 N 版 + 失败产物 7 天 TTL + 孤儿清理；安全基线测试（权限矩阵/跨租户/RLS 池化/预扣并发）进 CI 门禁。
21. 队列：Celery + RabbitMQ broker，Redis 只做缓存/限流/SSE/锁；视频生成两段式（submit → poll_jobs → finalize），worker 不 sleep 等长任务。
22. 媒体访问统一走媒体网关 `/media/{key}?t=...`（MinIO 仅内网）；大对象不进 PG。
23. 数据层：PG18 + `uuidv7()`；`model_price` 表；`cost_amount numeric(18,6)`；数组 GIN 索引；同镜头同阶段单活跃任务唯一约束；版本号行锁取号。
24. 架构决策记录在 `docs/adr/0001–0005`（队列、媒体、数据层、前端工程、可观测性与部署）。
25. 多模型接入配置（DB 驱动）：`provider` → `provider_model` → `model_route`（tenant?×kind×purpose×priority 形成 fallback 链）→ `model_price`（挂在模型上按生效时间版本化）；租户 BYOK 存 `provider_credential`（密文、只写不读）。新增供应商 = adapter 类 + 后台配置。
26. 路由服务端解析并写入任务 `input_snapshot`（候选链/合并参数/取定单价），客户端不能指定 provider/model；transient 失败或熔断按 priority fallback（≤2 次），`content`/`moderation_blocked`/`invalid` 不 fallback。
27. 模型配置变更全审计（`model.*`）；`base_url` 仅 https + 白名单、禁内网；`byok` / `custom_model_route` 为套餐 feature。
28. 调用记账：`generation_attempt` 记录每次重试/fallback 调用（provider_job_id、成本、耗时、错误）；`generation_task` 留逻辑作业与汇总，poll/finalize 按 attempt 走。
29. 陈旧结果：任务快照记 `shot_rev`，完成时 rev 变化/已锁定 → 版本标 `stale`、不更新 current、不推进状态、通知，仍按成功结算。
30. 计费差额：实际 > hold 时差额从 available 扣，余额可为负（仅差额）并阻断新任务；并发配额以 DB 计数为准（Redis 只做限流/缓存）；PgBouncer 下 asyncpg `statement_cache_size=0`。
31. 媒体网关定型 nginx `secure_link` HMAC；派生媒体 `thumb / poster / H.264-AAC preview` 由 `media.derive` 异步生成；`audit_log` 按月分区；`provider_credential.key_version` 支持 KMS 轮换。
32. 安全收尾：nginx 唯一入口 + `forwarded-allow-ips`（限流/审计只信可信代理 XFF）；改邮箱双验证（旧邮箱通知）；JWT 校验 alg/iss/aud/exp；软删按 ID 一律 404；SSE/通知/审计只放实体 id 与状态；media token TTL ≤10min；BYOK/结果 URL 防 DNS rebinding；独立生成资产写隐式 AI 元数据；留存清理覆盖 prompt/原始报文/预览；分支保护 + lockfile 校验。
33. 架构就绪：W1 头两天先做 3 个 PoC（PG18+PgBouncer、nginx secure_link、Celery+RabbitMQ 两段式）；架构护栏进 CI（import-linter、RLS 覆盖扫描、Alembic 单头、OpenAPI diff）；扩容阈值（异步作业 >200、单集 >80 镜头、attempt >5000 万行等）到点再演进；组件库定 Naive UI。

## 待确认的假设

- 团队按 后端 2 + 前端 1 + 产品/AI 1 估算 9 周计划 + 1 周缓冲（共 10 周）；人少按比例拉长。
- 运行环境要求：PostgreSQL 18（`uuidv7()`）与 RabbitMQ；若只能 PG16/17 需应用层生成 UUIDv7/ULID。
- 前端组件库与 SSE/乐观锁客户端细节见 `docs/adr/0004`。
- 模型接入为 DB 驱动的多供应商配置（provider/provider_model/route/price），MVP 每类至少接 1 家、建议 2 家以启用 fallback；具体供应商与报价待商务确认。
- MVP 计费只做 credit 账本 + 估费 + 三级预算校验 + 告警，不接支付。
- 内容安全审核由「规则 + 模型供应商审核」组成，独立审核服务 / 自建审核模型 Phase 2 再评估。
- 合规口径（生成式 AI 标识、深度合成、微短剧备案）待法务确认。
- 私有化目标环境未定（Phase 3 再确认 compose 或 K8s）。
