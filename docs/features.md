# 功能文档

> 状态：v1.3.7（2026-12-28）。v1.3.7 为安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变；v1.3.6 为文档 / 规划发布：新增大数据分析链路实施计划（Flink 直写 Doris `doris_direct` / Flink + Paimon + Doris `lakehouse`，默认关闭，P2 backlog，详见 [实施计划](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)），不改变运行时功能；v1.3.5 补充已有未验证管理员验证恢复接口（`POST /api/v1/auth/verify-email/bootstrap`）、可选 `SMTP_*` 邮件投递适配器、`/readyz` 失败日志与数据库 3 秒连接超时、`uv.lock` 冻结安装与静态站点安全 / 无障碍增强；v1.3.4 已交付管理员引导令牌与邮箱验证、可信代理解析、`/readyz` 数据库就绪检查与静态站点无障碍审计。本文描述产品面向用户的功能设计与验收口径；实现进度见 [README.md](README.md) 的「当前交付状态」，技术实现见 [architecture.md](architecture.md)，功能/架构/请求周期/生命周期图见 [README](../README.md)。

## 1. 一句话定位

支持 AI 生成短剧的**生产状态管理系统**：把故事/剧本结构化为分镜，绑定角色、场景、道具、服装等资产，通过异步流水线生成关键帧、视频、配音、字幕并合成导出；同时支持人工审核、版本管理、批量重跑、成本治理与多租户协作。

系统支持 AI 视频生成（图生视频），核心是：**用结构化镜头数据驱动生成，用资产库保障一致性，用状态机与任务队列保障可重跑，用审片与版本保障可交付，用多租户与计费支撑三类业务**。

## 2. 目标用户与三种模式

同一套内核 + 三种前端皮肤，差异由 `erik_plan.features` + `erik_tenant.settings` + 前端皮肤决定（详见 dev 分支 [mode-config.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/mode-config.md)）。

| 模式 | 用户 | 核心诉求 | 产品形态 |
|---|---|---|---|
| 快速创作（personal，P1） | C 端个人创作者 | 低门槛、快出片、便宜 | 向导式、模板化、一键生成、少量替换（换镜头/角色/配音） |
| 工作室生产（team，P0/MVP） | MCN / 小工作室 | 批量、协作、资产复用、成本可控 | 分镜表、资产库、批量任务、审片队列、成本看板 |
| 企业项目（enterprise，P2） | B 端制作团队 | 权限、审批、审计、私有化、SLA | 多级审批、审计导出、API、私有化、组织隔离 |

## 3. 角色与权限（RBAC）

| 角色 | 范围 | 典型权限 |
|---|---|---|
| owner | 租户 | 全部 + 计费 + 删租户 |
| admin | 租户 | 成员、设置、模型路由、套餐内配置 |
| producer | 租户/项目 | 建项目、审批、批量重跑、看成本 |
| editor | 项目 | 分镜编辑、资产绑定、发起生成 |
| reviewer | 项目 | 审片通过/驳回 |
| viewer | 项目 | 只读 |

租户角色（`erik_tenant_member.role`）∪ 项目角色（`erik_project_member.role`）共同授权；平台管理员与租户管理员分离（`/admin/*` 仅平台角色 + MFA/break-glass 审计）。

## 4. 功能地图

| 领域 | 功能 | 当前状态 |
|---|---|---|
| 项目管理 | 项目/项目成员/预算/归档与回收站/恢复 | ✅ 已交付（P1–P2：项目/成员/回收站恢复、剧集与剧本导入） |
| 剧本 | 剧本导入（字符上限/审核）、LLM 结构化（场景/角色/动作/对白）、人工编辑与确认生成场景 | ✅ 已交付（P2/P5：导入、结构化任务、编辑与确认；审核门禁已接入） |
| 分镜 | 按场景生成分镜（不整集一次输出）、分镜表编辑（增删/复制/排序/锁定/批量改字段）、对白行（说话人/音色/情绪）、批注 | 🟡 部分交付（P3/P4/P6：生成/编辑/乐观锁/锁定/排序/复制/批量更新/对白行；v1.2.1：`order_no` 唯一索引、锁定镜头禁重排、对白 bump rev、`replace` 并发保护、直连镜头配额锁、`If-Match` 400；批注由 R3 落地） |
| 资产库 | 角色/场景/道具/服装/风格资产与版本、参考图、标签、授权记录（肖像/声音/版权）、引用保护（禁删被引用资产 / 换版返回受影响镜头）、派生媒体 | 🟡 部分交付（A1–A2：上传预签名/完成确认/存储配额、Magic bytes/ClamAV/去 EXIF/媒体审核；v1.2.0 支持 MinIO / erikwang2013/oss 双存储与 `S3_PRESIGN_MODE=post|put`；v1.2.1：complete 复核配额、拒绝回收用量、入队失败补偿、类型纠正重命名、媒体类型白名单统一；资产/版本/授权/绑定/派生 A3–A8 规划中） |
| 生成流水线 | 估费确认 → 关键帧 → 视频（两段式）→ 配音（按对白行）→ 字幕 SRT；失败可重跑；批量重跑；整集 fan-out | 🟡 部分交付（M5/P5/P6 文本任务引擎、结构化与分镜生成、直接扣费；v1.2.1：G1 预扣/结算/释放/预算/每日上限/告警/估费已就绪；v1.3.0：单源视频导出与 ASR 字幕/文字叠加；关键帧/视频/配音/多镜头渲染 G2–G12、R5b/R6 规划中） |
| 一致性 | 资产 ID 绑定 → 参考图注入 → 轴线/站位/服装连续规则 → 生成后校验 + 人工审片；陈旧结果不覆盖当前版本 | 🟡 部分交付（P7：Preflight 校验框架；A6 资产绑定与 R4 规则校验规划中） |
| 审片 | 审片队列、通过/驳回/需修改（驳回需 reason_code + back_to）、批注、版本列表/详情/恢复 | 🟡 部分交付（P5：审核人工复核队列；审片/版本 R1–R3 规划中） |
| 渲染导出 | 导出预设（竖屏 9:16 1080×1920 默认、预览 720）、分阶段 FFmpeg 合成（9:16/字幕/响度归一/显式水印+隐式元数据）、成片审核、下载 | 🟡 部分交付（2026-12-26 增量：源视频上传导出任务、20 个国内外平台预设、1080p/2K/4K/5K/8K、7 种比例、fps 与帧区间调整、文字叠加烧录、AI 标识与元数据、下载；基于镜头流水线的 R6 分阶段合成仍规划） |
| 字幕与文字叠加 | 根据视频语音自动生成字幕（ASR）、手动新增/修改文字、拖拽文字位置、时间轴与样式、导出烧录 | ✅ 已交付（2026-12-26：`erik_video_text_overlay` + CRUD/PATCH 拖动接口；ASR `captions.transcribe` 任务与 `asr_mock`/`asr_openai` 适配器；导出快照烧录） |
| 模型网关 | 多供应商/多模型接入配置、按 kind × purpose 路由、能力校验、参数白名单、transient fallback（≤2）、熔断、版本化计价、租户 BYOK | ✅ 已交付（M1–M6 + v1.2.0：OpenAI 兼容 / Anthropic Claude / Google Gemini 适配器与国内外主流供应商预设；管理端可配置接口地址与加密密钥并探测连通性；v1.2.1：`NO_PRICE` 跳过候选、合并参数校验、`unit` 估费、`structured_output` 能力校验、`base_url` 白名单、目录 N+1、消费幂等、attempt CAS；熔断 O1 规划） |
| 计费与成本 | credits 账本、`erik_credit_hold` 预扣/结算/释放、三级预算、每日上限、80%/100% 告警、估费接口、成本-收入毛利看板 | 🟡 部分交付（M5 + v1.2.1 G1：直接扣费与可用额度、`create_hold/settle_hold/release_hold`、三级预算、每日上限、80%/100% 告警、单位估费、成本与用量端点；与关键帧/视频/配音流水线集成及成本看板 UI 随 G4–G10/FE 落地） |
| 通知与协作 | 站内通知 + 邮件、通知偏好、审片/驳回/失败/预算告警、回收站 | 规划（R7；F8 基础邮件发送已交付，支持可选 `SMTP_*` 适配器；通知中心/outbox 重试仍规划） |
| 审核与合规 | 输入/输出双向内容审核门禁、人工复核队列、AI 显式+隐式标识、独立产物隐式元数据、授权校验 | 🟡 部分交付（P5/A2：文本与媒体审核门禁、人工复核队列、审核留痕；完整 AI 标识/授权校验随 R6/A5 落地） |
| 安全 | RLS + 对象级授权、跨租户 404、Argon2id + JWT 轮换/重用检测、上传扫描、SSRF/DNS rebinding 防护、审计只追加 | 🟡 部分交付（F1–F12/M1–M3/A1–A2 + v1.2.0/v1.2.1：RLS、Argon2id+JWT、全局 API 限流与租户 `api_rpm`、邀请/密码校验限流、登录/找回时序对齐、refresh 并发 CAS、跨租户登出、重置作废改邮箱 token、邮件日志脱敏、生产密钥强度/媒体签名密钥/ClamAV 校验、限流 fail-closed 选项、缓存 TTL 抖动/singleflight/负缓存、安全头、SSRF/凭据加密、审计只追加且 `app_rls` 仅 SELECT/INSERT、管理员引导令牌与已验证邮箱校验、可信代理解析与 `/readyz` 就绪检查；应用层字段加密、验证码/WAF、2FA 与安全专项 O5 收尾） |
| 业务关停开关 | 平台级运行时业务关停开关（注册、租户创建、成员邀请、文件上传、LLM 生成、ASR 字幕、视频导出、计费预扣）、管理端开关、审计、租户侧状态查询 | ✅ 已交付（v1.3.1：`erik_feature_switch`、`/admin/switches`、`/system/switches`、503 `FEATURE_DISABLED`；审核/审计/登录/只读不可关） |
| 运营后台 | 租户/用量、任务失败重投、审核队列、模型路由与单价、熔断开关、break-glass、审计日志、毛利、关停开关/套餐 UI | 规划（O1a/O1b、FE10a–c；v1.3.1 已有开关 API） |
| 静态官网 | 中英文 12 页、独立语言图片、three.js 动效、搜索、灯箱/打赏弹框、404、SEO、发布影片 | ✅ 已交付（`site/`，随主分支发布；已同步 v1.3.7，聚焦已发布能力与版本记录） |
| 一键安装 | `deploy/scripts/install.sh` 自动生成随机密钥 `.env`、构建启动 14 服务 Compose 栈、健康检查、迁移、存储初始化与模型种子 | ✅ 已交付（v1.3.2） |
| 发布影片 | Cinetic Studio 代码渲染 21.5s 发布片（原创配乐 + 可编辑源码） | ✅ 已交付（`docs/media/cinetic/`） |

## 5. 端到端生产流程

1. **建项目 / 导剧本**：创建项目与剧集，导入剧本原文（字符上限由 `limits.max_script_chars` 控制）。
2. **结构化确认**：异步 LLM 提取场景/角色/动作/对白 → 人工修改 → 确认生成场景（`script_status: imported → structuring → structured → confirmed`）。
3. **分镜**：按场景生成分镜（可 `replace` 重建），分镜表人工编辑 / 排序 / 复制 / 锁定；镜头编辑带 `rev` 乐观锁（`If-Match`，冲突 409 `STALE_WRITE`）。
4. **资产绑定**：绑定角色/场景/道具/服装 + 参考图；校验租户、类型、授权；镜头状态 `storyboard_ready → assets_bound`。
5. **生成**：先估费（`GET /pricing/estimate`）并确认 → 关键帧 → 视频（两段式）→ 配音（按对白行）；每步输入/输出审核门禁；失败回退对应阶段可单镜头/批量重跑。
6. **连续性与审片**：规则校验（资产连续/轴线/站位/时长/参考图）→ 审片队列（通过/驳回/需修改）→ 版本对比与恢复。
7. **合成导出**：导出前 preflight 校验（全部镜头 approved、输出审核通过、无缺失视频/预算）→ FFmpeg 分阶段合成 → AI 标识 → 成片审核 → 下载。

**预检（preflight）**：`POST /api/v1/episodes/{id}/preflight {action: generate|render}` 返回 blockers、warnings、预估 credits 与可用余额，纯读无副作用。

## 6. 镜头状态机

```
draft → storyboard_ready → assets_bound
  → keyframe_generating → keyframe_ready
  → video_generating → video_ready
  → continuity_checking → review_pending
  → approved → rendered
```

- 所有流转只能经 `transition_shot(shot_id, expect, to, **fields)` 的 CAS `UPDATE ... WHERE status = ANY(:expect)`。
- 失败回退到对应阶段（`failed_stage` + `last_error`）；审核不通过不自动重跑；审片驳回按 `back_to` 回到 `storyboard_ready`/`keyframe_ready`/`video_ready`。
- 同镜头同阶段只允许一个活跃任务（DB 唯一约束 → 409 `TASK_ALREADY_ACTIVE`）。
- 任务完成时若镜头 `rev` 已变化或已锁定 → 结果版本 `stale=true`，不更新 `current_version_id`、不推进状态，仍按成功结算并通知。
- 视频/关键帧/配音输出必须通过内容审核与隐式 AI 元数据写入；TTS 不占镜头状态机。

详细转换表见 dev 分支 [celery-tasks.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/celery-tasks.md)。

## 7. 一致性保障（四层）

1. **资产 ID 绑定**：镜头引用 `character_ids / scene_asset_id / prop_ids / costume_ids / ref_image_ids`，不重复自然语言描述。
2. **参考图注入**：角色定妆/三视图/面部锁定、场景布局、服装状态随任务快照传入；资产换版不影响已排队任务。
3. **空间与轴线约束**：`continuity_anchor` 记录站位、轴线、方向、道具状态；相邻镜头对比防跳轴/瞬移/服装突变。
4. **生成后校验 + 人工确认**：规则校验（R1–R5）+ 审片；视觉校验（人脸相似度/服装色分布/首尾帧衔接）Phase 2 扩展。

## 8. 计费、预算与成本治理

- **credits**：订阅/套餐发放（月度 grant）、`erik_credit_ledger` 只追加流水、`erik_billing_account` 余额；`balance / held / available`。
- **预扣（credit_hold）**：创建生成任务时同事务锁账户、校验 available（余额 − held − 预算已占）并写入 `erik_credit_hold`；成功结算（扣款 + consume + hold→settled），失败/取消/审核拦截/缓存命中释放；实际 > hold 时差额从 available 扣并阻断后续任务。
- **三级预算**：project / episode / shot 的 `budget_credits`；超预算 409 `BUDGET_EXCEEDED`（`force=true` 需 producer+ 权限并写审计）；80%/100% 告警。
- **每日上限**：`limits.daily_credit_cap`；租户冻结（`TENANT_FROZEN`）；并发配额以 DB 计数为准。
- **成本对账**：无论成功/失败/取消都记录 provider 实际成本（`cost_amount`），admin 看成本-收入毛利；缓存命中（同 `input_hash` 且审核 passed/策略版本一致）不扣费。
- **G1 计费端点（v1.2.1）**：`GET /api/v1/billing/summary`（balance/held/available/每日消耗与上限/活跃预扣/流水数）、`GET /api/v1/billing/ledger`（游标分页）、`GET /api/v1/pricing/estimate?shot_id=&kind=`（按单位估费）、`GET /api/v1/projects/{id}/costs?group_by=episode|shot|day`（credits/provider_cost/margin）、`GET /api/v1/usage`（配额使用与 limits）；服务层提供 `create_hold/settle_hold/release_hold/estimate_credits/budget_remaining`。

## 9. 审核、合规与 AI 标识

- 输入（剧本/分镜/参考图/prompt）与输出（关键帧/视频/配音/成片）都过审核并写 `erik_moderation_record`；blocked → 任务 failed `moderation_blocked` + 人工复核队列，不自动重跑。
- 授权留痕 `erik_asset_consent`（likeness/voice/copyright）；真人肖像/声音克隆必须 valid 授权，否则 422 `CONSENT_REQUIRED`。
- AI 标识：成片强制显式水印/角标（文本可配）+ 隐式元数据（工具、render_job_id、内容编号）；独立产物写隐式元数据；不可完全关闭。
- 数据与隐私：软删除 + 回收站、留存清理（保留 N 版、失败产物 TTL、prompt/原始报文保留期）、数据导出（P1）、审计只追加。

## 10. 模型网关与多模型

- DB 配置：`erik_provider → erik_provider_model → erik_model_route（tenant? × kind × purpose × priority）→ erik_model_price（effective_from）`；租户 BYOK（`erik_provider_credential`，密文、只写不读）。
- 路由解析：租户路由覆盖全局；参数合并（默认值 ← 路由参数 ← 请求参数，白名单校验）；能力校验；候选链/价格写入任务快照。
- fallback：仅 transient/熔断打开时按 priority 尝试下一候选（≤2 次）；content/moderation_blocked/invalid 不 fallback。
- 新增供应商 = 新 adapter 类 + 后台配置，不改业务代码。

## 11. 验收指标

| 模式 | 指标 | 测量方式 |
|---|---|---|
| 通用 | 单集 30 镜头端到端跑通率 | render_job 成功 / 发起总数 |
| 通用 | 单镜头重跑成功率 | 重跑 succeeded / 重跑总数 |
| 通用 | 审核拦截与误杀 | moderation_record blocked / 总数 |
| MCN | 单分钟成本 | credit_ledger consume 按 episode 汇总 / 成片分钟数 |
| MCN | 审片返工时长 | review 创建到 approved 间隔 |
| MCN | 资产复用率 | 被 ≥2 个镜头引用的 asset / 总 asset |
| MCN | 首次出片时长 | 项目 created_at → 首个 render succeeded |
| C 端（P1） | 首次出片时长、单条成本、次日留存、credits 转化 | 向导埋点 + 账本 |
| B 端（P2） | 权限审计覆盖率、审批流可配置、私有化周期、API 可用性 | Phase 3 定义 |

目标（试运行校准）：单镜头首跑成功率 ≥ 70%、重跑后最终成功 ≥ 90%；30 镜头单集人工 ≤ 1 天；单分钟成本 ≤ 目标售价的 1/3。

## 12. 路线

- **MVP（W1–W10，P0 工作室专业台）**：最小生产闭环 + 审核门禁 + AI 标识 + 授权留痕 + credit 账本/预扣 + 三级预算 + 安全基线（原 67 项任务中已交付底座与 v1.3.x 增量；剩余 125 项按 [development-plan.md](development-plan.md) 的 v1.4–v1.6 计划实施）。
- **Phase 2**：多候选抽卡、外部审片链接、对口型 Lip-sync、音乐/音效库、帧级批注、租户 BYOK/自定义路由 UI、模板化 motion 渲染（片头/片尾/章节卡）、支付/订阅、C 端向导（P1）。
- **Phase 3**：SSO/SCIM、多级审批、开放 API/Webhook、私有化部署包、SLA、Cinetic Agent Studio（沙箱 coding agent 生成宣传片/片头包装）。
- **范围控制**：见 dev 分支 [scope-freeze.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/scope-freeze.md)（冻结后只接受线上缺陷/P0 安全/合规硬要求/试点阻塞项；新需求须替换已排期项）。

## 13. 视频导出与语音字幕（2026-12-26 增量）

### 13.1 视频导出

- **流程**：先通过上传流程上传源视频（`purpose="video"`，支持 `video/mp4`、`video/quicktime`、`video/webm`）→ `POST /api/v1/episodes/{id}/exports` 创建导出任务（202）→ `worker-render` 执行 FFmpeg 流水线 → `GET /api/v1/render-jobs/{id}` 查看结果 → `GET /api/v1/render-jobs/{id}/download`（302 到有效期 600s 的预签名对象 URL）。
- **平台预设（20）**：`GET /api/v1/render/platforms` 返回国内外主流平台的推荐配置与说明；可选参数 `platform` 自动补齐未显式指定的分辨率/比例/帧率/适配方式（显式字段覆盖预设）。
  - 国内：`douyin`（抖音）、`kuaishou`（快手）、`weixin_channels`（微信视频号）、`xiaohongshu`（小红书）、`bilibili`（哔哩哔哩）、`xigua`（西瓜视频）、`youku`（优酷）、`tencent_video`（腾讯视频）、`iqiyi`（爱奇艺）、`mgtv`（芒果TV）。
  - 国际：`youtube`、`youtube_shorts`、`tiktok`、`instagram_reels`、`instagram_feed`、`facebook`、`x_twitter`、`vimeo`、`linkedin`、`pinterest`。
- **导出选项**：`GET /api/v1/render/presets` 返回分辨率、比例、帧率、适配模式、平台与文字默认样式。
  - 分辨率：`1080p`、`2k`、`4k`、`5k`、`8k`（短边 1080 / 1440 / 2160 / 2880 / 4320，自动计算偶数宽高；支持 `1080`/`2K`/`4K` 等别名）。
  - 比例：`9:16`、`16:9`、`1:1`、`4:5`、`4:3`、`21:9`、`16:10`（例：9:16 1080p→1080×1920；4:5→1080×1350；21:9→2520×1080；16:9 8k→7680×4320）。
  - 帧调整：`fps` 1–120（常用 24/25/30/50/60）、可选 `start_frame`/`end_frame` 按源视频帧号裁剪并重置时间轴。
  - 适配：`cover`（等比铺满并居中裁剪）或 `contain`（等比缩放并黑边填充）；可选 `video_bitrate_kbps`（否则 CRF 20）；`burn_overlays` 控制文字叠加烧录；`include_ai_label`/`ai_label_text` 控制显式 AI 标识（默认开启，隐式元数据始终写入）。
- **文字与语音字幕**：
  - `GET|POST /api/v1/episodes/{id}/text-overlays` 列出/新增文字叠加；`PATCH /api/v1/text-overlays/{id}` 支持修改文字、起止时间、样式与位置（归一化 `x/y` 0–1 + 9 种 `anchor`，用于前端拖拽文字位置，0.5/0.88 为底部居中默认）；`DELETE /api/v1/text-overlays/{id}` 删除。
  - `POST /api/v1/episodes/{id}/captions/transcribe`（202，请求体 `{upload_id, language?, replace_existing?}`）对已就绪的视频上传创建异步 ASR 任务；`GET /api/v1/episodes/{id}/captions/jobs` 与 `GET /api/v1/captions/jobs/{task_id}` 查看任务状态；成功后生成 `source="asr"` 的文字叠加（`replace_existing=true` 时仅替换 AI 字幕、保留手动文字），生成后的文字可继续编辑/拖动。
  - ASR 通过模型网关 `kind="asr"`、`purpose="captions"` 路由：`asr_mock`（默认 seed 免费 mock）与 `asr_openai`（OpenAI 兼容 `/audio/transcriptions`，如 Whisper；在管理端配置 Provider base_url、模型与密钥）。
- **导出任务字段**：`erik_render_job.params` 冻结 `source`（上传 id/storage_key/content_type）、`settings`（平台、分辨率、比例、宽高、fps、帧区间、fit、码率、AI 标识、是否烧录）与 `overlays` 快照；`render_meta` 记录 `output_key`、字体、平台/分辨率等；输出 key `tenants/{tid}/projects/{pid}/episodes/{eid}/render/{job_id}/final.mp4`；成片元数据 `comment` 写入工具/render_job_id/平台信息；下载接口 302 到预签名 URL 并写审计。
- **边界**：当前导出以单个已就绪源视频为输入（镜头合成流水线 R6 仍按计划推进）；平台预设提供规格建议与元数据标识，不包含各平台开放平台 OAuth 直传；前端可视化拖拽编辑器尚未交付，后端已提供归一化坐标 PATCH 接口。


## 14. 业务关停开关（v1.3.1）

- **目标**：平台管理员可在不改配置、不重启的情况下临时关闭高风险/高成本/依赖外部服务的业务入口；状态持久化于 `erik_feature_switch`（全局配置表，无 RLS，`app_rls` 仅需 `SELECT`），默认全部开启（无记录即启用）。
- **开关清单（8 项）**：
  | key | 业务 | 关闭范围 |
  |---|---|---|
  | `registration` | 新用户注册 | `POST /api/v1/auth/register` |
  | `tenant_creation` | 创建团队/企业租户 | `POST /api/v1/tenants` |
  | `member_invite` | 成员邀请 | 邀请创建（`invite_member`） |
  | `file_upload` | 文件上传 | 上传预签名与完成确认 |
  | `llm_generation` | LLM 剧本/分镜生成 | 剧本结构化、分镜生成（场景/整集）请求 + `run_text_task` worker |
  | `asr_captions` | 语音识别字幕 | `POST /episodes/{id}/captions/transcribe` + `captions.transcribe` worker |
  | `video_export` | 视频导出渲染 | `POST /episodes/{id}/exports` + `render.export` worker（已完成任务仍可下载） |
  | `billing_hold` | 计费预扣 | `create_hold`（`settle_hold`/`release_hold`/`consume_direct` 不受限，便于在途任务结算） |
- **行为**：关闭时接口统一返回 HTTP 503，错误体 `code="FEATURE_DISABLED"`、`details={"switch": key}`；队列中/运行中的生成、字幕、导出任务在 worker 侧被拒绝并落失败态（`feature_disabled`），不调用外部 Provider/FFmpeg；关闭期间不会产生新的业务副作用。
- **管理 API**：
  - `GET /api/v1/admin/switches`（平台管理员）：返回全部开关定义与当前状态、理由、更新人/时间。
  - `PATCH /api/v1/admin/switches/{key}`：`{enabled: bool, reason?: string}` 运行时开关；写审计 `system.switch.update`（`key`、`enabled`）。
  - `GET /api/v1/system/switches`（任意租户成员）：返回 `{switches: {key: bool}}`，供前端隐藏/提示被关闭业务。
- **明确不可关闭**：内容审核、审计日志、登录认证与只读查询接口（合规、审计留痕与运维可恢复性要求）；租户冻结（`tenant.status != active` → `TENANT_FROZEN`）与 Provider/Model/Route 的 `enabled` 字段继续作为独立粒度控制。
