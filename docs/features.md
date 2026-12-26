# 功能文档

> 状态：v1.2.1（2026-12-26）。本文描述产品面向用户的功能设计与验收口径；实现进度见 [README.md](README.md) 的「当前交付状态」，技术实现见 [architecture.md](architecture.md)，功能/架构/请求周期/生命周期图见 [README](../README.md)。

## 1. 一句话定位

支持 AI 生成短剧的**生产状态管理系统**：把故事/剧本结构化为分镜，绑定角色、场景、道具、服装等资产，通过异步流水线生成关键帧、视频、配音、字幕并合成导出；同时支持人工审核、版本管理、批量重跑、成本治理与多租户协作。

核心不是「AI 生成视频」，而是：**用结构化镜头数据驱动生成，用资产库保障一致性，用状态机与任务队列保障可重跑，用审片与版本保障可交付，用多租户与计费支撑三类业务**。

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
| 生成流水线 | 估费确认 → 关键帧 → 视频（两段式）→ 配音（按对白行）→ 字幕 SRT；失败可重跑；批量重跑；整集 fan-out | 🟡 部分交付（M5/P5/P6 文本任务引擎、结构化与分镜生成、直接扣费；v1.2.1：G1 预扣/结算/释放/预算/每日上限/告警/估费已就绪；关键帧/视频/配音/字幕/渲染 G2–G10 规划中） |
| 一致性 | 资产 ID 绑定 → 参考图注入 → 轴线/站位/服装连续规则 → 生成后校验 + 人工审片；陈旧结果不覆盖当前版本 | 🟡 部分交付（P7：Preflight 校验框架；A6 资产绑定与 R4 规则校验规划中） |
| 审片 | 审片队列、通过/驳回/需修改（驳回需 reason_code + back_to）、批注、版本列表/详情/恢复 | 🟡 部分交付（P5：审核人工复核队列；审片/版本 R1–R3 规划中） |
| 渲染导出 | 导出预设（竖屏 9:16 1080×1920 默认、预览 720）、分阶段 FFmpeg 合成（9:16/字幕/响度归一/显式水印+隐式元数据）、成片审核、下载 | 规划（R6） |
| 模型网关 | 多供应商/多模型接入配置、按 kind × purpose 路由、能力校验、参数白名单、transient fallback（≤2）、熔断、版本化计价、租户 BYOK | ✅ 已交付（M1–M6 + v1.2.0：OpenAI 兼容 / Anthropic Claude / Google Gemini 适配器与国内外主流供应商预设；管理端可配置接口地址与加密密钥并探测连通性；v1.2.1：`NO_PRICE` 跳过候选、合并参数校验、`unit` 估费、`structured_output` 能力校验、`base_url` 白名单、目录 N+1、消费幂等、attempt CAS；熔断 O1 规划） |
| 计费与成本 | credits 账本、`erik_credit_hold` 预扣/结算/释放、三级预算、每日上限、80%/100% 告警、估费接口、成本-收入毛利看板 | 🟡 部分交付（M5 + v1.2.1 G1：直接扣费与可用额度、`create_hold/settle_hold/release_hold`、三级预算、每日上限、80%/100% 告警、单位估费、成本与用量端点；与关键帧/视频/配音流水线集成及成本看板 UI 随 G4–G10/FE 落地） |
| 通知与协作 | 站内通知 + 邮件、通知偏好、审片/驳回/失败/预算告警、回收站 | 规划（R7；基础邮件发送 F8 已交付） |
| 审核与合规 | 输入/输出双向内容审核门禁、人工复核队列、AI 显式+隐式标识、独立产物隐式元数据、授权校验 | 🟡 部分交付（P5/A2：文本与媒体审核门禁、人工复核队列、审核留痕；完整 AI 标识/授权校验随 R6/A5 落地） |
| 安全 | RLS + 对象级授权、跨租户 404、Argon2id + JWT 轮换/重用检测、上传扫描、SSRF/DNS rebinding 防护、审计只追加 | 🟡 部分交付（F1–F12/M1–M3/A1–A2 + v1.2.0/v1.2.1：RLS、Argon2id+JWT、全局 API 限流与租户 `api_rpm`、邀请/密码校验限流、登录/找回时序对齐、refresh 并发 CAS、跨租户登出、重置作废改邮箱 token、邮件日志脱敏、生产密钥强度/媒体签名密钥/ClamAV 校验、限流 fail-closed 选项、缓存 TTL 抖动/singleflight/负缓存、安全头、SSRF/凭据加密、审计只追加且 `app_rls` 仅 SELECT/INSERT；应用层字段加密、验证码/WAF、2FA 与安全专项 O5 收尾） |
| 运营后台 | 租户/用量、任务失败重投、审核队列、模型路由与单价、熔断开关、break-glass、审计日志、毛利 | 规划（O1） |
| 静态官网 | 中英文 14 页、独立语言图片、three.js 动效、搜索、灯箱/打赏弹框、404、SEO、发布影片 | ✅ 已交付（dev 分支 `site/`，已同步 v1.2.1） |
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

- **MVP（W1–W10，P0 工作室专业台）**：最小生产闭环 + 审核门禁 + AI 标识 + 授权留痕 + credit 账本/预扣 + 三级预算 + 安全基线（67 项任务，见 dev 分支 [superpowers/plans/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/superpowers/plans/)）。
- **Phase 2**：多候选抽卡、外部审片链接、对口型 Lip-sync、音乐/音效库、帧级批注、租户 BYOK/自定义路由 UI、模板化 motion 渲染（片头/片尾/章节卡）、支付/订阅、C 端向导（P1）。
- **Phase 3**：SSO/SCIM、多级审批、开放 API/Webhook、私有化部署包、SLA、Cinetic Agent Studio（沙箱 coding agent 生成宣传片/片头包装）。
- **范围控制**：见 dev 分支 [scope-freeze.md](https://github.com/erikwang2013/ai-short-drama/blob/dev/docs/scope-freeze.md)（冻结后只接受线上缺陷/P0 安全/合规硬要求/试点阻塞项；新需求须替换已排期项）。
